"""
Corrección Dixon-Coles para la matriz de probabilidades Poisson.

Ajusta la correlación en resultados de pocos goles (0-0, 1-0, 0-1, 1-1)
donde el modelo Poisson independiente subestima la dependencia entre equipos.

Referencia: Dixon & Coles (1997) "Modelling Association Football Scores
and Inefficiencies in the Football Betting Market"
"""

import logging
from typing import List

logger = logging.getLogger(__name__)


class DixonColesCorrector:
    """Aplica corrección Dixon-Coles a la matriz de probabilidades Poisson."""

    @staticmethod
    def tau(x: int, y: int, lam: float, mu: float, rho: float) -> float:
        """
        Factor de corrección tau(x, y, λ, μ, ρ).

        Solo aplica a celdas (0,0), (1,0), (0,1), (1,1).
        Para todas las demás, tau = 1.0.

        Si tau < 0, se limita a 0.0 con warning.
        """
        if x == 0 and y == 0:
            val = 1.0 - lam * mu * rho
        elif x == 1 and y == 0:
            val = 1.0 + mu * rho
        elif x == 0 and y == 1:
            val = 1.0 + lam * rho
        elif x == 1 and y == 1:
            val = 1.0 - rho
        else:
            return 1.0

        if val < 0.0:
            logger.warning(
                "tau negativo limitado a 0.0: tau(%d,%d,%.3f,%.3f,%.3f)=%.4f",
                x, y, lam, mu, rho, val,
            )
            return 0.0
        return val

    @classmethod
    def apply_correction(
        cls,
        matrix: List[List[float]],
        lambda_home: float,
        lambda_away: float,
        rho: float,
    ) -> List[List[float]]:
        """
        Aplica corrección Dixon-Coles y normaliza.

        Si rho == 0.0, retorna la matriz sin modificar.
        """
        if rho == 0.0:
            return matrix

        size = len(matrix)
        corrected = []
        for i in range(size):
            row = []
            for j in range(len(matrix[i])):
                factor = cls.tau(i, j, lambda_home, lambda_away, rho)
                row.append(matrix[i][j] * factor)
            corrected.append(row)

        return cls._normalize_matrix(corrected)

    @staticmethod
    def _normalize_matrix(matrix: List[List[float]]) -> List[List[float]]:
        """Normaliza la matriz para que la suma total sea 1.0."""
        total = sum(cell for row in matrix for cell in row)
        if total <= 0:
            return matrix
        return [[cell / total for cell in row] for row in matrix]
