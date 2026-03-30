"""
CoverageAnalyzerProvider — Implementación de LeagueCoverageProvider
que usa CoverageAnalyzer internamente.

Capa: Infrastructure (implementa interfaz del domain).
"""

from src.application.sync.coverage_analyzer import CoverageAnalyzer
from src.domain.repositories.league_coverage_provider import LeagueCoverageProvider


class CoverageAnalyzerProvider:
    """
    Implementa LeagueCoverageProvider delegando a CoverageAnalyzer.

    Cachea resultados por (season) para evitar queries repetidas
    dentro de la misma ejecución.
    """

    def __init__(self, coverage_analyzer: CoverageAnalyzer):
        self._analyzer = coverage_analyzer
        self._cache: dict[tuple[int], dict[int, float]] = {}

    async def get_coverage(
        self, league_external_id: int, season: int
    ) -> float:
        """Retorna cobertura xG (0.0-100.0) para una liga y temporada."""
        if season not in self._cache:
            coverages = await self._analyzer.analyze_coverage(season)
            self._cache[season] = {
                c.league_external_id: c.coverage_pct for c in coverages
            }

        return self._cache.get(season, {}).get(league_external_id, 0.0)
