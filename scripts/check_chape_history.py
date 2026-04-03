"""Check Chapecoense's full history in API vs what we have in DB."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.api_client import APIClient; from src.config_models import APIConfig
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig
from sqlalchemy import text

async def main():
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0))
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()

    # Chapecoense api_id = 132
    team_id = 132

    print(f"Chapecoense (api_id={team_id})\n")

    # What we have in DB
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT COUNT(*), MIN(fecha)::date, MAX(fecha)::date FROM matches "
            "WHERE (home_team_id IN (SELECT internal_team_id FROM team_external_mappings WHERE external_id = :eid) "
            "OR away_team_id IN (SELECT internal_team_id FROM team_external_mappings WHERE external_id = :eid)) "
            "AND status = 'FT'"
        ), {"eid": str(team_id)})
        row = r.fetchone()
        print(f"DB: {row[0]} FT matches ({row[1]} to {row[2]})")

    # What API has
    for season in [2025, 2026]:
        resp = await api._make_request("GET", "/fixtures", params={
            "team": str(team_id), "season": str(season), "status": "FT"
        })
        if resp.success and resp.data:
            fixtures = resp.data.get("response", [])
            if fixtures:
                leagues = {}
                for f in fixtures:
                    lg = f["league"]["name"]
                    if lg not in leagues:
                        leagues[lg] = 0
                    leagues[lg] += 1
                print(f"\nAPI season {season}: {len(fixtures)} FT matches")
                for lg, count in sorted(leagues.items(), key=lambda x: -x[1]):
                    print(f"  {lg}: {count}")

    await api.close()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
