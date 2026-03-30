"""Verify fixture IDs: compare what API-Football returns vs what we have in DB."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.config_models import APIConfig
from src.api_client import APIClient
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def verify():
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30, timeout=30.0
    ))
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))

    # Get today's fixtures from API for Premier League (39) and Serie A (135)
    for league_id, league_name in [(39, "Premier League"), (135, "Serie A")]:
        print(f"\n{'='*80}")
        print(f"API-FOOTBALL FIXTURES TODAY: {league_name} (league={league_id}, season=2025)")
        print(f"{'='*80}")
        
        resp = await api._make_request("GET", "/fixtures", params={
            'league': league_id, 'season': 2025, 'date': '2026-03-15'
        })
        
        if resp.success and resp.data:
            api_fixtures = resp.data.get('response', [])
            print(f"API returned {len(api_fixtures)} fixtures:\n")
            
            api_fixture_ids = {}
            for f in api_fixtures:
                fid = f['fixture']['id']
                home = f['teams']['home']['name']
                away = f['teams']['away']['name']
                api_fixture_ids[fid] = f"{home} vs {away}"
                print(f"  API fixture {fid}: {home} vs {away}")
            
            # Now check what we have in DB for this league
            print(f"\nDB matches (NS) for today with mappings:")
            async with db._get_session() as session:
                r = await session.execute(text("""
                    SELECT m.home_team, m.away_team, mem.external_id
                    FROM matches m
                    JOIN match_external_mappings mem ON mem.internal_match_id::text = m.id::text
                        AND mem.source = 'api_football'
                    WHERE m.league_name = :ln AND m.status = 'NS'
                    AND m.fecha::date = '2026-03-15'
                    ORDER BY m.fecha
                """), {'ln': league_name})
                db_matches = r.fetchall()
                
                for dm in db_matches:
                    db_fid = dm[2]
                    match_str = f"{dm[0]} vs {dm[1]}"
                    in_api = db_fid in api_fixture_ids
                    api_match = api_fixture_ids.get(db_fid, "NOT FOUND IN API")
                    status = "✅" if in_api else "❌"
                    print(f"  {status} DB fixture {db_fid}: {match_str}")
                    if not in_api:
                        print(f"       API does NOT have fixture {db_fid} for today!")
                    elif api_match != match_str:
                        print(f"       API name: {api_match}")
        else:
            print(f"  Error: {resp.error}")

    await api.close()
    await db.close()

asyncio.run(verify())
