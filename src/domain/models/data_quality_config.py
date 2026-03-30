"""
Configuración de calidad de datos, SEPARADA de LambdaConfig.

LambdaConfig → parámetros del cálculo de lambdas (pesos, límites, smoothing, rho)
DataQualityConfig → cobertura mínima de xG, ligas activas/inactivas

Son concerns distintos: uno es modelo, otro es datos.
"""

from dataclasses import dataclass, field
from typing import Set


@dataclass
class DataQualityConfig:
    """
    Configuración de calidad de datos para activación de ligas.

    Determina qué ligas tienen datos suficientes para ejecutar
    el modelo predictivo, basándose en cobertura de xG real.
    """

    # Cobertura mínima de xG para considerar una liga activa (%)
    min_xg_coverage_pct: float = 70.0

    # Ligas explícitamente excluidas (por external_id de API-Football)
    excluded_leagues: Set[int] = field(default_factory=set)

    # Ligas explícitamente incluidas (override de cobertura)
    forced_active_leagues: Set[int] = field(default_factory=set)

    def __post_init__(self):
        if self.min_xg_coverage_pct < 0 or self.min_xg_coverage_pct > 100:
            raise ValueError(
                f"min_xg_coverage_pct debe estar entre 0 y 100, "
                f"got {self.min_xg_coverage_pct}"
            )

    def is_league_active(
        self, league_external_id: int, coverage_pct: float
    ) -> bool:
        """
        Determina si una liga está activa según cobertura y overrides.

        Prioridad:
        1. excluded_leagues → False (siempre excluida)
        2. forced_active_leagues → True (siempre activa)
        3. coverage_pct >= min_xg_coverage_pct → True/False
        """
        if league_external_id in self.excluded_leagues:
            return False
        if league_external_id in self.forced_active_leagues:
            return True
        return coverage_pct >= self.min_xg_coverage_pct
