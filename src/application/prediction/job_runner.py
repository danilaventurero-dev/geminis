from __future__ import annotations

from datetime import date
from typing import List, Optional

from sqlalchemy import text

from src.application.prediction.jobs import (
    PredictionJobManager,
    serialize_batch_result,
    serialize_match,
)
from src.application.prediction.use_cases import PredictMatchesUseCase, PredictableMatch, PredictionExecutionHooks
from src.domain.services.lambda_calculator import LambdaCalculator
from src.odds_fetcher import OddsFetcher as APIOddsFetcher
from src.expected_goals_engine import ExpectedGoalsEngine
from src.league_statistics_service import LeagueStatisticsService
from src.team_statistics_service import TeamStatisticsService
from src.workflow.margin_remover import MarginRemover
from src.workflow.prediction_engine import PredictionEngine
from src.workflow.value_detector import ValueDetector


class PredictionJobRunner:
    def __init__(self, db_manager, api_client, job_manager: PredictionJobManager):
        self.db_manager = db_manager
        self.api_client = api_client
        self.job_manager = job_manager

    async def run_day_job(self, job_id: str, target_date: date) -> None:
        try:
            matches = await self._fetch_matches_for_date(target_date)
            await self.job_manager.register_matches(job_id, matches)
            await self.job_manager.publish_event(
                job_id,
                "job-start",
                {"target_date": target_date.isoformat(), "matches_total": len(matches)},
            )

            use_case = self._build_use_case(matches)
            hooks = PredictionExecutionHooks(
                on_match_started=lambda match: self.job_manager.publish_event(
                    job_id,
                    "match-started",
                    {"match": serialize_match(match)},
                ),
                on_match_finished=lambda match, match_result, batch: self._handle_match_finished(job_id, match, match_result, batch),
            )
            batch = await use_case.execute_for_date(target_date, hooks=hooks)
            await self.job_manager.complete_job(job_id, {"summary": serialize_batch_result(batch)})
        except Exception as exc:
            await self.job_manager.fail_job(job_id, str(exc))

    async def run_match_job(self, job_id: str, match_id) -> None:
        try:
            match = await self._fetch_match_by_id(match_id)
            if not match:
                raise ValueError(f"Match {match_id} not found")

            await self.job_manager.register_matches(job_id, [match])
            await self.job_manager.publish_event(
                job_id,
                "job-start",
                {"target_date": match.kickoff_time.date().isoformat(), "matches_total": 1},
            )

            use_case = self._build_use_case([match])
            hooks = PredictionExecutionHooks(
                on_match_started=lambda current_match: self.job_manager.publish_event(
                    job_id,
                    "match-started",
                    {"match": serialize_match(current_match)},
                ),
                on_match_finished=lambda current_match, match_result, batch: self._handle_match_finished(job_id, current_match, match_result, batch),
            )
            batch = await use_case.execute_for_match(match_id, hooks=hooks)
            await self.job_manager.complete_job(job_id, {"summary": serialize_batch_result(batch)})
        except Exception as exc:
            await self.job_manager.fail_job(job_id, str(exc))

    async def _handle_match_finished(self, job_id, match, match_result, batch) -> None:
        status = "completed" if match_result.lines else ("error" if match_result.errors else "completed")
        
        def serialize_line_simple(line):
            return {
                "goal_line": line.goal_line,
                "bookmaker": line.bookmaker,
                "over_odds": line.over_odds,
                "under_odds": line.under_odds,
                "fair_prob_over": line.fair_prob_over,
                "fair_prob_under": line.fair_prob_under,
                "model_prob_over": line.model_prob_over,
                "model_prob_under": line.model_prob_under,
                "value_bet_type": line.value_bet_type,
                "value_edge": line.value_edge,
                "stake": line.stake,
            }
        
        await self.job_manager.publish_event(
            job_id,
            "match-updated",
            {
                "match": serialize_match(match),
                "status": status,
                "lines": [serialize_line_simple(line) for line in match_result.lines],
                "best_line": serialize_line_simple(match_result.best_line) if match_result.best_line else None,
                "warnings": list(match_result.warnings),
                "errors": list(match_result.errors),
            },
        )
        await self.job_manager.publish_event(
            job_id,
            "progress",
            {
                "matches_processed": batch.matches_processed,
                "predictions_generated": batch.predictions_generated,
                "value_bets_identified": batch.value_bets_identified,
            },
        )

    async def _fetch_matches_for_date(self, target_date: date) -> List[PredictableMatch]:
        from src.timezone_utils import get_chile_day_range_utc

        utc_start, utc_end = get_chile_day_range_utc(target_date)
        async with self.db_manager._get_session() as session:
            result = await session.execute(text("""
                SELECT
                    m.id,
                    m.external_id,
                    m.league_id,
                    l.external_id,
                    l.name,
                    l.country,
                    l.season,
                    m.home_team,
                    m.away_team,
                    m.fecha,
                    m.status,
                    m.home_team_id,
                    m.away_team_id
                FROM matches m
                JOIN leagues l ON l.id = m.league_id
                WHERE m.fecha >= :utc_start
                  AND m.fecha <= :utc_end
                  AND EXISTS (
                      SELECT 1
                      FROM matches ms
                      WHERE ms.league_id = l.id
                        AND ms.round IS NOT NULL
                        AND ms.round > 0
                  )
                ORDER BY l.external_id ASC, m.fecha ASC
            """), {"utc_start": utc_start, "utc_end": utc_end})
            return [self._row_to_match(row) for row in result.fetchall()]

    async def _fetch_match_by_id(self, match_id) -> Optional[PredictableMatch]:
        async with self.db_manager._get_session() as session:
            result = await session.execute(text("""
                SELECT
                    m.id,
                    m.external_id,
                    m.league_id,
                    l.external_id,
                    l.name,
                    l.country,
                    l.season,
                    m.home_team,
                    m.away_team,
                    m.fecha,
                    m.status,
                    m.home_team_id,
                    m.away_team_id
                FROM matches m
                JOIN leagues l ON l.id = m.league_id
                WHERE m.id = :match_id
                LIMIT 1
            """), {"match_id": str(match_id)})
            row = result.fetchone()
            return self._row_to_match(row) if row else None

    def _row_to_match(self, row) -> PredictableMatch:
        return PredictableMatch(
            match_id=row[0],
            match_external_id=row[1],
            league_id=row[2],
            league_external_id=row[3],
            league_name=row[4],
            country=row[5],
            season=row[6],
            home_team=row[7],
            away_team=row[8],
            kickoff_time=row[9],
            status=row[10],
            home_team_id=row[11],
            away_team_id=row[12],
        )

    def _build_use_case(self, matches: List[PredictableMatch]) -> PredictMatchesUseCase:
        class StaticRepo:
            def __init__(self, items):
                self.items = items

            async def get_matches_for_date(self, target_date):
                return self.items

            async def get_match_by_id(self, match_id):
                for item in self.items:
                    if item.match_id == match_id:
                        return item
                return None

        odds_provider = APIOddsFetcher(self.api_client)
        team_stats = TeamStatisticsService(self.db_manager)
        league_stats = LeagueStatisticsService(self.db_manager)
        xg_engine = ExpectedGoalsEngine(
            team_stats_service=team_stats,
            league_stats_service=league_stats,
            lambda_calculator=LambdaCalculator(),
        )
        prediction_engine = PredictionEngine(self.db_manager, xg_engine)
        value_detector = ValueDetector(self.db_manager)
        return PredictMatchesUseCase(
            repository=StaticRepo(matches),
            odds_provider=odds_provider,
            prediction_engine=prediction_engine,
            value_detector=value_detector,
            margin_remover=MarginRemover(),
        )
