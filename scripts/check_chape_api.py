"""Check Chapecoense vs Atletico-MG fixture date directly from API."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.api_client import APIClient; from src.config_models import APIConfig
from sqlalchemy import text

async def main():
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0))

    # Get fixture from DB external_id
    from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT m.external_id, m.fecha FROM matches m "
            "WHERE m.home_team ILIKE '%chapecoense%' AND m.away_team ILIKE '%atletico-mg%' "
            "ORDER BY m.fecha DESC LIMIT 1"
        ))
        row = r.fetchone()
        if row:
            fid = row[0]
            db_fecha = row[1]
            print(f"DB: fixture_id={fid}, fecha_utc={db_fecha}")
        else:
            print("Not found in DB")
            await db.close(); await api.close(); return
    await db.close()

    # Query API directly
    resp = await api._make_request("GET", "/fixtures", params={"id": str(fid)})
    if resp.success and resp.data:
        fixtures = resp.data.get("response", [])
        if fixtures:
            f = fixtures[0]
            print(f"\nAPI-Football response:")
            print(f"  {f['teams']['home']['name']} vs {f['teams']['away']['name']}")
            print(f"  date: {f['fixture']['date']}")
            print(f"  timestamp: {f['fixture']['timestamp']}")
            print(f"  timezone: {f['fixture']['timezone']}")
            print(f"  status: {f['fixture']['status']['short']}")
            print(f"  venue: {f['fixture']['venue']['name']}, {f['fixture']['venue']['city']}")
            print(f"  league: {f['league']['name']} round {f['league']['round']}")

    # Also search by team name for upcoming
    resp2 = await api._make_request("GET", "/fixtures", params={
        "league": "71", "season": "2026", "team": "1062",
        "next": "3"
    })
    if resp2.success and resp2.data:
        print(f"\nProximos 3 fixtures de Chapecoense:")
        for f in resp2.data.get("response", []):
            print(f"  {f['teams']['home']['name']} vs {f['teams']['away']['name']}")
            print(f"    date: {f['fixture']['date']}")
            print(f"    fixture_id: {f['fixture']['id']}")

    await api.close()

if __name__ == "__main__":
    asyncio.run(main())
