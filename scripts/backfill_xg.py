"""
Backfill expected goals (xG) from API-Football for existing matches.

Para cada match sin home_xg/away_xg que ya está terminado (FT):
1. Busca el fixture_id via match_external_mappings
2. Consulta API-Football /fixtures/statistics?fixture=XXXXX
3. Extrae expected_goals por equipo
4. Guarda en matches.home_xg / matches.away_xg
5. Si no hay xG, usa goles reales como proxy

Uso:
    py scripts/backfill_xg.py [--dry-run] [--limit N] [--league-id ID]
"""

import asyncio
import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.config_models import APIConfig
from src.api_client import APIClient
from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def get_matches_needing_xg(session, league_id=None, limit=0):
    """Get finished matches that don't have xG data yet."""
    if league_id:
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_goals, m.away_goals,
                   m.home_xg, m.away_xg, m.status,
                   mem.external_id as fixture_id
            FROM matches m
            JOIN match_external_mappings mem ON m.id = mem.internal_match_id
                AND mem.source = 'api_football'
            WHERE m.status = 'FT'
              AND (m.home_xg IS NULL OR m.away_xg IS NULL)
              AND m.league_id = :league_id
            ORDER BY m.fecha DESC
        """)
        result = await session.execute(query, {"league_id": league_id})
    else:
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_goals, m.away_goals,
                   m.home_xg, m.away_xg, m.status,
                   mem.external_id as fixture_id
            FROM matches m
            JOIN match_external_mappings mem ON m.id = mem.internal_match_id
                AND mem.source = 'api_football'
            WHERE m.status = 'FT'
              AND (m.home_xg IS NULL OR m.away_xg IS NULL)
            ORDER BY m.league_id, m.fecha DESC
        """)
        result = await session.execute(query)

    rows = result.fetchall()
    if limit > 0:
        rows = rows[:limit]
    return rows


async def fetch_xg_from_statistics(api_client, fixture_id):
    """
    Fetch xG from API-Football /fixtures/statistics.
    Returns (home_xg, away_xg) tuple.
    """
    response = await api_client.get_fixture_statistics(int(fixture_id))

    if not response.success or not response.data:
        return None, None

    response_data = response.data.get("response", [])
    if not response_data:
        return None, None

    home_xg = None
    away_xg = None

    for team_stats in response_data:
        team_id = team_stats.get("team", {}).get("id")
        xg_val = None

        for stat in team_stats.get("statistics", []):
            if stat.get("type", "").lower() == "expected_goals":
                try:
                    xg_val = float(stat.get("value") or 0)
                except (ValueError, TypeError):
                    xg_val = None
                break

        if team_id and team_stats.get("team", {}).get("id"):
            if home_xg is None:
                home_xg = xg_val
            elif away_xg is None:
                away_xg = xg_val

    return home_xg, away_xg


async def main():
    parser = argparse.ArgumentParser(description="Backfill xG from API-Football")
    parser.add_argument("--dry-run", action="store_true", help="Solo mostrar, no actualizar DB")
    parser.add_argument("--limit", type=int, default=0, help="Limitar matches a procesar")
    parser.add_argument("--league-id", type=str, default=None, help="Filtrar por league UUID")
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()

    api_config = APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY"),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    )
    api_client = APIClient(api_config)

    try:
        async with db._get_session() as session:
            matches = await get_matches_needing_xg(session, args.league_id, args.limit)
            print(f"\nMatches sin xG (FT): {len(matches)}")

            if not matches:
                print("✅ Todos los matches ya tienen xG")
                return

            print(f"Procesando {len(matches)} matches...")
            if args.dry_run:
                print("  (DRY RUN - no se guardará nada en DB)")

            updated = 0
            skipped = 0
            errors = 0
            used_fallback = 0

            for i, match in enumerate(matches):
                match_id = match[0]
                home_team = match[1]
                away_team = match[2]
                home_goals = match[3]
                away_goals = match[4]
                home_xg = match[5]
                away_xg = match[6]
                fixture_id = match[8]

                print(f"\n[{i+1}/{len(matches)}] {home_team} vs {away_team} (fixture: {fixture_id})")

                try:
                    fetched_home_xg, fetched_away_xg = await fetch_xg_from_statistics(
                        api_client, fixture_id
                    )

                    if fetched_home_xg is not None and fetched_away_xg is not None:
                        print(f"  xG API: {fetched_home_xg} - {fetched_away_xg}")
                        new_home_xg = fetched_home_xg
                        new_away_xg = fetched_away_xg
                        source = "API"
                    else:
                        print(f"  xG no disponible, usando goles como proxy: {home_goals} - {away_goals}")
                        new_home_xg = home_goals
                        new_away_xg = away_goals
                        source = "goals"
                        used_fallback += 1

                    if not args.dry_run:
                        await session.execute(text("""
                            UPDATE matches
                            SET home_xg = :home_xg,
                                away_xg = :away_xg
                            WHERE id = :match_id
                        """), {
                            "home_xg": new_home_xg,
                            "away_xg": new_away_xg,
                            "match_id": str(match_id),
                        })

                    updated += 1

                except Exception as e:
                    print(f"  ❌ Error: {e}")
                    errors += 1

            if not args.dry_run:
                await session.commit()

            print(f"\n{'='*60}")
            print(f"RESUMEN")
            print(f"{'='*60}")
            print(f"  Actualizados:    {updated}")
            print(f"  Con fallback:    {used_fallback}")
            print(f"  Errores:        {errors}")
            if args.dry_run:
                print(f"  (DRY RUN - nada guardado en DB)")

    finally:
        await api_client.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
