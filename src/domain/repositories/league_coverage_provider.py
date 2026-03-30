"""
LeagueCoverageProvider — Puerto (interfaz) para obtener cobertura xG de una liga.

Capa: Domain (protocolo puro, sin dependencias de infraestructura).

Implementaciones posibles:
- CoverageAnalyzerProvider (usa CoverageAnalyzer, consulta DB en vivo)
- Futura: CachedCoverageProvider (lee de tabla materializada)
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class LeagueCoverageProvider(Protocol):
    """Protocolo para obtener cobertura de xG de una liga."""

    async def get_coverage(
        self, league_external_id: int, season: int
    ) -> float:
        """
        Retorna el porcentaje de cobertura xG para una liga y temporada.

        Returns:
            float entre 0.0 y 100.0
        """
        ...
