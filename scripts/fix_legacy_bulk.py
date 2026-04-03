"""
Fix ALL remaining legacy team mappings using bulk API calls.

Strategy: For each league we track, call /teams?league=X&season=Y ONCE
to get all teams with their numeric IDs. Then match against our legacy
mappings locally — no per-team API calls needed.

API calls: ~15 (one per league) instead of ~300+ (one per team).
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.name_normalizer import normalize_name
from sqlalchemy import text


# All leagues we track + their seasons
LEAGUES = [
    (39, 2025, "Premier League"),
    (140, 2025, "La Liga"),
    (78, 2025, "Bundesliga"),
    (135, 2025, "Serie A"),
    (61, 2025, "Ligue 1"),
    (2, 2025, "Champions League"),
    (3, 2025, "Europa League"),
    (848, 2025, "Conference League"),
    (71, 2026, "Brasileirao"),
    (128, 2026, "Liga Argentina"),
    (32, 2024, "WC Qual Europe"),
    (5, 2024, "Nations League"),
    (34, 2026, "WC Qual SA"),
    (10, 2026, "Friendlies"),
    (9, 2024, "Copa America"),
    (13, 2025, "Copa Libertadores"),
    (11, 2025, "Copa Sudamericana"),
]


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

    # Step 1: Get all legacy mappings
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT internal_team_id, external_id, team_name, team_name_normalized
            FROM team_external_mappings
            WHERE external_id !~ '^[0-9]+$'
        """))
        legacy = {row[0]: {"ext": row[1], "name": row[2], "norm": row[3] or normalize_name(row[2])}
                  for row in r.fetchall()}

    print(f"Legacy mappings to fix: {len(legacy)}")

    # Step 2: Build a lookup of API team_name -> api_id from all leagues (bulk)
    api_teams = {}  # normalized_name -> api_id
    api_calls = 0

    for league_id, season, league_name in LEAGUES:
        resp = await api._make_request("GET", "/teams", params={
            "league": str(league_id), "season": str(season)
        })
        api_calls += 1
        if resp.success and resp.data:
            teams = resp.data.get("response", [])
            for t in teams:
                team = t["team"]
                norm = normalize_name(team["name"])
                api_teams[norm] = team["id"]
                # Also store original name
                api_teams[team["name"].upper()] = team["id"]
            print(f"  {league_name}: {len(teams)} teams")

    print(f"\nAPI calls used: {api_calls}")
    print(f"Total API teams loaded: {len(api_teams)}\n")

    # Step 3: Match legacy mappings against API teams locally
    fixed = 0
    not_found = 0

    async with db._get_session() as s:
        for tid, info in legacy.items():
            norm = info["norm"]
            name_upper = info["name"].upper()

            # Try normalized name match
            api_id = api_teams.get(norm) or api_teams.get(name_upper)

            if not api_id:
                # Try partial matches for common patterns
                # "Arsenal FC" -> "Arsenal", "AC Milan" -> "Milan", etc.
                for api_norm, aid in api_teams.items():
                    if norm in api_norm or api_norm in norm:
                        api_id = aid
                        break

            if not api_id:
                not_found += 1
                continue

            # Check if numeric mapping already exists
            r_existing = await s.execute(text(
                "SELECT internal_team_id FROM team_external_mappings "
                "WHERE external_id = :eid AND source = 'api_football' LIMIT 1"
            ), {"eid": str(api_id)})
            existing = r_existing.fetchone()

            if existing:
                correct_tid = existing[0]
                if str(correct_tid) != str(tid):
                    # Remap matches
                    r1 = await s.execute(text(
                        "UPDATE matches SET home_team_id = :new WHERE home_team_id = :old"
                    ), {"new": correct_tid, "old": tid})
                    r2 = await s.execute(text(
                        "UPDATE matches SET away_team_id = :new WHERE away_team_id = :old"
                    ), {"new": correct_tid, "old": tid})
                    remapped = r1.rowcount + r2.rowcount
                    if remapped > 0:
                        print(f"  {info['name']}: remapped {remapped} matches -> api_id={api_id}")
                # Delete legacy
                await s.execute(text(
                    "DELETE FROM team_external_mappings WHERE internal_team_id = :tid AND external_id = :eid"
                ), {"tid": tid, "eid": info["ext"]})
            else:
                # Update to numeric
                await s.execute(text(
                    "UPDATE team_external_mappings SET external_id = :new "
                    "WHERE internal_team_id = :tid AND external_id = :old"
                ), {"new": str(api_id), "tid": tid, "old": info["ext"]})
                print(f"  {info['name']}: updated -> api_id={api_id}")

            fixed += 1

        await s.commit()

    # Final count
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT COUNT(*) FROM team_external_mappings WHERE external_id !~ '^[0-9]+$'"
        ))
        remaining = r.scalar()

    print(f"\nResults:")
    print(f"  Fixed: {fixed}")
    print(f"  Not found: {not_found}")
    print(f"  API calls used: {api_calls} (bulk)")
    print(f"  Remaining legacy: {remaining}")

    await api.close()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
