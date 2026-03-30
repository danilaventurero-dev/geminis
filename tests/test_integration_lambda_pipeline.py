"""
Test de integración del pipeline Lambda completo (Task 7.4).

Requiere conexión a base de datos PostgreSQL.
"""

import asyncio
import os
import pytest
from uuid import UUID
from dotenv import load_dotenv

load_dotenv()

from src.config_models import DatabaseConfig
from src.database_manager import DatabaseManager
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig, MatchPredictionRequest


def make_db():
    return DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
    ))


def get_engine():
    db = make_db()
    ts = TeamStatisticsService(db)
    ls = LeagueStatisticsService(db)
    lc = LambdaCalculator(LambdaConfig())
    return ExpectedGoalsEngine(ts, ls, lambda_calculator=lc)


@pytest.fixture(scope="module")
def engine():
    return get_engine()


@pytest.fixture(scope="module")
def sample_match():
    """Obtiene un partido FT reciente de la DB con datos suficientes en su temporada."""
    from sqlalchemy import text
    db = make_db()

    async def _get():
        async with db._get_session() as session:
            # Pick a match from a league with many FT matches,
            # not the very latest (needs prior matches for stats)
            row = await session.execute(text("""
                SELECT m.id, m.home_team, m.away_team, m.league_id,
                       m.home_team_id, m.away_team_id, m.fecha, l.season
                FROM matches m
                JOIN leagues l ON l.id = m.league_id
                WHERE m.status = 'FT'
                  AND m.home_team_id IS NOT NULL
                  AND m.away_team_id IS NOT NULL
                  AND l.external_id IN (39, 78, 135, 140, 61)
                ORDER BY m.fecha DESC
                OFFSET 10 LIMIT 1
            """))
            return row.fetchone()

    return asyncio.get_event_loop().run_until_complete(_get())


class TestLambdaPipelineIntegration:
    """End-to-end: MatchPredictionRequest -> ExpectedGoalsResult."""

    def test_full_pipeline_returns_lambdas(self, engine, sample_match):
        if sample_match is None:
            pytest.skip("No hay partidos FT en la DB")
        req = MatchPredictionRequest(
            match_id=sample_match[0], home_team=sample_match[1],
            away_team=sample_match[2], league_id=sample_match[3],
            home_team_id=sample_match[4], away_team_id=sample_match[5],
            reference_date=sample_match[6], season=sample_match[7],
        )
        result = asyncio.get_event_loop().run_until_complete(
            engine.calculate_expected_goals(req)
        )
        assert result.error_message is None, f"Error: {result.error_message}"
        assert result.expected_home_goals is not None
        assert result.expected_away_goals is not None
        assert 0.20 <= result.expected_home_goals <= 3.50
        assert 0.20 <= result.expected_away_goals <= 3.00

    def test_result_includes_intermediate_components(self, engine, sample_match):
        if sample_match is None:
            pytest.skip("No hay partidos FT en la DB")
        req = MatchPredictionRequest(
            match_id=sample_match[0], home_team=sample_match[1],
            away_team=sample_match[2], league_id=sample_match[3],
            home_team_id=sample_match[4], away_team_id=sample_match[5],
            reference_date=sample_match[6], season=sample_match[7],
        )
        result = asyncio.get_event_loop().run_until_complete(
            engine.calculate_expected_goals(req)
        )
        assert result.error_message is None
        assert result.lambda_home_struct is not None
        assert result.lambda_away_struct is not None

    def test_pipeline_with_missing_team_returns_error(self, engine):
        req = MatchPredictionRequest(
            home_team="Equipo_Inexistente_XYZ",
            away_team="Otro_Inexistente_ABC",
            league_id=UUID("00000000-0000-0000-0000-000000000001"),
            season=2024,
        )
        result = asyncio.get_event_loop().run_until_complete(
            engine.calculate_expected_goals(req)
        )
        assert result.expected_home_goals is None
        assert result.error_message is not None


class TestWorkflowPersistence:
    """Verifica persistencia en home_lambda/away_lambda."""

    def test_lambda_columns_exist_in_db(self):
        from sqlalchemy import text
        db = make_db()

        async def _check():
            async with db._get_session() as session:
                r = await session.execute(text("""
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'matches'
                    AND column_name IN (
                        'home_lambda', 'away_lambda', 'lambda_model_version',
                        'lambda_season_weight', 'lambda_recent_weight'
                    ) ORDER BY column_name
                """))
                return [row[0] for row in r.fetchall()]

        cols = asyncio.get_event_loop().run_until_complete(_check())
        assert 'away_lambda' in cols
        assert 'home_lambda' in cols
        assert 'lambda_model_version' in cols

    def test_backfilled_matches_have_lambda_values(self):
        from sqlalchemy import text
        db = make_db()

        async def _check():
            async with db._get_session() as session:
                r = await session.execute(text("""
                    SELECT home_lambda, away_lambda, lambda_model_version
                    FROM matches WHERE home_lambda IS NOT NULL LIMIT 5
                """))
                return r.fetchall()

        rows = asyncio.get_event_loop().run_until_complete(_check())
        if not rows:
            pytest.skip("No hay partidos con lambda backfilled")
        for row in rows:
            assert 0.20 <= row[0] <= 3.50
            assert 0.20 <= row[1] <= 3.00
            assert row[2] is not None

    def test_xg_columns_not_overwritten_by_lambda(self):
        from sqlalchemy import text
        db = make_db()

        async def _check():
            async with db._get_session() as session:
                r = await session.execute(text("""
                    SELECT home_xg, away_xg, home_lambda, away_lambda
                    FROM matches
                    WHERE home_xg IS NOT NULL AND home_lambda IS NOT NULL
                    LIMIT 5
                """))
                return r.fetchall()

        rows = asyncio.get_event_loop().run_until_complete(_check())
        if not rows:
            pytest.skip("No hay partidos con xG real y lambda")
        for row in rows:
            assert row[0] is not None and row[0] >= 0
            assert row[1] is not None and row[1] >= 0
            assert row[2] is not None and row[2] >= 0.20
            assert row[3] is not None and row[3] >= 0.20
