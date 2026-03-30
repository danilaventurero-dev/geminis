"""Debug: por qué Como vs Pisa y Bologna vs Lazio no tienen odds."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1, max_pool_size=3,
    ))
    await db.initialize()

    api = APIClient(APIConfig(
        api_key=os.getenv("API_KEY", ""),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))

    # 1. Buscar los partidos en DB
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.external_id, m.fecha,
                   mem.external_id as api_football_id
            FROM matches m
            LEFT JOIN match_external_mappings mem 
                ON m.id = mem.internal_match_id AND mem.source = 'api_football'
            WHERE (m.home_team ILIKE '%como%' AND m.away_team ILIKE '%pisa%')
               OR (m.home_team ILIKE '%bologna%' AND m.away_team ILIKE '%lazio%')
            ORDER BY m.fecha DESC
            LIMIT 5
        """))
        matches = r.fetchall()

    print(f"Partidos encontrados en DB: {len(matches)}\n")
    for m in matches:
        print(f"  {m[1]} vs {m[2]}")
        print(f"    match_id: {m[0]}")
        print(f"    external_id (fixture): {m[3]}")
        print(f"    api_football_id (mapping): {m[5]}")
        print(f"    fecha: {m[4]}")

        fixture_id = m[5] or m[3]
        if not fixture_id:
            print("    NO TIENE FIXTURE ID - no se puede consultar odds")
            continue

        # 2. Consultar odds en API-Football
        print(f"\n    Consultando /odds?fixture={fixture_id}...")
        resp = await api._make_request("GET", "/odds", params={"fixture": str(fixture_id)})
        if not resp.success:
            print(f"    ERROR: {resp.error}")
            continue

        response_list = resp.data.get("response", [])
        if not response_list:
            print("    API devuelve response=[] (sin odds)")

            # 3. Verificar que el fixture existe en /fixtures
            print(f"\n    Consultando /fixtures?id={fixture_id}...")
            fix_resp = await api._make_request("GET", "/fixtures", params={"id": str(fixture_id)})
            if fix_resp.success and fix_resp.data.get("response"):
                fix = fix_resp.data["response"][0]
                print(f"    Fixture existe: {fix['teams']['home']['name']} vs {fix['teams']['away']['name']}")
                print(f"    Status: {fix['fixture']['status']['short']}")
                print(f"    Date: {fix['fixture']['date']}")
                print(f"    League: {fix['league']['name']} (id={fix['league']['id']}, season={fix['league']['season']})")
            else:
                print("    FIXTURE NO EXISTE en API-Football")
        else:
            bookmakers = response_list[0].get("bookmakers", [])
            print(f"    Odds encontradas: {len(bookmakers)} bookmakers")
            for bm in bookmakers[:2]:
                print(f"      {bm['name']}: {len(bm.get('bets', []))} mercados")
        print()

    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
