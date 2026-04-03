"""
Comando CLI para ver métricas de performance.
"""

import asyncio
import os
from typing import List

from src.domain.models.sandbox_models import ScorecardMetrics


class PerformanceCommand:
    """Comando para visualizar performance del sistema."""

    def run(self, args):
        """
        Ejecutar comando de performance.

        Args:
            args: Argumentos del CLI

        Returns:
            Exit code (0 = success, 1 = error)
        """
        try:
            if getattr(args, 'sandbox_scorecard', False):
                league_id = getattr(args, 'league_id', None)
                if league_id is not None:
                    print(f"\n📊 SCORECARD SANDBOX — Liga {league_id}\n")
                else:
                    print("\n📊 SCORECARD SANDBOX — Todas las ligas\n")
                asyncio.run(self._sandbox_scorecard(league_id))
            else:
                print("\n📊 MÉTRICAS DE PERFORMANCE\n")
                from view_performance import view_performance
                asyncio.run(view_performance())

            return 0

        except Exception as e:
            print(f"\n❌ Error mostrando performance: {e}\n")
            return 1

    async def _create_scorecard_use_case(self):
        """Crear SandboxScorecardUseCase con dependencias inicializadas."""
        from src.config_models import DatabaseConfig
        from src.database_manager import DatabaseManager
        from src.infrastructure.database.sandbox_repository import SandboxRepository
        from src.application.performance.sandbox_scorecard_use_case import SandboxScorecardUseCase

        db = DatabaseManager(DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=5,
        ))
        await db.initialize()

        sandbox_repo = SandboxRepository(db)
        use_case = SandboxScorecardUseCase(sandbox_repo)

        return use_case, db

    async def _sandbox_scorecard(self, league_id=None):
        """Generar y mostrar scorecard(s) sandbox."""
        use_case, db = await self._create_scorecard_use_case()
        try:
            result = await use_case.get_scorecard(league_id)

            if isinstance(result, list):
                self._format_all_scorecards(result)
            else:
                self._format_single_scorecard(result)
        finally:
            await db.close()

    @staticmethod
    def _format_single_scorecard(sc: ScorecardMetrics):
        """Formatear scorecard detallado de una liga."""
        print(f"  Liga: {sc.league_name} (ID {sc.league_external_id})")
        print(f"  Pipeline: {sc.pipeline_version}")
        print(f"  Generado: {sc.generated_at:%Y-%m-%d %H:%M}")
        print()
        print(f"  Picks totales:   {sc.total_picks}")
        print(f"  Picks resueltos: {sc.resolved_picks}")
        print(f"  Ganados:         {sc.won}")
        print(f"  Perdidos:        {sc.lost}")
        print(f"  Hit Rate:        {sc.hit_rate:.1%}" if sc.hit_rate is not None else "  Hit Rate:        N/A")
        print(f"  ROI:             {sc.roi:+.2%}" if sc.roi is not None else "  ROI:             N/A")
        print(f"  Brier Score:     {sc.brier_score:.4f}" if sc.brier_score is not None else "  Brier Score:     N/A")
        print(f"  Odds Coverage:   {sc.odds_coverage:.1%}" if sc.odds_coverage is not None else "  Odds Coverage:   N/A")
        print(f"  Días inactivo:   {sc.days_inactive}")
        print()

        if sc.sample_warning:
            print("  ⚠️  Muestra insuficiente (<15 picks resueltos) — métricas no concluyentes")
        if sc.days_inactive >= 30:
            print(f"  ⚠️  Liga inactiva ({sc.days_inactive} días sin picks)")
        print()

    @staticmethod
    def _format_all_scorecards(scorecards: List[ScorecardMetrics]):
        """Formatear resumen de todas las ligas sandbox."""
        if not scorecards:
            print("  No hay ligas sandbox activas.\n")
            return

        print(f"  {len(scorecards)} ligas sandbox (ordenadas por picks desc):\n")

        for sc in scorecards:
            hr = f"{sc.hit_rate:.0%}" if sc.hit_rate is not None else "N/A"
            roi = f"{sc.roi:+.1%}" if sc.roi is not None else "N/A"
            warnings = []
            if sc.sample_warning:
                warnings.append("⚠️ muestra")
            if sc.days_inactive >= 30:
                warnings.append("⚠️ inactiva")
            warn_str = f"  {'  '.join(warnings)}" if warnings else ""

            print(f"  [{sc.league_external_id}] {sc.league_name}")
            print(f"     Picks: {sc.total_picks} ({sc.resolved_picks} resueltos) | "
                  f"HR: {hr} | ROI: {roi}{warn_str}")

        print()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--last-30-days', action='store_true')
    parser.add_argument('--by-league', action='store_true')
    parser.add_argument('--by-edge', action='store_true')
    parser.add_argument('--sandbox-scorecard', action='store_true')
    parser.add_argument('--league-id', type=int, metavar='LEAGUE_ID')
    args = parser.parse_args()

    cmd = PerformanceCommand()
    exit(cmd.run(args))
