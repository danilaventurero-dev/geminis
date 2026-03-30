"""
CoverageAnalyzer: Analiza cobertura de xG real por liga.

Capa: Application (orquesta queries a DB, genera reporte).
Usa DataQualityConfig para determinar ligas activas/inactivas.
"""

from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy import text

from src.database_manager import DatabaseManager
from src.domain.models.data_quality_config import DataQualityConfig
from src.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class LeagueCoverage:
    """Cobertura de xG para una liga."""

    league_name: str
    league_external_id: int
    total_ft_matches: int
    matches_with_xg: int
    coverage_pct: float  # 0.0 - 100.0
    is_active: bool
    reason: Optional[str] = None  # Razón si inactiva


class CoverageAnalyzer:
    """Analiza cobertura de xG real por liga."""

    def __init__(
        self,
        db: DatabaseManager,
        config: Optional[DataQualityConfig] = None,
    ):
        self.db = db
        self.config = config or DataQualityConfig()

    async def analyze_coverage(self, season: int) -> List[LeagueCoverage]:
        """
        Calcula cobertura de xG por liga para una temporada.

        Query: partidos FT agrupados por liga, contando los que tienen
        home_xg AND away_xg no nulos.

        Returns:
            Lista de LeagueCoverage ordenada por coverage_pct descendente.
        """
        async with self.db._get_session() as session:
            rows = await session.execute(
                text("""
                    SELECT
                        l.name AS league_name,
                        l.external_id AS league_external_id,
                        COUNT(*) FILTER (WHERE m.status = 'FT') AS total_ft,
                        COUNT(*) FILTER (
                            WHERE m.status = 'FT'
                            AND m.home_xg IS NOT NULL
                            AND m.away_xg IS NOT NULL
                        ) AS with_xg
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE l.season = :season
                    GROUP BY l.name, l.external_id
                    ORDER BY l.name
                """),
                {"season": season},
            )
            results = rows.fetchall()

        coverages: List[LeagueCoverage] = []
        for row in results:
            total_ft = row.total_ft or 0
            with_xg = row.with_xg or 0
            pct = round(100.0 * with_xg / total_ft, 1) if total_ft > 0 else 0.0

            ext_id = row.league_external_id
            is_active = self.config.is_league_active(ext_id, pct)

            reason = None
            if not is_active:
                if ext_id in self.config.excluded_leagues:
                    reason = "excluida manualmente"
                elif pct < self.config.min_xg_coverage_pct:
                    reason = (
                        f"cobertura {pct:.1f}% < "
                        f"mínimo {self.config.min_xg_coverage_pct:.1f}%"
                    )

            coverages.append(
                LeagueCoverage(
                    league_name=row.league_name,
                    league_external_id=ext_id,
                    total_ft_matches=total_ft,
                    matches_with_xg=with_xg,
                    coverage_pct=pct,
                    is_active=is_active,
                    reason=reason,
                )
            )

        # Ordenar por cobertura descendente
        coverages.sort(key=lambda c: c.coverage_pct, reverse=True)
        return coverages

    async def get_active_leagues(self, season: int) -> List[LeagueCoverage]:
        """Retorna solo ligas activas según DataQualityConfig."""
        all_coverages = await self.analyze_coverage(season)
        return [c for c in all_coverages if c.is_active]

    async def generate_report(self, season: int) -> str:
        """
        Genera reporte de cobertura formateado.

        Incluye:
        - Tabla con todas las ligas
        - Lista de ligas activas / inactivas con razón
        - Recomendación go/no-go para Sprint 2
        """
        coverages = await self.analyze_coverage(season)

        if not coverages:
            return (
                f"=== Reporte de Cobertura xG — Temporada {season} ===\n\n"
                "No se encontraron ligas con partidos FT.\n\n"
                "Recomendación: NO PROCEDER a Sprint 2"
            )

        lines: List[str] = []
        lines.append(f"=== Reporte de Cobertura xG — Temporada {season} ===")
        lines.append("")

        # Tabla
        header = (
            f"{'Liga':<35} {'FT':>5} {'xG':>5} "
            f"{'%':>7} {'Estado':<12} {'Razón'}"
        )
        lines.append(header)
        lines.append("-" * len(header))

        for c in coverages:
            estado = "ACTIVA" if c.is_active else "INACTIVA"
            razon = c.reason or ""
            lines.append(
                f"{c.league_name:<35} {c.total_ft_matches:>5} "
                f"{c.matches_with_xg:>5} {c.coverage_pct:>6.1f}% "
                f"{estado:<12} {razon}"
            )

        lines.append("")

        activas = [c for c in coverages if c.is_active]
        inactivas = [c for c in coverages if not c.is_active]

        lines.append(f"Ligas activas: {len(activas)}")
        for c in activas:
            lines.append(f"  ✓ {c.league_name} ({c.coverage_pct:.1f}%)")

        if inactivas:
            lines.append(f"\nLigas inactivas: {len(inactivas)}")
            for c in inactivas:
                lines.append(f"  ✗ {c.league_name} — {c.reason}")

        lines.append("")

        # Go/no-go
        if activas:
            lines.append(
                f"Recomendación: PROCEDER a Sprint 2 "
                f"({len(activas)} liga(s) con cobertura suficiente)"
            )
        else:
            lines.append(
                "Recomendación: NO PROCEDER a Sprint 2 "
                "(ninguna liga con cobertura suficiente)"
            )

        return "\n".join(lines)
