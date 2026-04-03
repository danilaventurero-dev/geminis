"""
LeagueHealthRepositoryImpl — PostgreSQL implementation.

Implementa LeagueHealthRepository usando raw SQL con text()
y el patrón DatabaseManager._get_session().

Tablas: canonical_leagues (league_state), league_health_evaluations.
"""

from typing import List, Optional
from uuid import UUID

from sqlalchemy import text

from src.database_manager import DatabaseManager
from src.domain.models.canonical_identity import CanonicalLeague
from src.domain.models.league_lifecycle import (
    HealthEvaluation,
    HealthMetrics,
    LeagueState,
)
from src.domain.repositories.league_health_repository import LeagueHealthRepository


class LeagueHealthRepositoryImpl(LeagueHealthRepository):
    """PostgreSQL implementation of LeagueHealthRepository."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    _LEAGUE_COLS = """
        id, slug, display_name, country, season_type,
        current_season, provider_current_season, season_last_checked_at,
        competition_type, team_type, importance, is_active, league_state
    """

    @staticmethod
    def _row_to_league(row) -> CanonicalLeague:
        return CanonicalLeague(
            id=row[0],
            slug=row[1],
            display_name=row[2],
            country=row[3],
            season_type=row[4],
            current_season=row[5],
            provider_current_season=row[6],
            season_last_checked_at=row[7],
            competition_type=row[8],
            team_type=row[9],
            importance=row[10],
            is_active=row[11],
            league_state=LeagueState(row[12]) if row[12] else LeagueState.ACTIVE,
        )

    @staticmethod
    def _row_to_evaluation(row) -> HealthEvaluation:
        return HealthEvaluation(
            id=row[0],
            canonical_league_id=row[1],
            state_before=LeagueState(row[2]),
            state_after=LeagueState(row[3]),
            transition_reason=row[4],
            metrics=HealthMetrics(
                resolved_picks=row[5],
                total_matches=row[6],
                roi=float(row[7]) if row[7] is not None else None,
                brier_score=float(row[8]) if row[8] is not None else None,
                hit_rate=float(row[9]) if row[9] is not None else None,
                odds_coverage=float(row[10]) if row[10] is not None else None,
                days_inactive=row[11],
                data_integrity_score=float(row[12]) if row[12] is not None else None,
            ),
            evaluation_type=row[13],
            evaluated_at=row[14],
        )

    _EVAL_COLS = """
        id, canonical_league_id, state_before, state_after, transition_reason,
        resolved_picks, total_matches, roi, brier_score, hit_rate,
        odds_coverage, days_inactive, data_integrity_score,
        evaluation_type, evaluated_at
    """

    # ------------------------------------------------------------------
    # Interface implementation
    # ------------------------------------------------------------------

    async def get_evaluable_leagues(self) -> List[CanonicalLeague]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._LEAGUE_COLS}
                    FROM canonical_leagues
                    WHERE league_state != 'disabled'
                    ORDER BY display_name
                """)
            )
            return [self._row_to_league(row) for row in result.fetchall()]

    async def get_last_evaluation(
        self, league_id: UUID
    ) -> Optional[HealthEvaluation]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._EVAL_COLS}
                    FROM league_health_evaluations
                    WHERE canonical_league_id = :league_id
                    ORDER BY evaluated_at DESC
                    LIMIT 1
                """),
                {"league_id": str(league_id)},
            )
            row = result.fetchone()
            return self._row_to_evaluation(row) if row else None

    async def save_evaluation(self, evaluation: HealthEvaluation) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO league_health_evaluations (
                        id, canonical_league_id, state_before, state_after,
                        transition_reason, resolved_picks, total_matches,
                        roi, brier_score, hit_rate, odds_coverage,
                        days_inactive, data_integrity_score,
                        evaluation_type, evaluated_at
                    ) VALUES (
                        :id, :canonical_league_id, :state_before, :state_after,
                        :transition_reason, :resolved_picks, :total_matches,
                        :roi, :brier_score, :hit_rate, :odds_coverage,
                        :days_inactive, :data_integrity_score,
                        :evaluation_type, :evaluated_at
                    )
                """),
                {
                    "id": str(evaluation.id),
                    "canonical_league_id": str(evaluation.canonical_league_id),
                    "state_before": evaluation.state_before.value,
                    "state_after": evaluation.state_after.value,
                    "transition_reason": evaluation.transition_reason,
                    "resolved_picks": evaluation.metrics.resolved_picks,
                    "total_matches": evaluation.metrics.total_matches,
                    "roi": evaluation.metrics.roi,
                    "brier_score": evaluation.metrics.brier_score,
                    "hit_rate": evaluation.metrics.hit_rate,
                    "odds_coverage": evaluation.metrics.odds_coverage,
                    "days_inactive": evaluation.metrics.days_inactive,
                    "data_integrity_score": evaluation.metrics.data_integrity_score,
                    "evaluation_type": evaluation.evaluation_type,
                    "evaluated_at": evaluation.evaluated_at,
                },
            )
            await session.commit()

    async def update_league_state(
        self, league_id: UUID, new_state: LeagueState
    ) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE canonical_leagues
                    SET league_state = :state, updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": str(league_id), "state": new_state.value},
            )
            await session.commit()

    async def get_evaluation_history(
        self, league_id: UUID, limit: int = 20
    ) -> List[HealthEvaluation]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._EVAL_COLS}
                    FROM league_health_evaluations
                    WHERE canonical_league_id = :league_id
                    ORDER BY evaluated_at DESC
                    LIMIT :limit
                """),
                {"league_id": str(league_id), "limit": limit},
            )
            return [self._row_to_evaluation(row) for row in result.fetchall()]
