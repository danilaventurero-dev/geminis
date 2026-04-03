"""
Use case: Evaluate league health and apply state transitions.

Orchestrates: fetch evaluable leagues → calculate metrics → call
determine_state → persist transitions. Reuses SandboxScorecardService
pattern for metrics calculation via DatabaseManager raw queries.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID, uuid4

import structlog

from src.database_manager import DatabaseManager
from src.domain.models.canonical_identity import CanonicalLeague
from src.domain.models.league_lifecycle import (
    HealthEvaluation,
    HealthMetrics,
    LeagueState,
)
from src.domain.repositories.league_health_repository import LeagueHealthRepository
from src.domain.services.league_health_evaluator import (
    build_reason,
    determine_state,
    should_skip_evaluation,
)

logger = structlog.get_logger(__name__)

COOLDOWN_DAYS = 7


@dataclass
class StateTransition:
    """Result of a state transition for reporting."""
    league_slug: str
    display_name: str
    old_state: LeagueState
    new_state: LeagueState
    reason: str


class EvaluateLeaguesUseCase:
    """Orchestrates league health evaluation batch."""

    def __init__(
        self,
        health_repo: LeagueHealthRepository,
        db_manager: DatabaseManager,
    ):
        self.health_repo = health_repo
        self.db = db_manager

    async def execute(
        self, evaluation_type: str = "scheduled"
    ) -> List[StateTransition]:
        """Evaluate all non-disabled leagues and apply transitions."""
        leagues = await self.health_repo.get_evaluable_leagues()
        transitions: List[StateTransition] = []
        now = datetime.utcnow()

        for league in leagues:
            try:
                transition = await self._evaluate_league(
                    league, evaluation_type, now
                )
                if transition:
                    transitions.append(transition)
            except Exception:
                logger.exception(
                    "league_evaluation_error",
                    league_slug=league.slug,
                )
                continue

        return transitions

    async def _evaluate_league(
        self,
        league: CanonicalLeague,
        evaluation_type: str,
        now: datetime,
    ) -> Optional[StateTransition]:
        """Evaluate a single league. Returns transition if state changed."""
        # Cooldown check
        last_eval = await self.health_repo.get_last_evaluation(league.id)
        if last_eval and (now - last_eval.evaluated_at) < timedelta(days=COOLDOWN_DAYS):
            logger.debug("cooldown_active", league=league.slug)
            return None

        # Calculate metrics
        metrics = await self._calculate_metrics(league)

        # Skip if insufficient sample
        if should_skip_evaluation(metrics):
            logger.debug("sample_too_small", league=league.slug,
                         resolved=metrics.resolved_picks)
            return None

        # Determine days in current state
        days_in_state = 0
        if last_eval and last_eval.state_after == league.league_state:
            days_in_state = (now - last_eval.evaluated_at).days

        # Determine new state
        new_state = determine_state(
            league.league_state, metrics, days_in_state
        )

        reason = build_reason(league.league_state, new_state, metrics)

        # Persist evaluation
        evaluation = HealthEvaluation(
            id=uuid4(),
            canonical_league_id=league.id,
            state_before=league.league_state,
            state_after=new_state,
            transition_reason=reason,
            metrics=metrics,
            evaluation_type=evaluation_type,
            evaluated_at=now,
        )
        await self.health_repo.save_evaluation(evaluation)

        # Update state if changed
        if new_state != league.league_state:
            await self.health_repo.update_league_state(league.id, new_state)
            logger.info(
                "state_transition",
                league=league.slug,
                old=league.league_state.value,
                new=new_state.value,
                reason=reason,
            )
            return StateTransition(
                league_slug=league.slug,
                display_name=league.display_name,
                old_state=league.league_state,
                new_state=new_state,
                reason=reason,
            )

        return None

    async def _calculate_metrics(
        self, league: CanonicalLeague
    ) -> HealthMetrics:
        """Calculate health metrics for a league using raw SQL queries.

        Reuses the same metric definitions as SandboxScorecardService
        but queries directly from value_picks + sandbox_picks.
        """
        from sqlalchemy import text

        async with self.db._get_session() as session:
            # Get picks stats (both value_picks and sandbox_picks)
            r = await session.execute(text("""
                WITH all_picks AS (
                    SELECT match_id, model_probability, opening_odds AS market_odds,
                           result, match_date
                    FROM value_picks
                    WHERE match_id IN (
                        SELECT id::text FROM matches
                        WHERE canonical_league_id = :lid
                    )
                    UNION ALL
                    SELECT match_id::text, model_probability, market_odds,
                           result, match_date
                    FROM sandbox_picks
                    WHERE league_id IN (
                        SELECT id FROM matches
                        WHERE canonical_league_id = :lid
                        LIMIT 1
                    )
                ),
                resolved AS (
                    SELECT * FROM all_picks WHERE result IN ('won', 'lost')
                )
                SELECT
                    (SELECT COUNT(*) FROM resolved) AS resolved_picks,
                    (SELECT COUNT(*) FILTER (WHERE result = 'won') FROM resolved) AS won,
                    (SELECT COUNT(*) FROM resolved) AS total_resolved
            """), {"lid": str(league.id)})
            stats = r.fetchone()
            resolved_picks = stats[0] or 0
            won = stats[1] or 0

            # ROI calculation
            roi_result = await session.execute(text("""
                WITH all_picks AS (
                    SELECT model_probability, opening_odds AS market_odds, result
                    FROM value_picks
                    WHERE result IN ('won', 'lost')
                    AND match_id IN (
                        SELECT id::text FROM matches
                        WHERE canonical_league_id = :lid
                    )
                    UNION ALL
                    SELECT model_probability, market_odds, result
                    FROM sandbox_picks
                    WHERE result IN ('won', 'lost')
                    AND league_id IN (
                        SELECT id FROM matches
                        WHERE canonical_league_id = :lid
                        LIMIT 1
                    )
                )
                SELECT
                    SUM(CASE WHEN result = 'won' THEN (market_odds - 1) ELSE -1.0 END)
                        / NULLIF(COUNT(*), 0) AS roi
                FROM all_picks
                WHERE market_odds IS NOT NULL
            """), {"lid": str(league.id)})
            roi_row = roi_result.fetchone()
            roi = float(roi_row[0]) if roi_row and roi_row[0] is not None else None

            # Brier score
            brier_result = await session.execute(text("""
                WITH all_picks AS (
                    SELECT model_probability,
                           CASE WHEN result = 'won' THEN 1 ELSE 0 END AS outcome
                    FROM value_picks
                    WHERE result IN ('won', 'lost')
                    AND match_id IN (
                        SELECT id::text FROM matches
                        WHERE canonical_league_id = :lid
                    )
                    UNION ALL
                    SELECT model_probability,
                           CASE WHEN result = 'won' THEN 1 ELSE 0 END AS outcome
                    FROM sandbox_picks
                    WHERE result IN ('won', 'lost')
                    AND league_id IN (
                        SELECT id FROM matches
                        WHERE canonical_league_id = :lid
                        LIMIT 1
                    )
                )
                SELECT AVG(POWER(model_probability - outcome, 2)) AS brier
                FROM all_picks
            """), {"lid": str(league.id)})
            brier_row = brier_result.fetchone()
            brier = float(brier_row[0]) if brier_row and brier_row[0] is not None else None

            # Hit rate
            hit_rate = won / resolved_picks if resolved_picks > 0 else None

            # Match counts and odds coverage
            match_result = await session.execute(text("""
                SELECT
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE id IN (
                        SELECT m2.id FROM matches m2
                        JOIN odds_data od ON od.match_id = m2.id::text
                        WHERE m2.canonical_league_id = :lid
                    )) AS with_odds
                FROM matches
                WHERE canonical_league_id = :lid
                AND status = 'FT'
            """), {"lid": str(league.id)})
            match_row = match_result.fetchone()
            total_matches = match_row[0] or 0
            matches_with_odds = match_row[1] or 0
            odds_coverage = (
                matches_with_odds / total_matches if total_matches > 0 else None
            )

            # Days inactive
            inactive_result = await session.execute(text("""
                SELECT MAX(match_date)
                FROM value_picks
                WHERE match_id IN (
                    SELECT id::text FROM matches
                    WHERE canonical_league_id = :lid
                )
            """), {"lid": str(league.id)})
            inactive_row = inactive_result.fetchone()
            days_inactive = 0
            if inactive_row and inactive_row[0]:
                delta = datetime.utcnow() - inactive_row[0]
                days_inactive = delta.days

        return HealthMetrics(
            resolved_picks=resolved_picks,
            total_matches=total_matches,
            roi=roi,
            brier_score=brier,
            hit_rate=hit_rate,
            odds_coverage=odds_coverage,
            days_inactive=days_inactive,
            data_integrity_score=None,  # TODO: implement when data integrity checks exist
        )
