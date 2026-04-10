"""
League Activation CLI - Usa los use cases directamente.

NOTE: Este CLI es un helper de desarrollo. La interfaz principal
debería ser la REST API para integración con front-end.
"""

import asyncio
import os
from datetime import date, timedelta

from dotenv import load_dotenv


class LeagueCommand:
    """CLI que usa los use cases directamente."""
    
    def run(self, args):
        """Execute league command."""
        try:
            if args.league_list_available:
                asyncio.run(self._list_available())
            elif args.league_list_country:
                asyncio.run(self._list_by_country(args.league_list_country))
            elif args.league_analyze:
                asyncio.run(self._analyze(args.league_analyze, args.season))
            elif args.league_add:
                asyncio.run(self._add(args.league_add, args.season))
            elif args.league_status:
                asyncio.run(self._status(args.league_status))
            else:
                print("❌ Usa: --list-available, --list-country, --analyze, --add, --status")
                return 1
            return 0
        except Exception as e:
            print(f"\n❌ Error: {e}\n")
            import traceback
            traceback.print_exc()
            return 1

    async def _get_deps(self):
        """Create dependencies."""
        load_dotenv()
        from src.config_models import DatabaseConfig, APIConfig
        from src.database_manager import DatabaseManager
        from src.api_client import APIClient
        from src.presentation.api.league_api import DatabaseLeagueRepository, APIFootballLeaguePort
        from src.application.league_activation.use_cases import (
            ListAvailableLeaguesUseCase,
            AnalyzeLeagueUseCase,
            ActivateLeagueUseCase,
        )
        
        db = DatabaseManager(DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=3,
        ))
        await db.initialize()
        
        api = APIClient(APIConfig(
            api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
            api_url="https://v3.football.api-sports.io",
            rate_limit_per_minute=30,
            timeout=30.0,
        ))
        
        league_port = APIFootballLeaguePort(api)
        league_repo = DatabaseLeagueRepository(db)
        
        list_use_case = ListAvailableLeaguesUseCase(league_port, league_repo)
        analyze_use_case = AnalyzeLeagueUseCase(league_port, league_repo)
        activate_use_case = ActivateLeagueUseCase(league_port, league_repo)
        
        return db, api, list_use_case, analyze_use_case, activate_use_case

    async def _list_available(self):
        """List available leagues for tomorrow."""
        db, api, list_use_case, _, _ = await self._get_deps()
        
        try:
            tomorrow = date.today() + timedelta(days=1)
            leagues = await list_use_case.execute(str(tomorrow))
            
            print(f"\n{'='*70}")
            print(f"LIGAS DISPONIBLES PARA {tomorrow}")
            print(f"{'='*70}\n")
            print(f"{'ID':<6} {'Nombre':<35} {'País':<15} {'Partidos':<10} {'Estado'}")
            print("-" * 70)
            
            for league in leagues:
                status = "✅ EN DB" if league.exists_in_db else "🆕 NUEVA"
                print(f"{league.external_id:<6} {league.name[:33]:<35} {league.country[:13]:<15} {league.match_count:<10} {status}")
            
            print(f"\nTotal: {len(leagues)} ligas")
            
        finally:
            await api.close()
            await db.close()

    async def _list_by_country(self, country: str):
        """List leagues by country."""
        db, api, _, _, _ = await self._get_deps()
        
        try:
            resp = await api.get_leagues(country=country)
            
            if not resp.success or not resp.data:
                print(f"❌ Error fetching leagues: {resp.error}")
                return
            
            api_leagues = resp.data.get("response", [])
            
            print(f"\n{'='*70}")
            print(f"LIGAS EN {country.upper()}")
            print(f"{'='*70}\n")
            print(f"{'ID':<6} {'Nombre':<35} {'Temporadas'}")
            print("-" * 70)
            
            for league in api_leagues[:30]:
                lid = league["league"]["id"]
                name = league["league"]["name"]
                seasons = league["league"].get("seasons", [])
                season_str = ", ".join([str(s["year"]) for s in seasons[:3]])
                if len(seasons) > 3:
                    season_str += "..."
                print(f"{lid:<6} {name[:33]:<35} {season_str}")
            
            print(f"\nTotal: {len(api_leagues)} ligas en la API")
            
        finally:
            await api.close()
            await db.close()

    async def _analyze(self, league_id: int, season: int):
        """Analyze league pipeline readiness."""
        db, api, _, analyze_use_case, _ = await self._get_deps()
        
        try:
            print(f"\n{'='*70}")
            print(f"ANÁLISIS DE LIGA {league_id} - TEMPORADA {season}")
            print(f"{'='*70}\n")
            
            result = await analyze_use_case.execute(league_id, season)
            
            print(f"[LEAGUE]")
            print(f"  Nombre: {result.name}")
            print(f"  País: {result.country}")
            print(f"  Estado: {result.readiness_level}")
            
            print(f"\n[TEAMS]")
            print(f"  Con mapping: {result.teams_with_mapping}")
            print(f"  Sin mapping: {len(result.teams_without_mapping)}")
            
            if result.teams_without_mapping:
                print(f"\n  ⚠️ Equipos sin mapping:")
                for tm in result.teams_without_mapping[:10]:
                    print(f"    - {tm.provider_name} (ext_id: {tm.external_id})")
            
            print(f"\n[MATCHES]")
            print(f"  Total: {result.total_matches}")
            print(f"  Finalizados: {result.finished_matches}")
            print(f"  Sin iniciar: {result.not_started_matches}")
            
            print(f"\n[PIPELINE]")
            if result.is_ready_for_picks:
                print(f"  ✅ LISTA para generar picks")
            else:
                print(f"  ❌ NO LISTA")
                for missing in result.missing_data:
                    print(f"    - {missing}")
            
            print(f"\n[RECOMMENDATIONS]")
            for rec in result.recommendations:
                print(f"  → {rec}")
            
        finally:
            await api.close()
            await db.close()

    async def _add(self, league_id: int, season: int):
        """Activate a new league."""
        db, api, _, _, activate_use_case = await self._get_deps()
        
        try:
            print(f"\n{'='*70}")
            print(f"ACTIVANDO LIGA {league_id} - TEMPORADA {season}")
            print(f"{'='*70}\n")
            
            result = await activate_use_case.execute(league_id, season)
            
            if result.success:
                print(f"  ✅ Liga activada: {result.name}")
                print(f"  Partidos importados: {result.matches_imported}")
                print(f"  Partidos actualizados: {result.matches_updated}")
                print(f"  Equipos creados: {result.teams_created}")
                print(f"  Equipos mapeados: {result.teams_mapped}")
            else:
                print(f"  ❌ Error:")
                for err in result.errors:
                    print(f"    - {err}")
            
        finally:
            await api.close()
            await db.close()

    async def _status(self, league_id: int):
        """Show league status in DB."""
        from sqlalchemy import text
        
        db, _, _, _, _ = await self._get_deps()
        
        try:
            async with db._get_session() as session:
                result = await session.execute(text("""
                    SELECT 
                        l.id, l.name, l.country, l.season, l.league_type,
                        l.competition_type, l.team_type, l.importance,
                        (SELECT COUNT(*) FROM matches WHERE league_id = l.id) as total,
                        (SELECT COUNT(*) FROM matches WHERE league_id = l.id AND status = 'FT') as finished
                    FROM leagues l
                    WHERE l.external_id = :eid
                    ORDER BY l.season DESC
                """), {"eid": league_id})
                rows = result.fetchall()
            
            if not rows:
                print(f"❌ No hay ligas con ID {league_id} en DB")
                return
            
            print(f"\n{'='*70}")
            print(f"LIGAS EN DB CON ID {league_id}")
            print(f"{'='*70}\n")
            
            for row in rows:
                lid, name, country, season, league_type, comp_type, team_type, importance, total, finished = row
                print(f"Temporada {season}:")
                print(f"  Nombre: {name}")
                print(f"  País: {country}")
                print(f"  Tipo: {league_type}")
                print(f"  Contexto: {comp_type}/{team_type}/{importance}")
                print(f"  Partidos: {total} total, {finished} finalizados")
                print()
            
        finally:
            await db.close()


def add_subparser(subparsers):
    """Add league subcommand to CLI."""
    parser = subparsers.add_parser("league", help="League activation and management")
    
    parser.add_argument("--list-available", action="store_true",
                        help="List available leagues from API-Football for tomorrow")
    parser.add_argument("--list-country", dest="league_list_country",
                        help="Filter leagues by country")
    parser.add_argument("--analyze", dest="league_analyze", type=int,
                        help="Analyze league pipeline readiness (league_id)")
    parser.add_argument("--add", dest="league_add", type=int,
                        help="Add/activate a new league (league_id)")
    parser.add_argument("--status", dest="league_status", type=int,
                        help="Show league status in DB (league_id)")
    parser.add_argument("--season", type=int, default=2026,
                        help="Season year (default: 2026)")
    
    return parser