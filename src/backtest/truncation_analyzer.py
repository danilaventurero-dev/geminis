"""
Análisis de truncamiento de la matriz de probabilidades Poisson.

Evalúa si MAX_GOALS es suficiente para capturar la masa de probabilidad
relevante, o si lambdas altos causan pérdida significativa.
"""

import math
from dataclasses import dataclass
from typing import List


@dataclass
class TruncationResult:
    """Resultado del análisis de truncamiento."""
    current_max_goals: int
    total_lambdas_analyzed: int
    lambdas_above_threshold: int  # Masa perdida > 1%
    pct_above_threshold: float  # % de lambdas con masa perdida > 1%
    needs_increase: bool  # True si > 5% de lambdas superan threshold
    recommended_max_goals: int  # Valor mínimo para < 1% en 95% de casos
    computation_factor: float  # Factor de incremento en operaciones (new²/old²)
    avg_mass_lost: float
    max_mass_lost: float


class TruncationAnalyzer:
    """
    Analiza si MAX_GOALS causa truncamiento significativo.

    Para cada lambda, calcula la masa de probabilidad perdida:
    mass_lost = 1 - Σ(k=0 to MAX_GOALS) P(X=k; λ)

    Si mass_lost > 1% en más del 5% de los lambdas, recomienda
    incrementar MAX_GOALS.
    """

    MASS_THRESHOLD = 0.01  # 1%
    MATCH_THRESHOLD = 0.05  # 5% de lambdas

    @staticmethod
    def _poisson_pmf(k: int, lam: float) -> float:
        """P(X=k) para Poisson(λ)."""
        if lam <= 0:
            return 1.0 if k == 0 else 0.0
        return (math.exp(-lam) * (lam ** k)) / math.factorial(k)

    def _calculate_mass_lost(self, lam: float, max_goals: int) -> float:
        """
        Masa perdida = 1 - Σ(k=0..max_goals) P(X=k; λ).

        Equivalente a P(X > max_goals) para Poisson(λ).
        """
        cumulative = sum(self._poisson_pmf(k, lam) for k in range(max_goals + 1))
        return max(0.0, 1.0 - cumulative)

    def _find_optimal_max_goals(
        self, lambdas: List[float], target_pct: float = 0.95
    ) -> int:
        """
        Encuentra el MAX_GOALS mínimo tal que al menos target_pct
        de los lambdas tengan masa perdida < MASS_THRESHOLD.

        Busca desde 8 hasta 20.
        """
        if not lambdas:
            return 8

        for mg in range(8, 21):
            ok_count = sum(
                1 for lam in lambdas
                if self._calculate_mass_lost(lam, mg) < self.MASS_THRESHOLD
            )
            if ok_count / len(lambdas) >= target_pct:
                return mg

        return 20  # Máximo razonable

    def analyze(
        self,
        lambdas: List[float],
        current_max_goals: int = 8,
    ) -> TruncationResult:
        """
        Analiza truncamiento para un conjunto de lambdas.

        Args:
            lambdas: Lista de lambdas (home + away de todos los partidos)
            current_max_goals: Valor actual de MAX_GOALS (default 8)

        Returns:
            TruncationResult con diagnóstico y recomendación
        """
        if not lambdas:
            return TruncationResult(
                current_max_goals=current_max_goals,
                total_lambdas_analyzed=0,
                lambdas_above_threshold=0,
                pct_above_threshold=0.0,
                needs_increase=False,
                recommended_max_goals=current_max_goals,
                computation_factor=1.0,
                avg_mass_lost=0.0,
                max_mass_lost=0.0,
            )

        masses = [self._calculate_mass_lost(lam, current_max_goals) for lam in lambdas]
        above = sum(1 for m in masses if m > self.MASS_THRESHOLD)
        pct_above = above / len(lambdas)
        needs_increase = pct_above > self.MATCH_THRESHOLD

        recommended = self._find_optimal_max_goals(lambdas)
        if recommended < current_max_goals:
            recommended = current_max_goals

        comp_factor = (recommended + 1) ** 2 / (current_max_goals + 1) ** 2

        return TruncationResult(
            current_max_goals=current_max_goals,
            total_lambdas_analyzed=len(lambdas),
            lambdas_above_threshold=above,
            pct_above_threshold=pct_above,
            needs_increase=needs_increase,
            recommended_max_goals=recommended,
            computation_factor=comp_factor,
            avg_mass_lost=sum(masses) / len(masses),
            max_mass_lost=max(masses),
        )
