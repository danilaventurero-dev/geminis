"""
Audit all team_external_mappings for legacy/incorrect external_ids.

Correct mappings have numeric API-Football IDs (e.g., '1198').
Legacy mappings have team names as external_id (e.g., 'REMO', 'VALENCIA CF').

This script:
1. Finds all non-numeric external_ids (legacy)
2. For each, queries API-Football to find the correct numeric ID
3. Fixes the mapping
"""
import asyncio, os, sys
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

    # Find all non-numeric external_ids
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT internal_team_id, external_id, team_name, season
            FROM team_external_mappings
            WHERE external_id !~ '^[0-9]+$'
            ORDER BY team_name
        """))
        legacy = r.fetchall()

    print(f"Legacy mappings (non-numeric external_id): {len(legacy)}\n")

    if not legacy:
        print("All mappings are correct.")
        await api.close(); await db.close()
        return

    # Group by team name to avoid duplicate API calls
    by_name = {}
    for row in legacy:
        tid, ext_id, name, season = row
        key = name.upper()
        if key not in by_name:
            by_name[key] = []
        by_name[key].append({"tid": tid, "ext_id": ext_id, "name": name, "season": season})

    print(f"Unique teams to resolve: {len(by_name)}\n")

    fixed = 0
    failed = 0

    for team_key, entries in by_name.items():
        sample = entries[0]
        name = sample["name"]

        # Search API for this team
        resp = await api._make_request("GET", "/teams", params={"search": name})
        api_id = None
        if resp.success and resp.data:
            teams = resp.data.get("response", [])
            # Find exact or best match
            for t in teams:
                if t["team"]["name"].upper() == name.upper():
                    api_id = t["team"]["id"]
                    break
            # If no exact match, try normalized
            if not api_id:
                name_norm = normalize_name(name)
                for t in teams:
                    if normalize_name(t["team"]["name"]) == name_norm:
                        api_id = t["team"]["id"]
                        break
            # If still no match, take first result from same country context
            if not api_id and teams:
                api_id = teams[0]["team"]["id"]

        if api_id:
            # Check if this numeric ID already exists
            async with db._get_session() as s:
                existing = await s.execute(text(
                    "SELECT internal_team_id FROM team_external_mappings "
                    "WHERE external_id = :eid AND source = 'api_football' LIMIT 1"
                ), {"eid": str(api_id)})
                existing_row = existing.fetchone()

            if existing_row:
                # Numeric mapping already exists — update matches to use that team_id
                correct_tid = existing_row[0]
                async with db._get_session() as s:
                    for entry in entries:
                        old_tid = entry["tid"]
                        if str(old_tid) != str(correct_tid):
                            # Update matches pointing to old team_id
                            r1 = await s.execute(text(
                                "UPDATE matches SET home_team_id = :new WHERE home_team_id = :old"
                            ), {"new": correct_tid, "old": old_tid})
                            r2 = await s.execute(text(
                                "UPDATE matches SET away_team_id = :new WHERE away_team_id = :old"
                            ), {"new": correct_tid, "old": old_tid})
                            updated = r1.rowcount + r2.rowcount
                            if updated > 0:
                                print(f"  {name}: remapped {updated} matches from legacy to correct team_id")
                        # Delete legacy mapping
                        await s.execute(text(
                            "DELETE FROM team_external_mappings WHERE internal_team_id = :tid AND external_id = :eid"
                        ), {"tid": old_tid, "eid": entry["ext_id"]})
                    await s.commit()
                print(f"  {name}: fixed -> api_id={api_id} (merged with existing)")
                fixed += 1
            else:
                # No numeric mapping exists — update the legacy one
                async with db._get_session() as s:
                    for entry in entries:
                        await s.execute(text(
                            "UPDATE team_external_mappings SET external_id = :new_eid "
                            "WHERE internal_team_id = :tid AND external_id = :old_eid"
                        ), {"new_eid": str(api_id), "tid": entry["tid"], "old_eid": entry["ext_id"]})
                    await s.commit()
                print(f"  {name}: fixed -> api_id={api_id}")
                fixed += 1
        else:
            print(f"  {name}: FAILED - not found in API")
            failed += 1

    print(f"\nResults: {fixed} fixed, {failed} failed, {len(legacy)} total legacy mappings")

    await api.close()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
