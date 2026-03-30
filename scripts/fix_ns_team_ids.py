"""Fix team_ids for NS matches using team_external_mappings from historical data."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.name_normalizer import normalize_name
from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=5))
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0))
    await db.initialize()

    async with db._get_session() as session:
        # Find NS matches without team_ids
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, mem.external_id as fixture_id
            FROM matches m
            JOIN match_external_mappings mem ON m.id = mem.internal_match_id AND mem.source = 'api_football'
            WHERE m.status = 'NS' AND (m.home_team_id IS NULL OR m.away_team_id IS NULL)
        """))
        ns_matches = r.fetchall()
        print(f"NS matches sin team_ids: {len(ns_matches)}\n")

        fixed = 0
        for match in ns_matches:
            mid, home, away, fid = match
            # Get fixture details from API to get team IDs
            resp = await api._make_request("GET", "/fixtures", params={"id": str(fid)})
            if not resp.success or not resp.data:
                print(f"  {home} vs {away}: API error")
                continue
            fixtures = resp.data.get("response", [])
            if not fixtures:
                print(f"  {home} vs {away}: fixture not found")
                continue

            f = fixtures[0]
            home_api_id = f["teams"]["home"]["id"]
            away_api_id = f["teams"]["away"]["id"]
            home_name = f["teams"]["home"]["name"]
            away_name = f["teams"]["away"]["name"]

            # Resolve UUIDs from team_external_mappings
            home_uuid = None
            away_uuid = None
            for role, api_tid, tname in [("home", home_api_id, home_name), ("away", away_api_id, away_name)]:
                r_tm = await session.execute(text(
                    "SELECT internal_team_id FROM team_external_mappings "
                    "WHERE source = 'api_football' AND external_id = :eid LIMIT 1"
                ), {"eid": str(api_tid)})
                tm_row = r_tm.fetchone()
                if tm_row:
                    if role == "home": home_uuid = tm_row[0]
                    else: away_uuid = tm_row[0]
                else:
                    # Create mapping
                    from uuid import uuid4
                    tid = uuid4()
                    tnorm = normalize_name(tname)
                    await session.execute(text("""
                        INSERT INTO team_external_mappings
                            (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                        VALUES (:tid, 'api_football', :eid, :tname, :tnorm, :season)
                        ON CONFLICT DO NOTHING
                    """), {"tid": tid, "eid": str(api_tid), "tname": tname, "tnorm": tnorm, "season": 2024})
                    if role == "home": home_uuid = tid
                    else: away_uuid = tid

            if home_uuid and away_uuid:
                await session.execute(text("""
                    UPDATE matches SET home_team_id = :htid, away_team_id = :atid
                    WHERE id = :mid
                """), {"htid": home_uuid, "atid": away_uuid, "mid": mid})
                fixed += 1
                print(f"  {home} vs {away}: OK")
            else:
                print(f"  {home} vs {away}: could not resolve team_ids")

        await session.commit()
        print(f"\nFixed: {fixed}/{len(ns_matches)}")

    await api.close()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
