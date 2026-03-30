"""
Tests para DataQualityConfig.

Incluye tests unitarios y property-based tests (P2: Activación de Liga Consistente).
"""

import pytest
from hypothesis import given, settings, strategies as st

from src.domain.models.data_quality_config import DataQualityConfig


# ── Tests Unitarios ──────────────────────────────────────────────────


class TestDataQualityConfigDefaults:
    """Verificar valores por defecto."""

    def test_default_min_xg_coverage(self):
        config = DataQualityConfig()
        assert config.min_xg_coverage_pct == 70.0

    def test_default_excluded_leagues_empty(self):
        config = DataQualityConfig()
        assert config.excluded_leagues == set()

    def test_default_forced_active_leagues_empty(self):
        config = DataQualityConfig()
        assert config.forced_active_leagues == set()

    def test_custom_values(self):
        config = DataQualityConfig(
            min_xg_coverage_pct=50.0,
            excluded_leagues={100, 200},
            forced_active_leagues={300},
        )
        assert config.min_xg_coverage_pct == 50.0
        assert config.excluded_leagues == {100, 200}
        assert config.forced_active_leagues == {300}


class TestDataQualityConfigValidation:
    """Verificar validación de parámetros."""

    def test_negative_coverage_raises(self):
        with pytest.raises(ValueError, match="entre 0 y 100"):
            DataQualityConfig(min_xg_coverage_pct=-1.0)

    def test_over_100_coverage_raises(self):
        with pytest.raises(ValueError, match="entre 0 y 100"):
            DataQualityConfig(min_xg_coverage_pct=100.1)

    def test_zero_coverage_valid(self):
        config = DataQualityConfig(min_xg_coverage_pct=0.0)
        assert config.min_xg_coverage_pct == 0.0

    def test_100_coverage_valid(self):
        config = DataQualityConfig(min_xg_coverage_pct=100.0)
        assert config.min_xg_coverage_pct == 100.0


class TestIsLeagueActive:
    """Verificar lógica de activación con overrides."""

    def test_excluded_league_always_inactive(self):
        config = DataQualityConfig(
            min_xg_coverage_pct=50.0,
            excluded_leagues={42},
        )
        # Incluso con 100% cobertura, excluida es inactiva
        assert config.is_league_active(42, 100.0) is False

    def test_forced_active_league_always_active(self):
        config = DataQualityConfig(
            min_xg_coverage_pct=90.0,
            forced_active_leagues={99},
        )
        # Incluso con 0% cobertura, forzada es activa
        assert config.is_league_active(99, 0.0) is True

    def test_excluded_takes_priority_over_forced(self):
        config = DataQualityConfig(
            excluded_leagues={10},
            forced_active_leagues={10},
        )
        # excluded tiene prioridad sobre forced
        assert config.is_league_active(10, 100.0) is False

    def test_coverage_above_threshold_active(self):
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        assert config.is_league_active(1, 75.0) is True

    def test_coverage_below_threshold_inactive(self):
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        assert config.is_league_active(1, 65.0) is False

    def test_coverage_exactly_at_threshold_active(self):
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        assert config.is_league_active(1, 70.0) is True


# ── Property-Based Tests (P2: Activación de Liga Consistente) ────────


league_id_st = st.integers(min_value=1, max_value=10000)
coverage_st = st.floats(
    min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False
)
threshold_st = st.floats(
    min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False
)
league_set_st = st.frozensets(
    st.integers(min_value=1, max_value=10000), max_size=20
)


class TestIsLeagueActiveProperty:
    """P2: Activación de Liga Consistente."""

    @given(league_id=league_id_st, coverage=coverage_st)
    @settings(max_examples=100)
    def test_excluded_always_false(self, league_id, coverage):
        """Liga en excluded_leagues siempre retorna False."""
        config = DataQualityConfig(excluded_leagues={league_id})
        assert config.is_league_active(league_id, coverage) is False

    @given(league_id=league_id_st, coverage=coverage_st)
    @settings(max_examples=100)
    def test_forced_always_true_if_not_excluded(self, league_id, coverage):
        """Liga en forced_active_leagues retorna True si no está excluida."""
        config = DataQualityConfig(forced_active_leagues={league_id})
        assert config.is_league_active(league_id, coverage) is True

    @given(
        league_id=league_id_st,
        coverage=coverage_st,
        threshold=threshold_st,
    )
    @settings(max_examples=200)
    def test_coverage_threshold_consistent(
        self, league_id, coverage, threshold
    ):
        """
        Liga no en excluded ni forced: activa iff coverage >= threshold.
        """
        config = DataQualityConfig(min_xg_coverage_pct=threshold)
        result = config.is_league_active(league_id, coverage)
        assert result == (coverage >= threshold)

    @given(league_id=league_id_st, coverage=coverage_st)
    @settings(max_examples=100)
    def test_excluded_priority_over_forced(self, league_id, coverage):
        """excluded tiene prioridad sobre forced."""
        config = DataQualityConfig(
            excluded_leagues={league_id},
            forced_active_leagues={league_id},
        )
        assert config.is_league_active(league_id, coverage) is False
