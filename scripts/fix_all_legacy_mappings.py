"""
Fix ALL legacy team mappings using fixture data from API-Football.

Strategy: For each team with a legacy mapping (non-numeric external_id),
find a match they played, query the API for that fixture, and extract
the correct numeric team_id.

This avoids name-based search entirely — uses fixture IDs which are reliable.
"""
import asyncio, os, sys
from uuid import uuid4
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig, APIConfig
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

    # Get all teams with legacy mappings
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT DISTINCT tem.internal_team_id, tem.external_id, tem.team_name
            FROM team_external_mappings tem
            WHERE tem.external_id !~ '^[0-9]+$'
        """))
        legacy_teams = r.fetchall()

    print(f"Legacy teams to fix: {len(legacy_teams)}\n")
    if not legacy_teams:
        print("All clean."); await api.close(); await db.close(); return

    fixed = 0
    no_match = 0
    api_fail = 0

    for team_tid, old_ext, team_name in legacy_teams:
        # Find a match this team played (using team_id on matches)
        async with db._get_session() as s:
            r = await s.execute(text("""
                SELECT m.external_id, m.home_team, m.away_team,
                       CASE WHEN m.home_team_id = :tid THEN 'home' ELSE 'away' END as role
                FROM matches m
                WHERE (m.home_team_id = :tid OR m.away_team_id = :tid)
                AND m.external_id IS NOT NULL
                LIMIT 1
            """), {"tid": str(team_tid)})
            match_row = r.fetchone()

        if not match_row:
            no_match += 1
            continue

        fixture_id = match_row[0]
        role = match_row[3]

        # Query API for this fixture to get the correct team_id
        resp = await api._make_request("GET", "/fixtures", params={"id": str(fixture_id)})
        if not resp.success or not resp.data or not resp.data.get("response"):
            api_fail += 1
            continue

        fix = resp.data["response"][0]
        api_team_id = fix["teams"][role]["id"]
        api_team_name = fix["teams"][role]["name"]

        # Check if a correct numeric mapping already exists for this api_team_id
        async with db._get_session() as s:
            r_existing = await s.execute(text(
                "SELECT internal_team_id FROM team_external_mappings "
                "WHERE external_id = :eid AND source = 'api_football' LIMIT 1"
            ), {"eid": str(api_team_id)})
            existing = r_existing.fetchone()

            if existing:
                correct_tid = existing[0]
                if str(correct_tid) != str(team_tid):
                    # Remap matches from old team_id to correct one
                    r1 = await s.execute(text(
                        "UPDATE matches SET home_team_id = :new WHERE home_team_id = :old"
                    ), {"new": correct_tid, "old": team_tid})
                    r2 = await s.execute(text(
                        "UPDATE matches SET away_team_id = :new WHERE away_team_id = :old"
                    ), {"new": correct_tid, "old": team_tid})
                    remapped = r1.rowcount + r2.rowcount
                    if remapped > 0:
                        print(f"  {team_name}: remapped {remapped} matches")
                # Delete legacy mapping
                await s.execute(text(
                    "DELETE FROM team_external_mappings "
                    "WHERE internal_team_id = :tid AND external_id = :eid"
                ), {"tid": team_tid, "eid": old_ext})
            else:
                # Update legacy mapping to correct numeric ID
                await s.execute(text(
                    "UPDATE team_external_mappings SET external_id = :new_eid "
                    "WHERE internal_team_id = :tid AND external_id = :old_eid"
                ), {"new_eid": str(api_team_id), "tid": team_tid, "old_eid": old_ext})

            await s.commit()
            fixed += 1

        if fixed % 50 == 0 and fixed > 0:
            print(f"  Progress: {fixed}/{len(legacy_teams)} fixed...")

    print(f"\nResults:")
    print(f"  Fixed: {fixed}")
    print(f"  No match found: {no_match}")
    print(f"  API failures: {api_fail}")
    print(f"  Total legacy: {len(legacy_teams)}")

    # Final count
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT COUNT(*) FROM team_external_mappings WHERE external_id !~ '^[0-9]+$'"
        ))
        remaining = r.scalar()
    print(f"\n  Remaining legacy: {remaining}")

    await api.close()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
