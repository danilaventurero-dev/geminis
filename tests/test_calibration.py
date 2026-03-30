"""
Tests para CalibrationAnalyzer.

Incluye:
- Test unitario Brier Score ejemplo conocido
- Test unitario ECE ejemplo conocido
- Test unitario bins con muestra insuficiente
- Test de propiedad P3 (Brier en [0,1])
- Test de propiedad P4 (ECE >= 0)
"""

import pytest
import numpy as np
from hypothesis import given, settings, strategies as st

from src.backtest.calibration import CalibrationAnalyzer, CalibrationResult


# ── Tests Unitarios ──────────────────────────────────────────────────


class TestBrierScore:
    """Verificar Brier Score con ejemplos conocidos."""

    def test_perfect_predictions(self):
        """Predicciones perfectas → Brier = 0."""
        analyzer = CalibrationAnalyzer()
        predicted = np.array([1.0, 0.0, 1.0, 0.0])
        actual = np.array([1, 0, 1, 0])
        result = analyzer.analyze(predicted, actual)
        assert result.brier_score == pytest.approx(0.0)

    def test_worst_predictions(self):
        """Predicciones invertidas → Brier = 1."""
        analyzer = CalibrationAnalyzer()
        predicted = np.array([0.0, 1.0, 0.0, 1.0])
        actual = np.array([1, 0, 1, 0])
        result = analyzer.analyze(predicted, actual)
        assert result.brier_score == pytest.approx(1.0)

    def test_random_baseline(self):
        """Predicción 0.5 para eventos 50/50 → Brier = 0.25."""
        analyzer = CalibrationAnalyzer()
        predicted = np.array([0.5, 0.5, 0.5, 0.5])
        actual = np.array([1, 0, 1, 0])
        result = analyzer.analyze(predicted, actual)
        assert result.brier_score == pytest.approx(0.25)

    def test_known_example(self):
        """Ejemplo numérico: (0.8-1)² + (0.3-0)² = 0.04 + 0.09 = 0.13 / 2 = 0.065."""
        analyzer = CalibrationAnalyzer()
        predicted = np.array([0.8, 0.3])
        actual = np.array([1, 0])
        result = analyzer.analyze(predicted, actual)
        assert result.brier_score == pytest.approx(0.065)

    def test_empty_input(self):
        analyzer = CalibrationAnalyzer()
        result = analyzer.analyze(np.array([]), np.array([]))
        assert result.brier_score == 0.0


class TestECE:
    """Verificar Expected Calibration Error."""

    def test_perfectly_calibrated(self):
        """Modelo perfectamente calibrado → ECE ≈ 0."""
        analyzer = CalibrationAnalyzer(n_bins=2)
        # Bin [0, 0.5): pred=0.25, actual=25% → error=0
        # Bin [0.5, 1]: pred=0.75, actual=75% → error=0
        predicted = np.array([0.25, 0.25, 0.25, 0.25, 0.75, 0.75, 0.75, 0.75])
        actual = np.array([0, 0, 0, 1, 1, 1, 1, 0])
        result = analyzer.analyze(predicted, actual)
        assert result.ece == pytest.approx(0.0)

    def test_ece_positive_for_miscalibrated(self):
        """Modelo mal calibrado → ECE > 0."""
        analyzer = CalibrationAnalyzer(n_bins=2)
        # Predice 0.9 pero solo acierta 50%
        predicted = np.array([0.9, 0.9, 0.9, 0.9])
        actual = np.array([1, 1, 0, 0])
        result = analyzer.analyze(predicted, actual)
        assert result.ece > 0

    def test_empty_input(self):
        analyzer = CalibrationAnalyzer()
        result = analyzer.analyze(np.array([]), np.array([]))
        assert result.ece == 0.0


class TestBins:
    """Verificar construcción de bins."""

    def test_insufficient_sample_marked(self):
        """Bins con < 10 predicciones marcados como is_sufficient=False."""
        analyzer = CalibrationAnalyzer(n_bins=10)
        # Solo 5 predicciones, todas en un bin
        predicted = np.array([0.51, 0.52, 0.53, 0.54, 0.55])
        actual = np.array([1, 0, 1, 0, 1])
        result = analyzer.analyze(predicted, actual)

        # El bin que contiene las predicciones debe tener is_sufficient=False
        populated_bins = [b for b in result.bins if b.count > 0]
        assert len(populated_bins) == 1
        assert populated_bins[0].is_sufficient is False
        assert populated_bins[0].count == 5

    def test_sufficient_sample_marked(self):
        """Bins con >= 10 predicciones marcados como is_sufficient=True."""
        analyzer = CalibrationAnalyzer(n_bins=2)
        predicted = np.array([0.7] * 15)
        actual = np.array([1] * 10 + [0] * 5)
        result = analyzer.analyze(predicted, actual)

        populated = [b for b in result.bins if b.count > 0]
        assert len(populated) == 1
        assert populated[0].is_sufficient is True

    def test_total_bins_equals_n_bins(self):
        analyzer = CalibrationAnalyzer(n_bins=5)
        predicted = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
        actual = np.array([0, 0, 1, 1, 1])
        result = analyzer.analyze(predicted, actual)
        assert len(result.bins) == 5


class TestReliabilityDiagramData:
    """Verificar datos para reliability diagram."""

    def test_diagram_data_structure(self):
        analyzer = CalibrationAnalyzer(n_bins=5)
        predicted = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
        actual = np.array([0, 0, 1, 1, 1])
        result = analyzer.analyze(predicted, actual)

        data = analyzer.generate_reliability_diagram_data(result)
        assert "x" in data
        assert "y" in data
        assert "diagonal" in data
        assert "counts" in data
        assert data["diagonal"] == [0.0, 1.0]
        assert len(data["x"]) == len(data["y"]) == len(data["counts"])


class TestAnalyzeMetadata:
    """Verificar que metadata se propaga."""

    def test_market_type_and_league(self):
        analyzer = CalibrationAnalyzer()
        predicted = np.array([0.5])
        actual = np.array([1])
        result = analyzer.analyze(
            predicted, actual, market_type="over_2.5", league_name="Premier"
        )
        assert result.market_type == "over_2.5"
        assert result.league_name == "Premier"
        assert result.total_predictions == 1


# ── Property-Based Tests ─────────────────────────────────────────────

prob_array_st = st.lists(
    st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    min_size=1,
    max_size=200,
)
binary_st = st.integers(min_value=0, max_value=1)


class TestBrierScoreProperty:
    """P3: Brier Score siempre en [0, 1]."""

    @given(
        probs=prob_array_st,
        data=st.data(),
    )
    @settings(max_examples=200)
    def test_brier_in_range(self, probs, data):
        outcomes = [data.draw(binary_st) for _ in probs]
        analyzer = CalibrationAnalyzer()
        result = analyzer.analyze(np.array(probs), np.array(outcomes))
        assert 0.0 <= result.brier_score <= 1.0


class TestECEProperty:
    """P4: ECE siempre >= 0."""

    @given(
        probs=prob_array_st,
        data=st.data(),
    )
    @settings(max_examples=200)
    def test_ece_non_negative(self, probs, data):
        outcomes = [data.draw(binary_st) for _ in probs]
        analyzer = CalibrationAnalyzer()
        result = analyzer.analyze(np.array(probs), np.array(outcomes))
        assert result.ece >= 0.0
