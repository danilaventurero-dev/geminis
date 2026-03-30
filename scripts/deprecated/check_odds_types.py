"""Check type mismatch between external_id from DB and fixture id from API."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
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
        api_key=os.getenv("API_FOOTBALL_KEY", ""),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))

    mapper_repo = ExternalIdMappingRepository(db)
    id_mapper = ExternalIdMapper(mapper_repo)

    # 1. Check column type
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name='match_external_mappings' AND column_name='external_id'"
        ))
        print("Column type:", r.fetchone())

    # 2. Get Como vs Pisa match_id
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT m.id, m.home_team, m.away_team, m.league_id, mem.external_id "
            "FROM matches m "
            "JOIN match_external_mappings mem ON m.id = mem.internal_match_id "
            "WHERE (m.home_team ILIKE '%como%' AND m.away_team ILIKE '%pisa%') "
            "OR (m.home_team ILIKE '%bologna%' AND m.away_team ILIKE '%lazio%') "
            "ORDER BY m.fecha DESC LIMIT 5"
        ))
        rows = r.fetchall()

    for row in rows:
        match_id = row[0]
        home = row[1]
        away = row[2]
        league_id = row[3]
        raw_ext = row[4]
        print(f"\n{home} vs {away}")
        print(f"  match_id: {match_id}")
        print(f"  raw external_id from DB: {raw_ext} (type={type(raw_ext).__name__})")

        # 3. Use mapper like workflow does
        ext_id = await id_mapper.get_external_id(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=match_id
        )
        print(f"  mapper.get_external_id: {ext_id} (type={type(ext_id).__name__})")

        # 4. Get league external id
        league_ext = await id_mapper.get_external_id(
            entity_type=EntityType.LEAGUE,
            source=DataSource.API_FOOTBALL,
            internal_id=league_id
        )
        print(f"  league external_id: {league_ext} (type={type(league_ext).__name__})")

        # 5. Fetch odds by league and check fixture IDs
        if league_ext:
            season = 2025  # Serie A
            resp = await api._make_request("GET", "/odds", params={
                "league": league_ext,
                "season": season,
                "page": 1
            })
            if resp.success and resp.data:
                odds_list = resp.data.get("response", [])
                print(f"  Odds response: {len(odds_list)} fixtures in page 1")
                # Check first few fixture IDs
                for item in odds_list[:3]:
                    fix_id = item["fixture"]["id"]
                    print(f"    fixture_id from API: {fix_id} (type={type(fix_id).__name__})")

                # Try to find our match
                found = False
                for item in odds_list:
                    fix_id = item["fixture"]["id"]
                    if fix_id == ext_id:
                        found = True
                        print(f"  MATCH FOUND with == (same type)")
                        break
                    if str(fix_id) == str(ext_id):
                        if not found:
                            print(f"  MATCH FOUND only with str() comparison!")
                            print(f"    API fixture_id: {fix_id} ({type(fix_id).__name__})")
                            print(f"    DB external_id: {ext_id} ({type(ext_id).__name__})")
                            found = True
                        break

                if not found:
                    print(f"  NOT FOUND in page 1 odds!")
                    # Check total pages
                    paging = resp.data.get("paging", {})
                    total_pages = paging.get("total", 1)
                    print(f"  Total pages: {total_pages}")
                    print(f"  Looking for fixture_id={ext_id} in all {total_pages} pages...")

                    # Check all pages
                    all_fixture_ids = [item["fixture"]["id"] for item in odds_list]
                    for pg in range(2, total_pages + 1):
                        resp2 = await api._make_request("GET", "/odds", params={
                            "league": league_ext, "season": season, "page": pg
                        })
                        if resp2.success and resp2.data:
                            for item in resp2.data.get("response", []):
                                all_fixture_ids.append(item["fixture"]["id"])

                    print(f"  Total fixture IDs across all pages: {len(all_fixture_ids)}")
                    if ext_id in all_fixture_ids:
                        print(f"  FOUND in later page!")
                    elif int(ext_id) in all_fixture_ids:
                        print(f"  FOUND with int() cast - TYPE MISMATCH!")
                    else:
                        print(f"  NOT FOUND in any page - fixture {ext_id} has no odds in league query")
                        # Show range of fixture IDs
                        int_ids = sorted([int(x) for x in all_fixture_ids])
                        print(f"  Fixture ID range: {int_ids[0]} to {int_ids[-1]}")
                        print(f"  Our fixture: {ext_id}")

    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
