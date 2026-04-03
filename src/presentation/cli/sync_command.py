"""
Comando CLI para sincronización de datos.
"""

import asyncio
import os
from collections import defaultdict
from typing import List

from dotenv import load_dotenv

from src.domain.models.sandbox_models import LeagueCandidate


class SyncCommand:
    """Comando para sincronizar datos desde APIs."""

    def run(self, args):
        """
        Ejecutar comando de sincronización.

        Args:
            args: Argumentos del CLI

        Returns:
            Exit code (0 = success, 1 = error)
        """
        print("\n🔄 SINCRONIZANDO DATOS\n")

        try:
            if args.update_results:
                print("📊 Actualizando resultados...\n")
                from auto_update_system import sync_and_update
                asyncio.run(sync_and_update())

            elif args.calendars:
                print("📅 Sincronizando calendarios...\n")
                from sync_calendars import sync_calendars
                asyncio.run(sync_calendars())

            elif args.leagues:
                print(f"⚽ Sincronizando ligas: {', '.join(args.leagues)}\n")
                # TODO: Implementar sincronización por liga
                print("⚠️  Funcionalidad en desarrollo")

            elif args.discover_leagues:
                print("🔍 Descubriendo ligas candidatas...\n")
                asyncio.run(self._discover_leagues())

            elif args.activate_sandbox is not None:
                if args.season is None:
                    print("❌ --activate-sandbox requiere --season <int>")
                    return 1
                league_id = args.activate_sandbox
                season = args.season
                print(f"🚀 Activando liga {league_id} en sandbox (temporada {season})...\n")
                asyncio.run(self._activate_sandbox(league_id, season))

            elif args.deactivate_sandbox is not None:
                league_id = args.deactivate_sandbox
                print(f"🛑 Desactivando liga {league_id} del sandbox...\n")
                asyncio.run(self._deactivate_sandbox(league_id))

            elif args.check_seasons:
                print("🔍 Verificando temporadas contra el proveedor...\n")
                asyncio.run(self._check_seasons())

            elif args.update_season is not None:
                league_slug = args.update_season[0]
                season = int(args.update_season[1])
                print(f"📅 Actualizando temporada de '{league_slug}' a {season}...\n")
                asyncio.run(self._update_season(league_slug, season))

            else:
                print("❌ Debes especificar --update-results, --calendars, --leagues, "
                      "--discover-leagues, --activate-sandbox, --deactivate-sandbox, "
                      "--check-seasons o --update-season")
                return 1

            print("\n✅ Sincronización completada\n")
            return 0

        except Exception as e:
            print(f"\n❌ Error en sincronización: {e}\n")
            return 1

    async def _create_use_case(self):
        """Crear SandboxSyncUseCase con dependencias inicializadas."""
        load_dotenv()
        from src.config_models import APIConfig, DatabaseConfig
        from src.api_client import APIClient
        from src.database_manager import DatabaseManager
        from src.infrastructure.database.sandbox_repository import SandboxRepository
        from src.application.sync.sandbox_sync_use_case import SandboxSyncUseCase

        db = DatabaseManager(DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=5,
        ))
        api = APIClient(APIConfig(
            api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
            api_url="https://v3.football.api-sports.io",
            rate_limit_per_minute=30,
        ))
        await db.initialize()

        sandbox_repo = SandboxRepository(db)
        use_case = SandboxSyncUseCase(api=api, db=db, sandbox_repo=sandbox_repo)

        return use_case, api, db

    async def _discover_leagues(self):
        """Descubrir ligas candidatas y mostrar agrupadas por país."""
        use_case, api, db = await self._create_use_case()
        try:
            candidates = await use_case.discover_candidates()

            if not candidates:
                print("No se encontraron ligas candidatas nuevas.")
                return

            self._format_discover_output(candidates)
        finally:
            await api.close()
            await db.close()

    async def _activate_sandbox(self, league_id: int, season: int):
        """Activar una liga en sandbox."""
        use_case, api, db = await self._create_use_case()
        try:
            await use_case.activate_league(league_id, season)
            print(f"✅ Liga {league_id} activada en sandbox (temporada {season})")
        except ValueError as e:
            print(f"❌ Validación fallida: {e}")
            raise
        except RuntimeError as e:
            print(f"❌ Error de sincronización: {e}")
            raise
        finally:
            await api.close()
            await db.close()

    async def _deactivate_sandbox(self, league_id: int):
        """Desactivar una liga del sandbox."""
        use_case, api, db = await self._create_use_case()
        try:
            await use_case.deactivate_league(league_id)
            print(f"✅ Liga {league_id} desactivada del sandbox")
        except ValueError as e:
            print(f"❌ Validación fallida: {e}")
            raise
        finally:
            await api.close()
            await db.close()

    async def _check_seasons(self):
        """Verificar temporadas activas contra el proveedor."""
        load_dotenv()
        from src.config_models import APIConfig, DatabaseConfig
        from src.api_client import APIClient
        from src.database_manager import DatabaseManager
        from src.infrastructure.database.canonical_league_repository import (
            CanonicalLeagueRepositoryImpl,
        )
        from src.application.sync.season_check_use_case import SeasonCheckUseCase

        db = DatabaseManager(DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=5,
        ))
        api = APIClient(APIConfig(
            api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
            api_url="https://v3.football.api-sports.io",
            rate_limit_per_minute=30,
        ))
        await db.initialize()

        try:
            league_repo = CanonicalLeagueRepositoryImpl(db)
            use_case = SeasonCheckUseCase(api=api, league_repo=league_repo)
            discrepancies = await use_case.execute()

            if not discrepancies:
                print("✅ Todas las temporadas están al día.")
            else:
                print(f"⚠️  {len(discrepancies)} discrepancia(s) encontrada(s):\n")
                for d in discrepancies:
                    print(f"  {d.league_slug}: DB={d.db_season}, Proveedor={d.provider_season}")
                print(
                    "\nUsa 'py cli.py sync --update-season <slug> <season>' "
                    "para actualizar manualmente."
                )
        finally:
            await api.close()
            await db.close()

    async def _update_season(self, league_slug: str, season: int):
        """Actualizar current_season de una liga canónica por slug."""
        load_dotenv()
        from src.config_models import DatabaseConfig
        from src.database_manager import DatabaseManager
        from src.infrastructure.database.canonical_league_repository import (
            CanonicalLeagueRepositoryImpl,
        )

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

        try:
            league_repo = CanonicalLeagueRepositoryImpl(db)
            league = await league_repo.get_by_slug(league_slug)

            if league is None:
                print(f"❌ Liga canónica no encontrada: '{league_slug}'")
                return

            old_season = league.current_season
            await league_repo.update_current_season(league.id, season)
            print(
                f"✅ '{league_slug}' actualizada: "
                f"temporada {old_season} → {season}"
            )
        finally:
            await db.close()

    @staticmethod
    def _format_discover_output(candidates: List[LeagueCandidate]):
        """Formatear salida de discover agrupada por país."""
        by_country = defaultdict(list)
        for c in candidates:
            by_country[c.country].append(c)

        total = len(candidates)
        print(f"📋 {total} ligas candidatas encontradas:\n")

        for country in sorted(by_country.keys()):
            leagues = by_country[country]
            print(f"  🌍 {country} ({len(leagues)})")
            for league in sorted(leagues, key=lambda l: l.name):
                print(f"     [{league.external_id}] {league.name} "
                      f"({league.league_type}) — temporada {league.season}, "
                      f"{league.finished_fixtures} FT / {league.total_fixtures} total")
            print()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--leagues', nargs='+')
    parser.add_argument('--update-results', action='store_true')
    parser.add_argument('--calendars', action='store_true')
    parser.add_argument('--discover-leagues', action='store_true')
    parser.add_argument('--activate-sandbox', type=int, metavar='LEAGUE_ID')
    parser.add_argument('--season', type=int)
    parser.add_argument('--deactivate-sandbox', type=int, metavar='LEAGUE_ID')
    parser.add_argument('--check-seasons', action='store_true')
    parser.add_argument('--update-season', nargs=2, metavar=('LEAGUE_SLUG', 'SEASON'))
    args = parser.parse_args()

    cmd = SyncCommand()
    exit(cmd.run(args))
