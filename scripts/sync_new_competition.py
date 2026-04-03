"""
Sincronizar una nueva competicion end-to-end.

Dado un league_id y season de API-Football, este script:
1. Consulta la API para obtener info de la liga (nombre, tipo, pais)
2. Crea la liga en DB con contexto competitivo clasificado automaticamente
3. Importa TODOS los fixtures historicos (FT) con team_ids y mappings
4. Importa fixtures futuros (NS) con team_ids
5. Muestra resumen de lo importado

Uso:
    py scripts/sync_new_competition.py --league-id 10 --season 2026
    py scripts/sync_new_competition.py --league-id 10 --season 2026 --dry-run
    
    # Descubrir competiciones de manana que no tenemos:
    py scripts/sync_new_competition.py --discover-tomorrow
"""
import asyncio
import argparse
import os
import sys
from datetime import date, datetime, timedelta
from uuid import uuid4

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

import structlog
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.name_normalizer import normalize_name
from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
from sqlalchemy import text

logger = structlog.get_logger()


def _get_team_resolution_service(db):
    """Create TeamResolutionService if canonical team tables are available.

    Returns None if the tables don't exist yet (pre-migration).
    """
    try:
        from src.infrastructure.database.canonical_team_repository import (
            CanonicalTeamRepositoryImpl,
        )
        from src.domain.services.team_resolution_service import (
            TeamResolutionService,
        )
        repo = CanonicalTeamRepositoryImpl(db)
        return TeamResolutionService(repo)
    except Exception:
        return None


async def _resolve_team_canonical(team_svc, source, api_team_id, team_name, season, country):
    """Resolve a team via TeamResolutionService, returning canonical_team.id.

    Returns None if team_svc is None or resolution fails.
    """
    if team_svc is None:
        return None
    try:
        canonical_team = await team_svc.resolve(
            source=source,
            external_id=str(api_team_id),
            season=season,
            provider_name=team_name,
            country=country,
        )
        return canonical_team.id
    except Exception as exc:
        logger.warning(
            "team_canonical_resolution_failed",
            team_name=team_name,
            external_id=str(api_team_id),
            error=str(exc),
        )
        return None


async def discover_tomorrow(api, db):
    """Descubrir competiciones de manana que no tenemos en DB."""
    tomorrow = date.today() + timedelta(days=1)
    print(f"\n{'='*60}")
    print(f"DESCUBRIENDO COMPETICIONES PARA {tomorrow}")
    print(f"{'='*60}\n")

    # Get all fixtures for tomorrow from API-Football
    resp = await api._make_request("GET", "/fixtures", params={
        "date": str(tomorrow),
    })
    if not resp.success or not resp.data:
        print(f"Error consultando fixtures: {resp.error}")
        return

    fixtures = resp.data.get("response", [])
    print(f"Total fixtures manana en API-Football: {len(fixtures)}\n")

    # Group by league
    leagues = {}
    for f in fixtures:
        lid = f["league"]["id"]
        if lid not in leagues:
            leagues[lid] = {
                "name": f["league"]["name"],
                "country": f["league"]["country"],
                "season": f["league"]["season"],
                "type": f["league"].get("type", "?"),
                "fixtures": [],
            }
        leagues[lid]["fixtures"].append(f)

    # Check which ones we have in DB
    async with db._get_session() as session:
        r = await session.execute(text("SELECT external_id FROM leagues"))
        known_ext_ids = {row[0] for row in r.fetchall()}

    new_leagues = []
    known_leagues = []
    for lid, info in sorted(leagues.items(), key=lambda x: -len(x[1]["fixtures"])):
        if lid in known_ext_ids:
            known_leagues.append((lid, info))
        else:
            new_leagues.append((lid, info))

    if new_leagues:
        print(f"COMPETICIONES NUEVAS (no en DB) - {len(new_leagues)}:\n")
        for lid, info in new_leagues:
            ctx = CompetitiveContextClassifier.classify(lid, info.get("type", "Cup"), info["country"])
            print(f"  [{lid}] {info['name']} ({info['country']}, season={info['season']})")
            print(f"       {len(info['fixtures'])} fixtures | Contexto: {ctx.competition_type}/{ctx.team_type}/{ctx.importance}")
            print(f"       -> py scripts/sync_new_competition.py --league-id {lid} --season {info['season']}")
            print()
    else:
        print("Todas las competiciones de manana ya estan en DB\n")

    if known_leagues:
        print(f"COMPETICIONES YA EN DB - {len(known_leagues)}:\n")
        for lid, info in known_leagues[:10]:
            print(f"  [{lid}] {info['name']}: {len(info['fixtures'])} fixtures")
        if len(known_leagues) > 10:
            print(f"  ... y {len(known_leagues) - 10} mas")
    print()


async def sync_competition(api, db, league_id, season, dry_run=False):
    """Sincronizar una competicion completa."""
    print(f"\n{'='*60}")
    print(f"SINCRONIZANDO COMPETICION: league_id={league_id}, season={season}")
    print(f"{'='*60}\n")

    # PASO 1: Obtener info de la liga
    print("PASO 1: Obteniendo info de la liga...")
    resp = await api._make_request("GET", "/leagues", params={"id": str(league_id)})
    if not resp.success or not resp.data or not resp.data.get("response"):
        print(f"  Error: liga {league_id} no encontrada en API-Football")
        return
    
    api_league = resp.data["response"][0]["league"]
    api_country = resp.data["response"][0]["country"]
    league_name = api_league["name"]
    league_type = api_league.get("type", "Cup")
    country = api_country.get("name", "World")

    ctx = CompetitiveContextClassifier.classify(league_id, league_type, country)
    print(f"  {league_name} ({country})")
    print(f"  Tipo: {league_type} | Contexto: {ctx.competition_type}/{ctx.team_type}/{ctx.importance}")

    # PASO 2: Crear/verificar liga en DB
    print("\nPASO 2: Verificando liga en DB...")
    async with db._get_session() as session:
        r = await session.execute(text(
            "SELECT id, name FROM leagues WHERE external_id = :eid AND season = :season"
        ), {"eid": league_id, "season": season})
        existing = r.fetchone()

        if existing:
            db_league_id = existing[0]
            print(f"  Liga ya existe: {existing[1]} (id={db_league_id})")
            # Update context if missing
            await session.execute(text("""
                UPDATE leagues SET league_type = :lt, team_type = :tt,
                    competition_type = :ct, importance = :imp
                WHERE id = :lid AND competition_type IS NULL
            """), {"lt": league_type, "tt": ctx.team_type,
                   "ct": ctx.competition_type, "imp": ctx.importance, "lid": db_league_id})
            await session.commit()
        else:
            if dry_run:
                print(f"  [DRY RUN] Crearia liga: {league_name}")
                db_league_id = None
            else:
                r2 = await session.execute(text("""
                    INSERT INTO leagues (id, external_id, name, country, season,
                        league_type, team_type, competition_type, importance)
                    VALUES (gen_random_uuid(), :eid, :name, :country, :season,
                        :lt, :tt, :ct, :imp)
                    RETURNING id
                """), {"eid": league_id, "name": league_name, "country": country,
                       "season": season, "lt": league_type, "tt": ctx.team_type,
                       "ct": ctx.competition_type, "imp": ctx.importance})
                db_league_id = r2.scalar()
                await session.commit()
                print(f"  Liga creada: {league_name}")
                # Create league external mapping
                await session.execute(text("""
                    INSERT INTO league_external_mappings (internal_league_id, source, external_id)
                    VALUES (:lid, 'api_football', :eid)
                    ON CONFLICT DO NOTHING
                """), {"lid": db_league_id, "eid": league_id})
                await session.commit()

    # PASO 3: Obtener todos los fixtures
    print("\nPASO 3: Obteniendo fixtures de API-Football...")
    resp = await api.get_fixtures(league_id=league_id, season=season)
    if not resp.success or not resp.data:
        print(f"  Error obteniendo fixtures: {resp.error}")
        return

    fixtures = resp.data.get("response", [])
    ft_count = sum(1 for f in fixtures if f["fixture"]["status"]["short"] == "FT")
    ns_count = sum(1 for f in fixtures if f["fixture"]["status"]["short"] == "NS")
    print(f"  Total: {len(fixtures)} | FT: {ft_count} | NS: {ns_count}")

    if dry_run:
        print(f"\n  [DRY RUN] Importaria {len(fixtures)} fixtures")
        # Show sample
        for f in fixtures[:5]:
            h = f["teams"]["home"]["name"]
            a = f["teams"]["away"]["name"]
            s = f["fixture"]["status"]["short"]
            print(f"    {h} vs {a} ({s})")
        if len(fixtures) > 5:
            print(f"    ... y {len(fixtures) - 5} mas")
        return

    if not db_league_id:
        return

    # PASO 4: Importar fixtures con team_ids y mappings
    print("\nPASO 4: Importando fixtures...")
    new_count = 0
    updated_count = 0
    skipped_count = 0

    # Try to use TeamResolutionService for canonical team resolution
    team_svc = _get_team_resolution_service(db)
    if team_svc:
        print("  📋 Usando TeamResolutionService para resolución canónica de equipos")
    else:
        print("  ⚠️  TeamResolutionService no disponible, usando team_external_mappings")

    async with db._get_session() as session:
        for fixture in fixtures:
            fid = fixture["fixture"]["id"]
            home_name = fixture["teams"]["home"]["name"]
            away_name = fixture["teams"]["away"]["name"]
            home_api_id = fixture["teams"]["home"]["id"]
            away_api_id = fixture["teams"]["away"]["id"]
            status = fixture["fixture"]["status"]["short"]
            home_goals = fixture["goals"]["home"]
            away_goals = fixture["goals"]["away"]
            fecha_str = fixture["fixture"]["date"]
            fecha_utc = datetime.fromisoformat(
                fecha_str.replace("Z", "+00:00")).replace(tzinfo=None)

            # Check if exists
            r = await session.execute(text("""
                SELECT m.id FROM match_external_mappings mem
                JOIN matches m ON m.id = mem.internal_match_id
                WHERE mem.source = 'api_football' AND mem.external_id = :fid
            """), {"fid": fid})
            existing = r.fetchone()

            if existing:
                if status == "FT" and home_goals is not None:
                    await session.execute(text("""
                        UPDATE matches SET status = :s, home_goals = :hg, away_goals = :ag
                        WHERE id = :mid AND (status != 'FT' OR home_goals IS NULL)
                    """), {"s": status, "hg": home_goals, "ag": away_goals, "mid": existing[0]})
                    updated_count += 1
                else:
                    skipped_count += 1
                continue

            # Resolve team UUIDs via canonical model (preferred) or legacy fallback
            home_uuid = None
            away_uuid = None

            if team_svc:
                # Canonical path: resolve via TeamResolutionService
                home_uuid = await _resolve_team_canonical(
                    team_svc, "api_football", home_api_id, home_name, season, country
                )
                away_uuid = await _resolve_team_canonical(
                    team_svc, "api_football", away_api_id, away_name, season, country
                )

            # Legacy fallback: use team_external_mappings directly
            if home_uuid is None or away_uuid is None:
                for role, api_tid, tname in [("home", home_api_id, home_name),
                                              ("away", away_api_id, away_name)]:
                    r_tm = await session.execute(text(
                        "SELECT internal_team_id FROM team_external_mappings "
                        "WHERE source = 'api_football' AND external_id = :eid LIMIT 1"
                    ), {"eid": str(api_tid)})
                    tm_row = r_tm.fetchone()
                    if tm_row:
                        tid = tm_row[0]
                    else:
                        tid = uuid4()
                        tnorm = normalize_name(tname)
                        await session.execute(text("""
                            INSERT INTO team_external_mappings
                                (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                            VALUES (:tid, 'api_football', :eid, :tname, :tnorm, :season)
                            ON CONFLICT DO NOTHING
                        """), {"tid": tid, "eid": str(api_tid), "tname": tname, "tnorm": tnorm, "season": season})
                    if role == "home" and home_uuid is None:
                        home_uuid = tid
                    elif role == "away" and away_uuid is None:
                        away_uuid = tid

            # PRE-PERSIST VALIDATION (R13.2, R13.3):
            # After migration completes and canonical_league_id becomes NOT NULL,
            # reject fixtures that cannot resolve to a canonical league + two canonical teams.

            # Insert match
            home_norm = normalize_name(home_name)
            away_norm = normalize_name(away_name)
            r = await session.execute(text("""
                INSERT INTO matches (
                    id, external_id, league_id, league_name,
                    home_team, away_team, home_team_normalized, away_team_normalized,
                    home_team_id, away_team_id,
                    fecha, status, home_goals, away_goals
                ) VALUES (
                    gen_random_uuid(), :ext_id, :league_id, :league_name,
                    :home, :away, :home_norm, :away_norm,
                    :htid, :atid,
                    :fecha, :status, :hg, :ag
                ) RETURNING id
            """), {
                "ext_id": fid, "league_id": db_league_id, "league_name": league_name,
                "home": home_name, "away": away_name,
                "home_norm": home_norm, "away_norm": away_norm,
                "htid": home_uuid, "atid": away_uuid,
                "fecha": fecha_utc, "status": status,
                "hg": home_goals, "ag": away_goals,
            })
            new_match_id = r.scalar()

            # Create mapping
            await session.execute(text("""
                INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                VALUES (:mid, 'api_football', :fid)
                ON CONFLICT (source, external_id) DO NOTHING
            """), {"mid": new_match_id, "fid": fid})
            new_count += 1

        await session.commit()

    print(f"  Nuevos: {new_count} | Actualizados: {updated_count} | Skipped: {skipped_count}")

    # PASO 5: Resumen
    print(f"\n{'='*60}")
    print("RESUMEN")
    print(f"{'='*60}")
    print(f"  Liga: {league_name} ({country})")
    print(f"  Contexto: {ctx.competition_type}/{ctx.team_type}/{ctx.importance}")
    print(f"  Fixtures importados: {new_count} nuevos, {updated_count} actualizados")
    print(f"  Historicos FT: {ft_count} | Futuros NS: {ns_count}")
    print(f"  Team mappings creados automaticamente")
    print(f"  Listo para generar picks\n")


async def main():
    parser = argparse.ArgumentParser(description="Sync a new competition end-to-end")
    parser.add_argument("--league-id", type=int, help="API-Football league ID")
    parser.add_argument("--season", type=int, help="Season year")
    parser.add_argument("--dry-run", action="store_true", help="Solo mostrar, no guardar")
    parser.add_argument("--discover-tomorrow", action="store_true",
                        help="Descubrir competiciones de manana no sincronizadas")
    args = parser.parse_args()

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1, max_pool_size=5,
    ))
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0,
    ))
    await db.initialize()

    if args.discover_tomorrow:
        await discover_tomorrow(api, db)
    elif args.league_id and args.season:
        await sync_competition(api, db, args.league_id, args.season, args.dry_run)
    else:
        parser.print_help()

    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
