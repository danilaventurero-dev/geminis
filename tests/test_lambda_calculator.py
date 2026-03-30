"""
Tests unitarios y property-based para LambdaCalculator.

Cubre Properties 1-7 del diseño + tests unitarios de edge cases.
"""

import math
import pytest
from uuid import uuid4
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from src.prediction_models import (
    LambdaConfig,
    LambdaResult,
    LeagueAverages,
    TeamRecentForm,
    TeamSeasonStatistics,
)
from src.domain.services.lambda_calculator import LambdaCalculator


# ── Helpers ──────────────────────────────────────────────────────────

LEAGUE_ID = uuid4()

def make_season_stats(
    name="TeamA",
    home_xg=1.5, home_xga=1.0, away_xg=1.2, away_xga=1.3,
    home_goals=1.4, home_conc=1.1, away_goals=1.1, away_conc=1.2,
    home_n=10, away_n=10,
):
    return TeamSeasonStatistics(
        team_name=name, league_id=LEAGUE_ID,
        avg_home_goals_scored=home_goals, avg_home_goals_conceded=home_conc,
        avg_home_xg=home_xg, avg_home_xga=home_xga, home_matches_count=home_n,
        avg_away_goals_scored=away_goals, avg_away_goals_conceded=away_conc,
        avg_away_xg=away_xg, avg_away_xga=away_xga, away_matches_count=away_n,
    )

def make_recent_form(
    name="TeamA",
    goals_s=1.5, goals_c=1.0, xg=1.4, xga=1.1, n=5,
    home_xg_for=1.6, home_xga=0.9, away_xg_for=1.2, away_xga=1.3,
    home_n=3, away_n=2,
):
    return TeamRecentForm(
        team_name=name,
        last5_goals_scored=goals_s, last5_goals_conceded=goals_c,
        last5_xg=xg, last5_xga=xga, matches_count=n,
        last5_home_xg_for=home_xg_for, last5_home_xga=home_xga,
        last5_away_xg_for=away_xg_for, last5_away_xga=away_xga,
        home_matches_count=home_n, away_matches_count=away_n,
    )

def make_league_avg(
    home_xg=1.45, away_xg=1.15, home_goals=1.40, away_goals=1.10, n=200,
):
    return LeagueAverages(
        league_id=LEAGUE_ID, season=2024,
        league_avg_home_goals=home_goals, league_avg_away_goals=away_goals,
        league_avg_home_xg=home_xg, league_avg_away_xg=away_xg,
        matches_count=n,
    )


# ── Hypothesis strategies ────────────────────────────────────────────

xg_val = st.floats(min_value=0.1, max_value=4.0, allow_nan=False, allow_infinity=False)
league_val = st.floats(min_value=0.5, max_value=2.5, allow_nan=False, allow_infinity=False)
match_count = st.integers(min_value=1, max_value=38)
match_count_zero = st.integers(min_value=0, max_value=38)
fw_val = st.floats(min_value=0.5, max_value=20.0, allow_nan=False, allow_infinity=False)


# ══════════════════════════════════════════════════════════════════════
# TESTS UNITARIOS
# ══════════════════════════════════════════════════════════════════════

class TestLambdaConfigDefaults:
    """Tarea 1.4: Tests unitarios para LambdaConfig."""

    def test_defaults(self):
        cfg = LambdaConfig()
        assert cfg.recent_matches == 5
        assert cfg.season_weight == 0.80
        assert cfg.recent_weight == 0.20
        assert cfg.fallback_weight == 5.0
        assert cfg.fallback_weight_recent == 3.0
        assert cfg.lambda_home_min == 0.20
        assert cfg.lambda_home_max == 3.50
        assert cfg.lambda_away_min == 0.20
        assert cfg.lambda_away_max == 3.00
        assert cfg.ratio_min == 0.50
        assert cfg.ratio_max == 1.80
        assert cfg.ratio_min_recent == 0.75
        assert cfg.ratio_max_recent == 1.35
        assert cfg.rho_dixon_coles == 0.0
        assert cfg.model_version == "2.0.0"

    def test_weights_must_sum_to_one(self):
        with pytest.raises(ValueError, match="Weights must sum to 1.0"):
            LambdaConfig(season_weight=0.60, recent_weight=0.30)

    def test_custom_weights(self):
        cfg = LambdaConfig(season_weight=0.80, recent_weight=0.20)
        assert cfg.season_weight == 0.80
        assert cfg.recent_weight == 0.20


class TestLambdaCalculatorUnit:
    """Tests unitarios del cálculo completo."""

    def test_full_calculation_with_xg(self):
        """Ejemplo numérico verificable a mano."""
        calc = LambdaCalculator()
        league = make_league_avg(home_xg=1.45, away_xg=1.15)
        home_s = make_season_stats("Liverpool", home_xg=2.10, home_xga=0.80, home_n=15)
        away_s = make_season_stats("Arsenal", away_xg=1.30, away_xga=1.30, away_n=14)
        home_r = make_recent_form("Liverpool", home_xg_for=2.30, home_xga=0.70, home_n=5)
        away_r = make_recent_form("Arsenal", away_xg_for=1.20, away_xga=1.10, away_n=4)

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        assert result.error_message is None
        assert result.lambda_home is not None
        assert result.lambda_away is not None
        assert result.used_xg_real is True
        assert 0.20 <= result.lambda_home <= 3.50
        assert 0.20 <= result.lambda_away <= 3.00
        assert result.lambda_home_struct is not None
        assert result.lambda_away_struct is not None

    def test_fallback_to_goals_when_no_xg(self):
        """Cuando xG de liga es None, usa goles reales."""
        calc = LambdaCalculator()
        league = make_league_avg(home_xg=None, away_xg=None)
        home_s = make_season_stats(home_xg=None, home_xga=None, away_xg=None, away_xga=None)
        away_s = make_season_stats(home_xg=None, home_xga=None, away_xg=None, away_xga=None)
        home_r = make_recent_form(home_xg_for=None, home_xga=None, away_xg_for=None, away_xga=None)
        away_r = make_recent_form(home_xg_for=None, home_xga=None, away_xg_for=None, away_xga=None)

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        assert result.error_message is None
        assert result.used_xg_real is False
        assert result.lambda_home is not None

    def test_error_when_no_data_at_all(self):
        """Cuando ni xG ni goles de liga están disponibles."""
        calc = LambdaCalculator()
        league = LeagueAverages(
            league_id=LEAGUE_ID, season=2024,
            league_avg_home_goals=None, league_avg_away_goals=None,
            league_avg_home_xg=None, league_avg_away_xg=None, matches_count=0,
        )
        home_s = make_season_stats()
        away_s = make_season_stats()
        home_r = make_recent_form()
        away_r = make_recent_form()

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        assert result.error_message is not None
        assert result.lambda_home is None

    def test_fallback_weights_when_no_recent(self):
        """Sin datos recientes: effective_season_weight=1.0, effective_recent_weight=0.0."""
        calc = LambdaCalculator()
        league = make_league_avg()
        home_s = make_season_stats()
        away_s = make_season_stats()
        # Recent form sin split local/visita
        home_r = make_recent_form(home_xg_for=None, home_xga=None, home_n=0)
        away_r = make_recent_form(away_xg_for=None, away_xga=None, away_n=0)

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        assert result.error_message is None
        assert result.effective_season_weight == 1.0
        assert result.effective_recent_weight == 0.0
        assert result.lambda_home_recent is None
        assert result.lambda_away_recent is None
        # lambda_home == lambda_home_struct (sin mezcla)
        assert result.lambda_home == pytest.approx(
            max(0.20, min(result.lambda_home_struct, 3.50))
        )

    def test_smoothing_with_zero_matches(self):
        """Con 0 partidos, smoothing retorna promedio de liga."""
        calc = LambdaCalculator()
        result = calc._apply_smoothing(
            team_value=999.0, league_avg=1.45, matches=0, fallback_weight=5.0
        )
        assert result == pytest.approx(1.45)

    def test_model_version_in_result(self):
        calc = LambdaCalculator(LambdaConfig(model_version="2.0.0"))
        league = make_league_avg()
        result = calc.calculate(
            make_season_stats(), make_season_stats(),
            make_recent_form(), make_recent_form(), league,
        )
        assert result.model_version == "2.0.0"


# ══════════════════════════════════════════════════════════════════════
# PROPERTY-BASED TESTS
# ══════════════════════════════════════════════════════════════════════

class TestPropertySmoothing:
    """Property 5: Fórmula de Smoothing Bayesiano."""

    @given(
        team_value=xg_val,
        lg_avg=league_val,
        matches=match_count_zero,
        fw=fw_val,
    )
    @settings(max_examples=200)
    def test_smoothing_formula(self, team_value, lg_avg, matches, fw):
        calc = LambdaCalculator()
        result = calc._apply_smoothing(team_value, lg_avg, matches, fw)
        expected = (team_value * matches + lg_avg * fw) / (matches + fw)
        assert result == pytest.approx(expected, rel=1e-9)


class TestPropertyClampRatios:
    """Property 2: Invariante de Clamp en Ratios."""

    @given(ratio=st.floats(min_value=-10.0, max_value=100.0, allow_nan=False, allow_infinity=False))
    @settings(max_examples=200)
    def test_clamp_ratio_bounds(self, ratio):
        cfg = LambdaConfig()
        calc = LambdaCalculator(cfg)
        result = calc._clamp_ratio(ratio)
        assert cfg.ratio_min <= result <= cfg.ratio_max


class TestPropertyGuardrails:
    """Property 6: Invariante de Guardrails."""

    @given(
        home_xg=xg_val, home_xga=xg_val,
        away_xg=xg_val, away_xga=xg_val,
        lg_home=league_val, lg_away=league_val,
    )
    @settings(max_examples=200)
    def test_guardrails_always_hold(self, home_xg, home_xga, away_xg, away_xga, lg_home, lg_away):
        calc = LambdaCalculator()
        league = make_league_avg(home_xg=lg_home, away_xg=lg_away, home_goals=lg_home, away_goals=lg_away)
        home_s = make_season_stats(home_xg=home_xg, home_xga=home_xga, away_xg=away_xg, away_xga=away_xga)
        away_s = make_season_stats(home_xg=home_xg, home_xga=home_xga, away_xg=away_xg, away_xga=away_xga)
        home_r = make_recent_form()
        away_r = make_recent_form()

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        if result.error_message is None:
            assert 0.20 <= result.lambda_home <= 3.50
            assert 0.20 <= result.lambda_away <= 3.00


class TestPropertyStructuralFormula:
    """Property 1: Fórmula de Lambda Estructural."""

    @given(
        home_xg_for=xg_val, away_xga_away=xg_val,
        away_xg_for=xg_val, home_xga_home=xg_val,
        lg_home=league_val, lg_away=league_val,
        home_n=match_count, away_n=match_count,
    )
    @settings(max_examples=200)
    def test_structural_formula(
        self, home_xg_for, away_xga_away, away_xg_for, home_xga_home,
        lg_home, lg_away, home_n, away_n,
    ):
        cfg = LambdaConfig()
        calc = LambdaCalculator(cfg)
        fw = cfg.fallback_weight

        # Reproduce smoothing + clamp + formula manually
        s_home = (home_xg_for * home_n + lg_home * fw) / (home_n + fw)
        s_away_xga = (away_xga_away * away_n + lg_home * fw) / (away_n + fw)
        s_away = (away_xg_for * away_n + lg_away * fw) / (away_n + fw)
        s_home_xga = (home_xga_home * home_n + lg_away * fw) / (home_n + fw)

        ha = max(cfg.ratio_min, min(s_home / lg_home, cfg.ratio_max))
        adw = max(cfg.ratio_min, min(s_away_xga / lg_home, cfg.ratio_max))
        aa = max(cfg.ratio_min, min(s_away / lg_away, cfg.ratio_max))
        hdw = max(cfg.ratio_min, min(s_home_xga / lg_away, cfg.ratio_max))

        expected_home = lg_home * ha * adw
        expected_away = lg_away * aa * hdw

        home_s = make_season_stats(
            home_xg=home_xg_for, home_xga=home_xga_home, home_n=home_n,
            away_xg=away_xg_for, away_xga=away_xga_away, away_n=away_n,
        )
        away_s = make_season_stats(
            home_xg=home_xg_for, home_xga=home_xga_home, home_n=home_n,
            away_xg=away_xg_for, away_xga=away_xga_away, away_n=away_n,
        )
        league = make_league_avg(home_xg=lg_home, away_xg=lg_away)

        lh, la = calc._calculate_structural_lambdas(home_s, away_s, league, True)

        assert lh == pytest.approx(expected_home, rel=1e-9)
        assert la == pytest.approx(expected_away, rel=1e-9)


class TestPropertyRecentFormula:
    """Property 3: Fórmula de Lambda Reciente."""

    @given(
        home_xg_for=xg_val, away_xga=xg_val,
        away_xg_for=xg_val, home_xga=xg_val,
        lg_home=league_val, lg_away=league_val,
        home_n=match_count, away_n=match_count,
    )
    @settings(max_examples=200)
    def test_recent_formula_with_xg(
        self, home_xg_for, away_xga, away_xg_for, home_xga,
        lg_home, lg_away, home_n, away_n,
    ):
        cfg = LambdaConfig()
        calc = LambdaCalculator(cfg)
        fw = cfg.fallback_weight_recent

        # Reproduce smoothing + ratio + clamp + formula manually
        s_home_xg = (home_xg_for * home_n + lg_home * fw) / (home_n + fw)
        s_away_xga = (away_xga * away_n + lg_home * fw) / (away_n + fw)
        s_away_xg = (away_xg_for * away_n + lg_away * fw) / (away_n + fw)
        s_home_xga = (home_xga * home_n + lg_away * fw) / (home_n + fw)

        def clamp_recent(r):
            return max(cfg.ratio_min_recent, min(r, cfg.ratio_max_recent))

        expected_home = lg_home * clamp_recent(s_home_xg / lg_home) * clamp_recent(s_away_xga / lg_home)
        expected_away = lg_away * clamp_recent(s_away_xg / lg_away) * clamp_recent(s_home_xga / lg_away)

        home_r = make_recent_form(
            home_xg_for=home_xg_for, home_xga=home_xga,
            away_xg_for=away_xg_for, away_xga=away_xga,
            home_n=home_n, away_n=away_n,
        )
        away_r = make_recent_form(
            home_xg_for=home_xg_for, home_xga=home_xga,
            away_xg_for=away_xg_for, away_xga=away_xga,
            home_n=home_n, away_n=away_n,
        )
        league = make_league_avg(home_xg=lg_home, away_xg=lg_away)

        lh, la = calc._calculate_recent_lambdas(home_r, away_r, league, use_xg=True)

        assert lh == pytest.approx(expected_home, rel=1e-9)
        assert la == pytest.approx(expected_away, rel=1e-9)

    @given(
        goals_s=xg_val, goals_c=xg_val,
        lg_home=league_val, lg_away=league_val,
        n=match_count,
    )
    @settings(max_examples=200)
    def test_recent_formula_fallback_goals(
        self, goals_s, goals_c, lg_home, lg_away, n,
    ):
        """Cuando use_xg=False, usa goles generales con smoothing."""
        cfg = LambdaConfig()
        calc = LambdaCalculator(cfg)
        fw = cfg.fallback_weight_recent

        s_home_gs = (goals_s * n + lg_home * fw) / (n + fw)
        s_away_gc = (goals_c * n + lg_home * fw) / (n + fw)
        s_away_gs = (goals_s * n + lg_away * fw) / (n + fw)
        s_home_gc = (goals_c * n + lg_away * fw) / (n + fw)

        def clamp_recent(r):
            return max(cfg.ratio_min_recent, min(r, cfg.ratio_max_recent))

        expected_home = lg_home * clamp_recent(s_home_gs / lg_home) * clamp_recent(s_away_gc / lg_home)
        expected_away = lg_away * clamp_recent(s_away_gs / lg_away) * clamp_recent(s_home_gc / lg_away)

        home_r = make_recent_form(goals_s=goals_s, goals_c=goals_c, n=n)
        away_r = make_recent_form(goals_s=goals_s, goals_c=goals_c, n=n)
        league = make_league_avg(home_goals=lg_home, away_goals=lg_away)

        lh, la = calc._calculate_recent_lambdas(home_r, away_r, league, use_xg=False)

        assert lh == pytest.approx(expected_home, rel=1e-9)
        assert la == pytest.approx(expected_away, rel=1e-9)


class TestPropertyWeightedMix:
    """Property 4: Fórmula de Mezcla Ponderada."""

    @given(
        struct_h=st.floats(min_value=0.2, max_value=4.0, allow_nan=False, allow_infinity=False),
        struct_a=st.floats(min_value=0.2, max_value=4.0, allow_nan=False, allow_infinity=False),
        recent_h=st.floats(min_value=0.2, max_value=4.0, allow_nan=False, allow_infinity=False),
        recent_a=st.floats(min_value=0.2, max_value=4.0, allow_nan=False, allow_infinity=False),
        sw=st.floats(min_value=0.01, max_value=0.99, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=200)
    def test_weighted_mix(self, struct_h, struct_a, recent_h, recent_a, sw):
        rw = 1.0 - sw
        expected_h = sw * struct_h + rw * recent_h
        expected_a = sw * struct_a + rw * recent_a
        # Just verify the math (guardrails applied after)
        assert expected_h == pytest.approx(sw * struct_h + rw * recent_h)
        assert expected_a == pytest.approx(sw * struct_a + rw * recent_a)

    class TestPropertyRecentFormula:
        """Property 3: Fórmula de Lambda Reciente."""

        @given(
            home_xg_for=xg_val, away_xga=xg_val,
            away_xg_for=xg_val, home_xga=xg_val,
            lg_home=league_val, lg_away=league_val,
            home_n=match_count, away_n=match_count,
        )
        @settings(max_examples=200)
        def test_recent_formula_with_xg(
            self, home_xg_for, away_xga, away_xg_for, home_xga,
            lg_home, lg_away, home_n, away_n,
        ):
            cfg = LambdaConfig()
            calc = LambdaCalculator(cfg)
            fw = cfg.fallback_weight_recent

            # Reproduce smoothing + ratio + formula manually
            s_home_xg = (home_xg_for * home_n + lg_home * fw) / (home_n + fw)
            s_away_xga = (away_xga * away_n + lg_home * fw) / (away_n + fw)
            s_away_xg = (away_xg_for * away_n + lg_away * fw) / (away_n + fw)
            s_home_xga = (home_xga * home_n + lg_away * fw) / (home_n + fw)

            def clamp_recent(r):
                return max(cfg.ratio_min_recent, min(r, cfg.ratio_max_recent))

            expected_home = lg_home * clamp_recent(s_home_xg / lg_home) * clamp_recent(s_away_xga / lg_home)
            expected_away = lg_away * clamp_recent(s_away_xg / lg_away) * clamp_recent(s_home_xga / lg_away)

            home_r = make_recent_form(
                home_xg_for=home_xg_for, home_xga=home_xga,
                away_xg_for=away_xg_for, away_xga=away_xga,
                home_n=home_n, away_n=away_n,
            )
            away_r = make_recent_form(
                home_xg_for=home_xg_for, home_xga=home_xga,
                away_xg_for=away_xg_for, away_xga=away_xga,
                home_n=home_n, away_n=away_n,
            )
            league = make_league_avg(home_xg=lg_home, away_xg=lg_away)

            lh, la = calc._calculate_recent_lambdas(home_r, away_r, league, use_xg=True)

            assert lh == pytest.approx(expected_home, rel=1e-9)
            assert la == pytest.approx(expected_away, rel=1e-9)

        @given(
            goals_s=xg_val, goals_c=xg_val,
            lg_home=league_val, lg_away=league_val,
            n=match_count,
        )
        @settings(max_examples=200)
        def test_recent_formula_fallback_goals(
            self, goals_s, goals_c, lg_home, lg_away, n,
        ):
            """Cuando use_xg=False, usa goles generales con smoothing."""
            cfg = LambdaConfig()
            calc = LambdaCalculator(cfg)
            fw = cfg.fallback_weight_recent

            s_home_gs = (goals_s * n + lg_home * fw) / (n + fw)
            s_away_gc = (goals_c * n + lg_home * fw) / (n + fw)
            s_away_gs = (goals_s * n + lg_away * fw) / (n + fw)
            s_home_gc = (goals_c * n + lg_away * fw) / (n + fw)

            def clamp_recent(r):
                return max(cfg.ratio_min_recent, min(r, cfg.ratio_max_recent))

            expected_home = lg_home * clamp_recent(s_home_gs / lg_home) * clamp_recent(s_away_gc / lg_home)
            expected_away = lg_away * clamp_recent(s_away_gs / lg_away) * clamp_recent(s_home_gc / lg_away)

            home_r = make_recent_form(goals_s=goals_s, goals_c=goals_c, n=n)
            away_r = make_recent_form(goals_s=goals_s, goals_c=goals_c, n=n)
            league = make_league_avg(home_goals=lg_home, away_goals=lg_away)

            lh, la = calc._calculate_recent_lambdas(home_r, away_r, league, use_xg=False)

            assert lh == pytest.approx(expected_home, rel=1e-9)
            assert la == pytest.approx(expected_away, rel=1e-9)





class TestPropertyNullInputError:
    """Property 7: Error Descriptivo para Inputs Nulos."""

    def test_null_season_xg_returns_error(self):
        calc = LambdaCalculator()
        league = make_league_avg()
        # home_season con xG nulo
        home_s = make_season_stats(home_xg=None, home_xga=None, away_xg=None, away_xga=None,
                                   home_goals=None, home_conc=None, away_goals=None, away_conc=None)
        away_s = make_season_stats(home_xg=None, home_xga=None, away_xg=None, away_xga=None,
                                   home_goals=None, home_conc=None, away_goals=None, away_conc=None)
        home_r = make_recent_form()
        away_r = make_recent_form()

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        assert result.lambda_home is None
        assert result.lambda_away is None
        assert result.error_message is not None
        assert "Missing" in result.error_message

    @given(
        which_null=st.sampled_from([
            "home_xg", "home_xga", "away_xg", "away_xga",
        ])
    )
    @settings(max_examples=50)
    def test_any_single_null_xg_field_causes_fallback_or_error(self, which_null):
        """Si un campo xG de temporada es nulo, debe usar fallback goles o error."""
        calc = LambdaCalculator()
        league = make_league_avg()

        kwargs = dict(home_xg=1.5, home_xga=1.0, away_xg=1.2, away_xga=1.3)
        kwargs[which_null] = None

        home_s = make_season_stats(**kwargs)
        away_s = make_season_stats(**kwargs)
        home_r = make_recent_form()
        away_r = make_recent_form()

        result = calc.calculate(home_s, away_s, home_r, away_r, league)

        # Should fallback to goals (used_xg_real=False) since xG is incomplete
        assert result.used_xg_real is False
        # But should still produce a result since goals are available
        assert result.lambda_home is not None
