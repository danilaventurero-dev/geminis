"""Check Remo's history in API-Football."""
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

    # Find Remo's team_id in DB
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT internal_team_id, external_id, team_name FROM team_external_mappings "
            "WHERE team_name ILIKE '%remo%' ORDER BY team_name"
        ))
        for row in r.fetchall():
            print(f"DB: {row[2]} | internal={row[0]} | api_id={row[1]}")

        # Count FT matches
        r2 = await s.execute(text(
            "SELECT COUNT(*) FROM matches m "
            "WHERE (m.home_team ILIKE '%remo%' OR m.away_team ILIKE '%remo%') "
            "AND m.status = 'FT'"
        ))
        print(f"\nFT matches in DB: {r2.scalar()}")

    # Check API for Remo's fixtures
    # First find team ID
    resp = await api._make_request("GET", "/teams", params={"search": "Remo"})
    if resp.success and resp.data:
        teams = resp.data.get("response", [])
        for t in teams:
            team = t["team"]
            print(f"\nAPI team: {team['name']} (id={team['id']}, country={team.get('country')})")

            # Get their recent fixtures
            resp2 = await api._make_request("GET", "/fixtures", params={
                "team": str(team["id"]), "season": "2026", "last": "5"
            })
            if resp2.success and resp2.data:
                fixtures = resp2.data.get("response", [])
                print(f"  Last 5 fixtures (season 2026): {len(fixtures)}")
                for f in fixtures:
                    h = f["teams"]["home"]["name"]
                    a = f["teams"]["away"]["name"]
                    s = f["fixture"]["status"]["short"]
                    lg = f["league"]["name"]
                    print(f"    {h} vs {a} ({s}) - {lg}")

            # Check season 2025 too
            resp3 = await api._make_request("GET", "/fixtures", params={
                "team": str(team["id"]), "season": "2025", "last": "5"
            })
            if resp3.success and resp3.data:
                fixtures = resp3.data.get("response", [])
                print(f"  Last 5 fixtures (season 2025): {len(fixtures)}")
                for f in fixtures:
                    h = f["teams"]["home"]["name"]
                    a = f["teams"]["away"]["name"]
                    s = f["fixture"]["status"]["short"]
                    lg = f["league"]["name"]
                    print(f"    {h} vs {a} ({s}) - {lg}")

    await api.close()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
