"""
Tests para DixonColesCorrector y su integración con PoissonModel.

Incluye:
- P8: Propiedad de identidad (rho=0 no modifica)
- P9: Propiedad de normalización (suma=1.0)
- P10: Propiedad tau >= 0
- Test unitario con ejemplo numérico rho conocido
- Tests de backward compatibility con PoissonModel
"""

import math
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from src.domain.services.dixon_coles import DixonColesCorrector
from src.domain.services.poisson_model import PoissonModel


# ============================================================
# Estrategias Hypothesis
# ============================================================

# Lambdas realistas para fútbol
lambda_strategy = st.floats(min_value=0.3, max_value=3.5)

# Rho típico Dixon-Coles: negativo y pequeño en magnitud
rho_strategy = st.floats(min_value=-0.3, max_value=0.3)

# Rho no-cero para tests que requieren corrección activa
rho_nonzero_strategy = st.one_of(
    st.floats(min_value=-0.3, max_value=-0.01),
    st.floats(min_value=0.01, max_value=0.3),
)


# ============================================================
# Tests unitarios: tau()
# ============================================================

class TestTau:
    """Tests para la función tau de Dixon-Coles."""

    def test_tau_0_0(self):
        """tau(0,0) = 1 - λμρ"""
        lam, mu, rho = 1.5, 1.2, -0.1
        expected = 1.0 - 1.5 * 1.2 * (-0.1)
        result = DixonColesCorrector.tau(0, 0, lam, mu, rho)
        assert abs(result - expected) < 1e-10

    def test_tau_1_0(self):
        """tau(1,0) = 1 + μρ"""
        lam, mu, rho = 1.5, 1.2, -0.1
        expected = 1.0 + 1.2 * (-0.1)
        result = DixonColesCorrector.tau(1, 0, lam, mu, rho)
        assert abs(result - expected) < 1e-10

    def test_tau_0_1(self):
        """tau(0,1) = 1 + λρ"""
        lam, mu, rho = 1.5, 1.2, -0.1
        expected = 1.0 + 1.5 * (-0.1)
        result = DixonColesCorrector.tau(0, 1, lam, mu, rho)
        assert abs(result - expected) < 1e-10

    def test_tau_1_1(self):
        """tau(1,1) = 1 - ρ"""
        rho = -0.1
        expected = 1.0 - (-0.1)
        result = DixonColesCorrector.tau(1, 1, 1.5, 1.2, rho)
        assert abs(result - expected) < 1e-10

    def test_tau_other_cells_are_1(self):
        """Para celdas fuera de (0,0),(1,0),(0,1),(1,1), tau = 1.0"""
        for x in range(5):
            for y in range(5):
                if (x, y) in [(0, 0), (1, 0), (0, 1), (1, 1)]:
                    continue
                result = DixonColesCorrector.tau(x, y, 1.5, 1.2, -0.2)
                assert result == 1.0, f"tau({x},{y}) should be 1.0, got {result}"

    def test_tau_negative_clamped_to_zero(self):
        """Si tau < 0, se limita a 0.0."""
        # rho muy grande positivo puede hacer tau(0,0) = 1 - λμρ < 0
        result = DixonColesCorrector.tau(0, 0, 2.0, 2.0, 0.3)
        # 1 - 2*2*0.3 = 1 - 1.2 = -0.2 → clamped to 0.0
        assert result == 0.0


# ============================================================
# P8: Propiedad de identidad (rho=0)
# ============================================================

class TestIdentityProperty:
    """P8: Con rho=0, la corrección no modifica la matriz."""

    @given(
        home_xg=lambda_strategy,
        away_xg=lambda_strategy,
    )
    @settings(max_examples=50)
    def test_rho_zero_returns_same_matrix(self, home_xg, away_xg):
        """score_matrix con rho=0 debe ser idéntica a Poisson independiente."""
        matrix_base = PoissonModel.score_matrix(home_xg, away_xg, rho=0.0)
        matrix_no_rho = PoissonModel.score_matrix(home_xg, away_xg)

        for i in range(len(matrix_base)):
            for j in range(len(matrix_base[i])):
                assert abs(matrix_base[i][j] - matrix_no_rho[i][j]) < 1e-12

    def test_apply_correction_rho_zero_noop(self):
        """apply_correction con rho=0 retorna la misma matriz."""
        matrix = [[0.1, 0.2], [0.3, 0.4]]
        result = DixonColesCorrector.apply_correction(matrix, 1.5, 1.2, 0.0)
        assert result is matrix  # Mismo objeto, no copia


# ============================================================
# P9: Propiedad de normalización (suma=1.0)
# ============================================================

class TestNormalizationProperty:
    """P9: La matriz corregida siempre suma 1.0."""

    @given(
        home_xg=lambda_strategy,
        away_xg=lambda_strategy,
        rho=rho_strategy,
    )
    @settings(max_examples=100)
    def test_corrected_matrix_sums_to_one(self, home_xg, away_xg, rho):
        """La matriz con Dixon-Coles siempre debe sumar ~1.0."""
        matrix = PoissonModel.score_matrix(home_xg, away_xg, rho=rho)
        total = sum(cell for row in matrix for cell in row)
        assert abs(total - 1.0) < 0.02, f"Matrix sum = {total}, expected ~1.0"

    @given(
        home_xg=lambda_strategy,
        away_xg=lambda_strategy,
        rho=rho_nonzero_strategy,
    )
    @settings(max_examples=50)
    def test_normalized_after_correction(self, home_xg, away_xg, rho):
        """Después de corrección, la normalización mantiene suma=1.0."""
        # Construir matriz Poisson pura
        home_probs = PoissonModel.goal_probabilities(home_xg)
        away_probs = PoissonModel.goal_probabilities(away_xg)
        raw = []
        for i in range(PoissonModel.MAX_GOALS + 1):
            row = [home_probs[i] * away_probs[j] for j in range(PoissonModel.MAX_GOALS + 1)]
            raw.append(row)

        corrected = DixonColesCorrector.apply_correction(raw, home_xg, away_xg, rho)
        total = sum(cell for row in corrected for cell in row)
        # Normalización debe ser exacta
        assert abs(total - 1.0) < 1e-10, f"Normalized sum = {total}"


# ============================================================
# P10: Propiedad tau >= 0
# ============================================================

class TestTauNonNegativeProperty:
    """P10: tau siempre retorna >= 0."""

    @given(
        x=st.integers(min_value=0, max_value=8),
        y=st.integers(min_value=0, max_value=8),
        lam=lambda_strategy,
        mu=lambda_strategy,
        rho=rho_strategy,
    )
    @settings(max_examples=200)
    def test_tau_always_non_negative(self, x, y, lam, mu, rho):
        """tau nunca retorna un valor negativo."""
        result = DixonColesCorrector.tau(x, y, lam, mu, rho)
        assert result >= 0.0, f"tau({x},{y},{lam},{mu},{rho}) = {result} < 0"


# ============================================================
# Test unitario: ejemplo numérico con rho conocido
# ============================================================

class TestNumericalExample:
    """Test con valores conocidos para verificar cálculos exactos."""

    def test_known_rho_negative(self):
        """
        Ejemplo: λ=1.5, μ=1.0, ρ=-0.1 (correlación negativa típica).
        
        Con ρ<0:
        - tau(0,0) = 1 - 1.5*1.0*(-0.1) = 1.15 → más 0-0
        - tau(1,0) = 1 + 1.0*(-0.1) = 0.90 → menos 1-0
        - tau(0,1) = 1 + 1.5*(-0.1) = 0.85 → menos 0-1
        - tau(1,1) = 1 - (-0.1) = 1.10 → más 1-1
        """
        lam, mu, rho = 1.5, 1.0, -0.1

        assert abs(DixonColesCorrector.tau(0, 0, lam, mu, rho) - 1.15) < 1e-10
        assert abs(DixonColesCorrector.tau(1, 0, lam, mu, rho) - 0.90) < 1e-10
        assert abs(DixonColesCorrector.tau(0, 1, lam, mu, rho) - 0.85) < 1e-10
        assert abs(DixonColesCorrector.tau(1, 1, lam, mu, rho) - 1.10) < 1e-10

    def test_correction_changes_low_score_cells(self):
        """La corrección modifica las celdas (0,0),(1,0),(0,1),(1,1)."""
        home_xg, away_xg, rho = 1.5, 1.0, -0.1

        matrix_base = PoissonModel.score_matrix(home_xg, away_xg, rho=0.0)
        matrix_dc = PoissonModel.score_matrix(home_xg, away_xg, rho=rho)

        # Las 4 celdas afectadas deben cambiar
        assert matrix_dc[0][0] != matrix_base[0][0]
        assert matrix_dc[1][0] != matrix_base[1][0]
        assert matrix_dc[0][1] != matrix_base[0][1]
        assert matrix_dc[1][1] != matrix_base[1][1]

        # Celdas no afectadas cambian solo por normalización
        # (la normalización redistribuye, así que todas cambian ligeramente)

    def test_negative_rho_increases_0_0(self):
        """Con ρ<0, P(0-0) aumenta (equipos más correlacionados en defensa)."""
        home_xg, away_xg = 1.5, 1.0

        matrix_base = PoissonModel.score_matrix(home_xg, away_xg, rho=0.0)
        matrix_dc = PoissonModel.score_matrix(home_xg, away_xg, rho=-0.1)

        # tau(0,0) = 1.18 > 1 → celda 0-0 sube (antes de normalización)
        # Después de normalización, el efecto relativo se mantiene
        ratio_00 = matrix_dc[0][0] / matrix_base[0][0]
        assert ratio_00 > 1.0, f"P(0-0) debería aumentar con rho<0, ratio={ratio_00}"

    def test_over_under_changes_with_rho(self):
        """Las probabilidades Over/Under cambian con Dixon-Coles."""
        home_xg, away_xg = 1.5, 1.0

        result_base = PoissonModel.calculate_over_under(home_xg, away_xg, 2.5)
        result_dc = PoissonModel.calculate_over_under(home_xg, away_xg, 2.5, rho=-0.1)

        # Con rho<0, más masa en resultados bajos → prob_under sube
        assert result_dc.prob_under > result_base.prob_under
        assert result_dc.prob_over < result_base.prob_over

        # Ambos deben sumar ~1.0
        assert abs(result_dc.prob_under + result_dc.prob_over - 1.0) < 1e-10


# ============================================================
# Backward compatibility: PoissonModel sin rho
# ============================================================

class TestBackwardCompatibility:
    """Los métodos de PoissonModel siguen funcionando sin rho."""

    def test_score_matrix_default_rho(self):
        """score_matrix sin rho explícito funciona igual que antes."""
        m1 = PoissonModel.score_matrix(1.5, 1.0)
        m2 = PoissonModel.score_matrix(1.5, 1.0, rho=0.0)
        for i in range(len(m1)):
            for j in range(len(m1[i])):
                assert abs(m1[i][j] - m2[i][j]) < 1e-12

    def test_calculate_over_under_default_rho(self):
        """calculate_over_under sin rho funciona igual."""
        r1 = PoissonModel.calculate_over_under(1.5, 1.0, 2.5)
        r2 = PoissonModel.calculate_over_under(1.5, 1.0, 2.5, rho=0.0)
        assert abs(r1.prob_over - r2.prob_over) < 1e-12
        assert abs(r1.prob_under - r2.prob_under) < 1e-12

    def test_calculate_all_lines_default_rho(self):
        """calculate_all_lines sin rho funciona igual."""
        r1 = PoissonModel.calculate_all_lines(1.5, 1.0)
        r2 = PoissonModel.calculate_all_lines(1.5, 1.0, rho=0.0)
        for a, b in zip(r1, r2):
            assert abs(a.prob_over - b.prob_over) < 1e-12

    def test_calculate_with_market_default_rho(self):
        """calculate_with_market sin rho funciona igual."""
        r1 = PoissonModel.calculate_with_market(1.5, 1.0, 2.5, 2.10, 1.80)
        r2 = PoissonModel.calculate_with_market(1.5, 1.0, 2.5, 2.10, 1.80, rho=0.0)
        assert abs(r1.edge - r2.edge) < 1e-12
        assert r1.bet_type == r2.bet_type

    def test_calculate_all_lines_with_rho(self):
        """calculate_all_lines propaga rho correctamente."""
        r_base = PoissonModel.calculate_all_lines(1.5, 1.0)
        r_dc = PoissonModel.calculate_all_lines(1.5, 1.0, rho=-0.3)

        # Con rho fuerte, la diferencia es medible
        diffs = [abs(a.prob_over - b.prob_over) for a, b in zip(r_base, r_dc)]
        assert max(diffs) > 0.0, "Al menos una línea debe cambiar con rho != 0"

    def test_calculate_with_market_with_rho(self):
        """calculate_with_market propaga rho correctamente."""
        r_base = PoissonModel.calculate_with_market(1.5, 1.0, 2.5, 2.10, 1.80)
        r_dc = PoissonModel.calculate_with_market(1.5, 1.0, 2.5, 2.10, 1.80, rho=-0.3)

        # Probabilidades deben diferir
        assert abs(r_base.prob_over - r_dc.prob_over) > 0.0
