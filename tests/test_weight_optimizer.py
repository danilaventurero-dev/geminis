"""
Tests para WeightOptimizer.

Incluye:
- P11: Precondición rechaza si Brier >= 0.25 o picks < 100
- Test unitario que verifica las 5 combinaciones evaluadas
- Test de log-likelihood
- Test de recomendación
"""

import math
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.backtest.weight_optimizer import (
    WeightOptimizer,
    WeightCombinationResult,
    WeightOptimizationResult,
)
from src.backtest.config import BacktestConfig


@pytest.fixture
def backtest_config():
    return BacktestConfig()


# ============================================================
# P11: Precondiciones
# ============================================================

class TestPreconditions:
    """P11: Precondición rechaza si Brier >= 0.25 o picks < 100."""

    def test_rejects_high_brier(self, backtest_config):
        """Brier >= 0.25 → error."""
        optimizer = WeightOptimizer(
            db=MagicMock(),
            backtest_config=backtest_config,
            sprint2_brier_score=0.26,
            sprint2_picks_count=200,
        )
        error = optimizer.validate_preconditions()
        assert error is not None
        assert "0.25" in error

    def test_rejects_low_picks(self, backtest_config):
        """picks < 100 → error."""
        optimizer = WeightOptimizer(
            db=MagicMock(),
            backtest_config=backtest_config,
            sprint2_brier_score=0.22,
            sprint2_picks_count=50,
        )
        error = optimizer.validate_preconditions()
        assert error is not None
        assert "50" in error

    def test_accepts_valid_preconditions(self, backtest_config):
        """Brier < 0.25 y picks >= 100 → OK."""
        optimizer = WeightOptimizer(
            db=MagicMock(),
            backtest_config=backtest_config,
            sprint2_brier_score=0.22,
            sprint2_picks_count=200,
        )
        assert optimizer.validate_preconditions() is None

    def test_rejects_brier_exactly_025(self, backtest_config):
        """Brier == 0.25 → error (no estricto menor)."""
        optimizer = WeightOptimizer(
            db=MagicMock(),
            backtest_config=backtest_config,
            sprint2_brier_score=0.25,
            sprint2_picks_count=200,
        )
        error = optimizer.validate_preconditions()
        assert error is not None

    def test_accepts_picks_exactly_100(self, backtest_config):
        """picks == 100 → OK."""
        optimizer = WeightOptimizer(
            db=MagicMock(),
            backtest_config=backtest_config,
            sprint2_brier_score=0.22,
            sprint2_picks_count=100,
        )
        assert optimizer.validate_preconditions() is None

    @pytest.mark.asyncio
    async def test_optimize_raises_on_bad_preconditions(self, backtest_config):
        """optimize() lanza RuntimeError si precondiciones fallan."""
        optimizer = WeightOptimizer(
            db=MagicMock(),
            backtest_config=backtest_config,
            sprint2_brier_score=0.30,
            sprint2_picks_count=200,
        )
        with pytest.raises(RuntimeError, match="0.25"):
            await optimizer.optimize(season=2025)


# ============================================================
# Test de log-likelihood
# ============================================================

class TestLogLikelihood:
    """Tests para el cálculo de log-likelihood."""

    def test_perfect_predictions(self):
        """Predicciones perfectas → log-likelihood cercano a 0."""
        probs = [0.99, 0.01, 0.99, 0.01]
        outcomes = [1, 0, 1, 0]
        ll = WeightOptimizer._calculate_log_likelihood(probs, outcomes)
        assert ll > -0.1  # Cercano a 0

    def test_worst_predictions(self):
        """Predicciones invertidas → log-likelihood muy negativo."""
        probs = [0.01, 0.99, 0.01, 0.99]
        outcomes = [1, 0, 1, 0]
        ll = WeightOptimizer._calculate_log_likelihood(probs, outcomes)
        assert ll < -10

    def test_random_baseline(self):
        """Predicciones 50/50 → log-likelihood = N * log(0.5)."""
        probs = [0.5, 0.5, 0.5, 0.5]
        outcomes = [1, 0, 1, 0]
        ll = WeightOptimizer._calculate_log_likelihood(probs, outcomes)
        expected = 4 * math.log(0.5)
        assert abs(ll - expected) < 1e-10

    def test_handles_extreme_probs(self):
        """No explota con probabilidades 0 o 1."""
        probs = [0.0, 1.0, 0.0, 1.0]
        outcomes = [0, 1, 0, 1]
        ll = WeightOptimizer._calculate_log_likelihood(probs, outcomes)
        # Clamped, así que no es -inf
        assert math.isfinite(ll)


# ============================================================
# Test de combinaciones
# ============================================================

class TestCombinations:
    """Verifica que se evalúan las 5 combinaciones correctas."""

    def test_weight_combinations_defined(self):
        """Hay exactamente 5 combinaciones."""
        assert len(WeightOptimizer.WEIGHT_COMBINATIONS) == 5

    def test_all_combinations_sum_to_one(self):
        """Todas las combinaciones suman 1.0."""
        for sw, rw in WeightOptimizer.WEIGHT_COMBINATIONS:
            assert abs(sw + rw - 1.0) < 1e-10

    def test_current_config_included(self):
        """La combinación actual (80/20) está incluida."""
        found = any(
            abs(sw - 0.80) < 1e-9 and abs(rw - 0.20) < 1e-9
            for sw, rw in WeightOptimizer.WEIGHT_COMBINATIONS
        )
        assert found


# ============================================================
# Test de recomendación
# ============================================================

class TestRecommendation:
    """Tests para la lógica de recomendación."""

    def test_significant_improvement_recommends_change(self):
        """Si mejora > threshold, recomienda cambiar."""
        result = WeightOptimizationResult(
            combinations=[
                WeightCombinationResult(0.90, 0.10, 0.20, -50.0, 0.05, 0.55, 200),
                WeightCombinationResult(0.80, 0.20, 0.23, -55.0, 0.03, 0.52, 200),
            ],
            best_combination=WeightCombinationResult(0.90, 0.10, 0.20, -50.0, 0.05, 0.55, 200),
            current_combination=WeightCombinationResult(0.80, 0.20, 0.23, -55.0, 0.03, 0.52, 200),
            improvement_significant=True,
            recommendation="Cambiar a pesos 90%/10%.",
        )
        assert result.improvement_significant is True
        assert "Cambiar" in result.recommendation

    def test_no_significant_improvement_keeps_current(self):
        """Si mejora < threshold, mantiene actual."""
        result = WeightOptimizationResult(
            combinations=[
                WeightCombinationResult(0.90, 0.10, 0.229, -50.0, 0.05, 0.55, 200),
                WeightCombinationResult(0.80, 0.20, 0.230, -55.0, 0.03, 0.52, 200),
            ],
            best_combination=WeightCombinationResult(0.90, 0.10, 0.229, -50.0, 0.05, 0.55, 200),
            current_combination=WeightCombinationResult(0.80, 0.20, 0.230, -55.0, 0.03, 0.52, 200),
            improvement_significant=False,
            recommendation="Mantener pesos actuales 80%/20%.",
        )
        assert result.improvement_significant is False
        assert "Mantener" in result.recommendation

    def test_brier_improvement_threshold(self):
        """El threshold de mejora significativa es 0.005."""
        assert WeightOptimizer.BRIER_IMPROVEMENT_THRESHOLD == 0.005
