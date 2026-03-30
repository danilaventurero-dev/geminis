"""
Tests para TruncationAnalyzer.

Incluye:
- P12: Propiedad masa perdida monotónica decreciente al incrementar MAX_GOALS
- Tests unitarios con lambdas conocidos
"""

import math
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from src.backtest.truncation_analyzer import TruncationAnalyzer, TruncationResult


@pytest.fixture
def analyzer():
    return TruncationAnalyzer()


# ============================================================
# Tests unitarios: _calculate_mass_lost
# ============================================================

class TestMassLost:
    """Tests para el cálculo de masa perdida."""

    def test_zero_lambda(self, analyzer):
        """Con λ=0, toda la masa está en k=0, nada se pierde."""
        assert analyzer._calculate_mass_lost(0.0, 8) == 0.0

    def test_small_lambda_no_loss(self, analyzer):
        """Con λ pequeño, MAX_GOALS=8 captura casi todo."""
        mass = analyzer._calculate_mass_lost(1.0, 8)
        assert mass < 0.001  # < 0.1%

    def test_large_lambda_has_loss(self, analyzer):
        """Con λ grande, MAX_GOALS=8 pierde masa significativa."""
        mass = analyzer._calculate_mass_lost(5.0, 8)
        # P(X>8 | λ=5) es pequeño pero medible
        assert mass > 0.0

    def test_very_large_lambda(self, analyzer):
        """Con λ=10, MAX_GOALS=8 pierde bastante masa."""
        mass = analyzer._calculate_mass_lost(10.0, 8)
        # P(X>8 | λ=10) es significativo
        assert mass > 0.1

    def test_mass_lost_decreases_with_max_goals(self, analyzer):
        """Más MAX_GOALS → menos masa perdida."""
        lam = 3.0
        m8 = analyzer._calculate_mass_lost(lam, 8)
        m12 = analyzer._calculate_mass_lost(lam, 12)
        m16 = analyzer._calculate_mass_lost(lam, 16)
        assert m8 >= m12 >= m16

    def test_mass_lost_non_negative(self, analyzer):
        """La masa perdida nunca es negativa."""
        for lam in [0.0, 0.5, 1.0, 2.0, 3.0, 5.0]:
            mass = analyzer._calculate_mass_lost(lam, 8)
            assert mass >= 0.0


# ============================================================
# P12: Propiedad monotónica decreciente
# ============================================================

class TestMonotonicProperty:
    """P12: Masa perdida es monotónica decreciente al incrementar MAX_GOALS."""

    @given(
        lam=st.floats(min_value=0.1, max_value=8.0),
    )
    @settings(max_examples=100)
    def test_mass_lost_monotonic_decreasing(self, lam):
        """Para cualquier λ, mass_lost(mg) >= mass_lost(mg+1)."""
        analyzer = TruncationAnalyzer()
        prev = analyzer._calculate_mass_lost(lam, 4)
        for mg in range(5, 16):
            curr = analyzer._calculate_mass_lost(lam, mg)
            assert curr <= prev + 1e-15, (
                f"λ={lam}, mass_lost({mg})={curr} > mass_lost({mg-1})={prev}"
            )
            prev = curr

    @given(
        lam=st.floats(min_value=0.1, max_value=8.0),
    )
    @settings(max_examples=50)
    def test_mass_lost_bounded_0_1(self, lam):
        """La masa perdida siempre está en [0, 1]."""
        analyzer = TruncationAnalyzer()
        for mg in [4, 8, 12, 16, 20]:
            mass = analyzer._calculate_mass_lost(lam, mg)
            assert 0.0 <= mass <= 1.0


# ============================================================
# Tests unitarios: _find_optimal_max_goals
# ============================================================

class TestFindOptimal:
    """Tests para encontrar MAX_GOALS óptimo."""

    def test_small_lambdas_keep_8(self, analyzer):
        """Con lambdas pequeños, MAX_GOALS=8 es suficiente."""
        lambdas = [1.0, 1.2, 0.8, 1.5, 1.1] * 20
        optimal = analyzer._find_optimal_max_goals(lambdas)
        assert optimal == 8

    def test_large_lambdas_need_more(self, analyzer):
        """Con lambdas grandes, se necesita más que 8."""
        lambdas = [5.0, 6.0, 7.0, 8.0] * 25
        optimal = analyzer._find_optimal_max_goals(lambdas)
        assert optimal > 8

    def test_empty_lambdas(self, analyzer):
        """Sin lambdas, retorna 8 por defecto."""
        assert analyzer._find_optimal_max_goals([]) == 8

    def test_mixed_lambdas(self, analyzer):
        """Con mezcla, el óptimo depende del percentil 95."""
        # 95 lambdas pequeños + 5 grandes
        lambdas = [1.0] * 95 + [10.0] * 5
        optimal = analyzer._find_optimal_max_goals(lambdas)
        # Los 5 grandes son exactamente 5%, así que con target 95%
        # los 95 pequeños ya cumplen → debería ser 8
        assert optimal == 8


# ============================================================
# Tests unitarios: analyze
# ============================================================

class TestAnalyze:
    """Tests para el análisis completo."""

    def test_empty_lambdas(self, analyzer):
        """Sin datos, resultado neutro."""
        result = analyzer.analyze([])
        assert result.total_lambdas_analyzed == 0
        assert result.needs_increase is False
        assert result.recommended_max_goals == 8
        assert result.computation_factor == 1.0

    def test_typical_football_lambdas(self, analyzer):
        """Lambdas típicos de fútbol (0.5-2.5) no necesitan aumento."""
        lambdas = [0.8, 1.2, 1.5, 1.0, 2.0, 0.6, 1.8, 1.3, 0.9, 1.1] * 10
        result = analyzer.analyze(lambdas)
        assert result.needs_increase is False
        assert result.recommended_max_goals == 8
        assert result.avg_mass_lost < 0.01

    def test_extreme_lambdas_need_increase(self, analyzer):
        """Lambdas extremos (>5) necesitan aumento."""
        lambdas = [6.0, 7.0, 8.0, 5.5, 6.5] * 20
        result = analyzer.analyze(lambdas)
        assert result.needs_increase is True
        assert result.recommended_max_goals > 8

    def test_computation_factor_correct(self, analyzer):
        """El factor de computación es (new+1)²/(old+1)²."""
        lambdas = [1.0] * 100
        result = analyzer.analyze(lambdas, current_max_goals=8)
        # Con lambdas pequeños, recommended=8, factor=1.0
        expected = (result.recommended_max_goals + 1) ** 2 / (8 + 1) ** 2
        assert abs(result.computation_factor - expected) < 1e-10

    def test_recommended_never_below_current(self, analyzer):
        """El recomendado nunca es menor que el actual."""
        lambdas = [0.5] * 100  # Muy pequeños
        result = analyzer.analyze(lambdas, current_max_goals=10)
        assert result.recommended_max_goals >= 10

    def test_max_mass_lost_is_maximum(self, analyzer):
        """max_mass_lost es el máximo de todas las masas perdidas."""
        lambdas = [1.0, 3.0, 5.0]
        result = analyzer.analyze(lambdas)
        # λ=5 tiene la mayor masa perdida
        max_individual = analyzer._calculate_mass_lost(5.0, 8)
        assert abs(result.max_mass_lost - max_individual) < 1e-10
