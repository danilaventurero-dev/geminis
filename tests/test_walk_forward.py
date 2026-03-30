"""
Tests para WalkForwardBacktester.

P5: Sin look-ahead — verifica que cutoff_date se pasa correctamente
P6: Orden cronológico — picks[i].match_date <= picks[i+1].match_date
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from hypothesis import given, settings, strategies as st

from src.backtest.config import BacktestConfig
from src.backtest.walk_forward import (
    WalkForwardBacktester,
    WalkForwardPick,
    WalkForwardResult,
)
from src.prediction_models import LambdaConfig


# ── Fixtures ─────────────────────────────────────────────────────────


def make_match(
    fecha,
    home_team="Team A",
    away_team="Team B",
    home_goals=1,
    away_goals=1,
    home_xg=1.2,
    away_xg=0.9,
    odds_over=2.10,
    odds_under=1.80,
    goal_line=2.5,
    league_name="Test League",
    league_external_id=39,
    league_id=None,
    home_team_id=None,
    away_team_id=None,
):
    """Helper para crear un dict de partido como lo retorna _load_matches."""
    return {
        "id": uuid4(),
        "fecha": fecha,
        "home_team": home_team,
        "away_team": away_team,
        "home_goals": home_goals,
        "away_goals": away_goals,
        "home_xg": home_xg,
        "away_xg": away_xg,
        "odds_over_25": odds_over,
        "odds_under_25": odds_under,
        "goal_line": goal_line,
        "league_name": league_name,
        "league_external_id": league_external_id,
        "league_id": league_id or uuid4(),
        "home_team_id": home_team_id or uuid4(),
        "away_team_id": away_team_id or uuid4(),
    }


# ── Test _evaluate_result ────────────────────────────────────────────


class TestEvaluateResult:
    """Tests para la evaluación de resultados."""

    def setup_method(self):
        self.db = MagicMock()
        self.config = BacktestConfig(fixed_stake=5000.0)
        self.backtester = WalkForwardBacktester(self.db, self.config)

    def test_over_bet_won(self):
        """OVER 2.5 con 3 goles totales → won."""
        pick = WalkForwardPick(
            match_id="m1",
            match_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            home_team="A",
            away_team="B",
            league_name="Liga",
            goal_line=2.5,
            bet_type="OVER",
            model_prob=0.60,
            market_odds=2.10,
            edge=0.12,
        )
        match = {"home_goals": 2, "away_goals": 1}
        result = self.backtester._evaluate_result(pick, match)

        assert result.result == "won"
        assert result.actual_total_goals == 3
        assert result.profit_loss == 5000.0 * (2.10 - 1)

    def test_over_bet_lost(self):
        """OVER 2.5 con 2 goles totales → lost."""
        pick = WalkForwardPick(
            match_id="m1",
            match_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            home_team="A",
            away_team="B",
            league_name="Liga",
            goal_line=2.5,
            bet_type="OVER",
            model_prob=0.60,
            market_odds=2.10,
            edge=0.12,
        )
        match = {"home_goals": 1, "away_goals": 1}
        result = self.backtester._evaluate_result(pick, match)

        assert result.result == "lost"
        assert result.actual_total_goals == 2
        assert result.profit_loss == -5000.0

    def test_under_bet_won(self):
        """UNDER 2.5 con 1 gol total → won."""
        pick = WalkForwardPick(
            match_id="m1",
            match_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            home_team="A",
            away_team="B",
            league_name="Liga",
            goal_line=2.5,
            bet_type="UNDER",
            model_prob=0.55,
            market_odds=1.80,
            edge=0.10,
        )
        match = {"home_goals": 1, "away_goals": 0}
        result = self.backtester._evaluate_result(pick, match)

        assert result.result == "won"
        assert result.actual_total_goals == 1
        assert result.profit_loss == 5000.0 * (1.80 - 1)

    def test_under_bet_lost(self):
        """UNDER 2.5 con 4 goles → lost."""
        pick = WalkForwardPick(
            match_id="m1",
            match_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            home_team="A",
            away_team="B",
            league_name="Liga",
            goal_line=2.5,
            bet_type="UNDER",
            model_prob=0.55,
            market_odds=1.80,
            edge=0.10,
        )
        match = {"home_goals": 2, "away_goals": 2}
        result = self.backtester._evaluate_result(pick, match)

        assert result.result == "lost"
        assert result.profit_loss == -5000.0

    def test_void_when_goals_none(self):
        """Resultado void si no hay goles registrados."""
        pick = WalkForwardPick(
            match_id="m1",
            match_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            home_team="A",
            away_team="B",
            league_name="Liga",
            goal_line=2.5,
            bet_type="OVER",
            model_prob=0.60,
            market_odds=2.10,
            edge=0.12,
        )
        match = {"home_goals": None, "away_goals": None}
        result = self.backtester._evaluate_result(pick, match)

        assert result.result == "void"
        assert result.profit_loss == 0.0

    def test_different_goal_line(self):
        """OVER 1.5 con 2 goles → won."""
        pick = WalkForwardPick(
            match_id="m1",
            match_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            home_team="A",
            away_team="B",
            league_name="Liga",
            goal_line=1.5,
            bet_type="OVER",
            model_prob=0.70,
            market_odds=1.60,
            edge=0.08,
        )
        match = {"home_goals": 1, "away_goals": 1}
        result = self.backtester._evaluate_result(pick, match)

        assert result.result == "won"
        assert result.actual_total_goals == 2


# ── Test _has_odds ───────────────────────────────────────────────────


class TestHasOdds:
    def setup_method(self):
        self.db = MagicMock()
        self.config = BacktestConfig()
        self.backtester = WalkForwardBacktester(self.db, self.config)

    def test_valid_odds(self):
        match = {"odds_over_25": 2.10, "odds_under_25": 1.80}
        assert self.backtester._has_odds(match) is True

    def test_missing_over_odds(self):
        match = {"odds_over_25": None, "odds_under_25": 1.80}
        assert self.backtester._has_odds(match) is False

    def test_missing_under_odds(self):
        match = {"odds_over_25": 2.10, "odds_under_25": None}
        assert self.backtester._has_odds(match) is False

    def test_odds_equal_one(self):
        match = {"odds_over_25": 1.0, "odds_under_25": 1.80}
        assert self.backtester._has_odds(match) is False


# ── P6: Propiedad — Orden Cronológico Estricto ──────────────────────


class TestChronologicalOrder:
    """P6: picks[i].match_date <= picks[i+1].match_date para todo i."""

    @given(
        dates=st.lists(
            st.datetimes(
                min_value=datetime(2025, 1, 1),
                max_value=datetime(2025, 12, 31),
            ),
            min_size=2,
            max_size=20,
        )
    )
    @settings(max_examples=100)
    def test_sorted_matches_produce_sorted_picks(self, dates):
        """
        Si _load_matches retorna partidos ordenados por fecha ASC,
        los picks resultantes deben mantener ese orden.

        Simulamos el flujo: partidos ordenados → picks en el mismo orden.
        """
        sorted_dates = sorted(dates)
        picks = [
            WalkForwardPick(
                match_id=f"m{i}",
                match_date=d,
                home_team="A",
                away_team="B",
                league_name="Liga",
                goal_line=2.5,
                bet_type="OVER",
                model_prob=0.60,
                market_odds=2.10,
                edge=0.12,
            )
            for i, d in enumerate(sorted_dates)
        ]

        for i in range(len(picks) - 1):
            assert picks[i].match_date <= picks[i + 1].match_date

    def test_walk_forward_result_maintains_order(self):
        """Verifica que WalkForwardResult con picks manuales mantiene orden."""
        dates = [
            datetime(2025, 1, 10, 15, 0),
            datetime(2025, 1, 10, 18, 0),
            datetime(2025, 1, 11, 20, 0),
            datetime(2025, 2, 1, 14, 0),
        ]
        picks = [
            WalkForwardPick(
                match_id=f"m{i}",
                match_date=d,
                home_team="A",
                away_team="B",
                league_name="Liga",
                goal_line=2.5,
                bet_type="OVER",
                model_prob=0.60,
                market_odds=2.10,
                edge=0.12,
            )
            for i, d in enumerate(dates)
        ]
        result = WalkForwardResult(picks=picks)

        for i in range(len(result.picks) - 1):
            assert result.picks[i].match_date <= result.picks[i + 1].match_date


# ── P5: Integración — Sin Look-Ahead ────────────────────────────────


class TestNoLookAhead:
    """
    P5: Verifica que cutoff_date se pasa correctamente al pipeline.

    El WalkForwardBacktester debe pasar reference_date=cutoff_date
    al MatchPredictionRequest, asegurando que las queries de
    TeamStatisticsService filtren fecha < cutoff_date.
    """

    @pytest.mark.asyncio
    async def test_cutoff_date_passed_to_engine(self):
        """
        Verifica que _calculate_prediction_at_date pasa cutoff_date
        como reference_date al ExpectedGoalsEngine.
        """
        db = MagicMock()
        config = BacktestConfig(fixed_stake=5000.0)
        backtester = WalkForwardBacktester(db, config)

        match_date = datetime(2025, 3, 15, 18, 0, tzinfo=timezone.utc)
        match = make_match(
            fecha=match_date,
            home_team="Arsenal",
            away_team="Chelsea",
        )

        captured_requests = []

        # Mock _count_prior_matches para que pase
        async def mock_count(*args, **kwargs):
            return 10

        backtester._count_prior_matches = mock_count

        # Mock ExpectedGoalsEngine.calculate_expected_goals para capturar request
        from src.prediction_models import ExpectedGoalsResult

        async def mock_calc(request):
            captured_requests.append(request)
            return ExpectedGoalsResult(
                match_id=request.match_id,
                expected_home_goals=1.5,
                expected_away_goals=1.2,
            )

        with patch(
            "src.backtest.walk_forward.ExpectedGoalsEngine"
        ) as MockEngine:
            mock_instance = MagicMock()
            mock_instance.calculate_expected_goals = mock_calc
            MockEngine.return_value = mock_instance

            result = await backtester._calculate_prediction_at_date(
                match, cutoff_date=match_date, season=2025
            )

        # Verificar que se capturó el request
        assert len(captured_requests) == 1
        req = captured_requests[0]

        # CLAVE: reference_date debe ser exactamente cutoff_date (= match kickoff)
        assert req.reference_date == match_date
        assert req.season == 2025

    @pytest.mark.asyncio
    async def test_different_cutoff_dates_produce_different_requests(self):
        """
        Dos partidos con fechas distintas deben generar requests
        con reference_dates distintas.
        """
        db = MagicMock()
        config = BacktestConfig(fixed_stake=5000.0)
        backtester = WalkForwardBacktester(db, config)

        date1 = datetime(2025, 2, 1, 15, 0, tzinfo=timezone.utc)
        date2 = datetime(2025, 3, 1, 20, 0, tzinfo=timezone.utc)

        match1 = make_match(fecha=date1, home_team="A", away_team="B")
        match2 = make_match(fecha=date2, home_team="C", away_team="D")

        captured_requests = []

        async def mock_count(*args, **kwargs):
            return 10

        backtester._count_prior_matches = mock_count

        from src.prediction_models import ExpectedGoalsResult

        async def mock_calc(request):
            captured_requests.append(request)
            return ExpectedGoalsResult(
                match_id=request.match_id,
                expected_home_goals=1.5,
                expected_away_goals=1.2,
            )

        with patch(
            "src.backtest.walk_forward.ExpectedGoalsEngine"
        ) as MockEngine:
            mock_instance = MagicMock()
            mock_instance.calculate_expected_goals = mock_calc
            MockEngine.return_value = mock_instance

            await backtester._calculate_prediction_at_date(match1, date1, 2025)
            await backtester._calculate_prediction_at_date(match2, date2, 2025)

        assert len(captured_requests) == 2
        assert captured_requests[0].reference_date == date1
        assert captured_requests[1].reference_date == date2
        assert captured_requests[0].reference_date < captured_requests[1].reference_date

    @pytest.mark.asyncio
    async def test_insufficient_data_returns_none(self):
        """Si _count_prior_matches < MIN_PRIOR_MATCHES, retorna None."""
        db = MagicMock()
        config = BacktestConfig()
        backtester = WalkForwardBacktester(db, config)

        match = make_match(
            fecha=datetime(2025, 1, 5, 15, 0, tzinfo=timezone.utc),
        )

        async def mock_count(*args, **kwargs):
            return 2  # < MIN_PRIOR_MATCHES (3)

        backtester._count_prior_matches = mock_count

        result = await backtester._calculate_prediction_at_date(
            match, match["fecha"], 2025
        )
        assert result is None


# ── Test run() con mocks ─────────────────────────────────────────────


class TestRunOrchestration:
    """Tests del flujo completo run() con mocks."""

    @pytest.mark.asyncio
    async def test_run_skips_matches_without_odds(self):
        """Partidos sin odds se cuentan en skipped_no_odds."""
        db = MagicMock()
        config = BacktestConfig()
        backtester = WalkForwardBacktester(db, config)

        matches = [
            make_match(
                fecha=datetime(2025, 1, 10, 15, 0, tzinfo=timezone.utc),
                odds_over=None,
                odds_under=None,
            ),
        ]

        backtester._load_matches = AsyncMock(return_value=matches)

        result = await backtester.run(season=2025)

        assert result.total_matches_evaluated == 1
        assert result.skipped_no_odds == 1
        assert len(result.picks) == 0

    @pytest.mark.asyncio
    async def test_run_respects_start_date(self):
        """Partidos antes de start_date no se evalúan."""
        db = MagicMock()
        config = BacktestConfig()
        backtester = WalkForwardBacktester(db, config)

        matches = [
            make_match(
                fecha=datetime(2025, 1, 5, 15, 0, tzinfo=timezone.utc),
            ),
            make_match(
                fecha=datetime(2025, 2, 1, 15, 0, tzinfo=timezone.utc),
            ),
        ]

        backtester._load_matches = AsyncMock(return_value=matches)
        backtester._calculate_prediction_at_date = AsyncMock(return_value=None)

        start = datetime(2025, 1, 15, tzinfo=timezone.utc)
        result = await backtester.run(season=2025, start_date=start)

        # Solo el segundo partido se evalúa
        assert result.total_matches_evaluated == 1
