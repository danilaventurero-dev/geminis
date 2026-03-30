"""Diagnose why matches show 'Sin odds disponibles' in the workflow."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def diag():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30, timeout=30.0
    ))
    await db.initialize()

    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    print(f"Chile today: {today_chile}")
    print(f"UTC range: {start_utc} -> {end_utc}\n")

    # Step 1: Get all NS matches for today with their mappings
    async with db._get_session() as session:
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.fecha,
                   mem.external_id as fixture_id
            FROM matches m
            LEFT JOIN match_external_mappings mem 
                ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.league_name, m.fecha
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        matches = r.fetchall()

    # Step 2: Check odds_data separately (avoid type cast issues)
    async with db._get_session() as session:
        r2 = await session.execute(text("""
            SELECT match_id, COUNT(*) as cnt FROM odds_data GROUP BY match_id
        """))
        odds_counts = {row[0]: row[1] for row in r2.fetchall()}

    print(f"Total NS matches today: {len(matches)}")
    
    no_mapping = [m for m in matches if m.fixture_id is None]
    with_mapping = [m for m in matches if m.fixture_id is not None]
    
    no_odds = [m for m in with_mapping if str(m.id) not in odds_counts]
    with_odds = [m for m in with_mapping if str(m.id) in odds_counts]
    
    print(f"With mapping + odds: {len(with_odds)}")
    print(f"With mapping, NO odds: {len(no_odds)}")
    print(f"NO mapping at all: {len(no_mapping)}\n")

    if no_mapping:
        print(f"{'='*60}")
        print(f"MATCHES WITHOUT API-FOOTBALL MAPPING ({len(no_mapping)})")
        print(f"{'='*60}")
        for m in no_mapping:
            print(f"  {m.league_name} | {m.home_team} vs {m.away_team} | {m.fecha}")
        print()

    if not no_odds:
        print("All mapped matches have odds!")
        await api.close(); await db.close()
        return

    # Step 3: For no-odds matches, check API-Football directly
    print(f"{'='*60}")
    print(f"MATCHES WITH MAPPING BUT NO ODDS ({len(no_odds)})")
    print(f"{'='*60}\n")

    by_league = {}
    for m in no_odds:
        by_league.setdefault(m.league_name, []).append(m)

    for league_name, league_matches in by_league.items():
        print(f"--- {league_name} ({len(league_matches)} matches) ---")
        for m in league_matches:
            fid = m.fixture_id
            print(f"  fid={fid} (type={type(fid).__name__}) | {m.home_team} vs {m.away_team}")
            resp = await api._make_request("GET", "/odds", params={'fixture': int(fid)})
            if resp.success and resp.data:
                odds_resp = resp.data.get('response', [])
                if odds_resp and odds_resp[0].get('bookmakers'):
                    bk_count = len(odds_resp[0]['bookmakers'])
                    api_fid = odds_resp[0].get('fixture', {}).get('id')
                    print(f"    -> API HAS odds ({bk_count} bookmakers), api_fid={api_fid}")
                else:
                    print(f"    -> API response but NO bookmakers")
            else:
                print(f"    -> API ERROR: {resp.error if not resp.success else 'empty'}")
        print()

    # Step 4: Check duplicates
    print(f"{'='*60}")
    print("CHECKING FOR DUPLICATE MATCHES TODAY")
    print(f"{'='*60}\n")

    async with db._get_session() as session:
        r3 = await session.execute(text("""
            SELECT m.home_team, m.away_team, m.league_name, COUNT(*) as cnt,
                   array_agg(m.id::text) as match_ids,
                   array_agg(COALESCE(m.external_id::text, 'NULL')) as ext_ids
            FROM matches m
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc AND m.status = 'NS'
            GROUP BY m.home_team, m.away_team, m.league_name
            HAVING COUNT(*) > 1
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        dupes = r3.fetchall()

    if dupes:
        print(f"Found {len(dupes)} duplicate match groups:")
        for d in dupes:
            print(f"  {d.league_name} | {d.home_team} vs {d.away_team} | count={d.cnt}")
            print(f"    match_ids: {d.match_ids}")
            print(f"    external_ids: {d.ext_ids}")
    else:
        print("No duplicates found.")

    # Step 5: Type comparison check
    print(f"\n{'='*60}")
    print("TYPE CHECK: mapper external_id vs API fixture id")
    print(f"{'='*60}\n")

    if no_odds:
        sample = no_odds[0]
        fid = sample.fixture_id
        print(f"DB external_id: {fid} (type: {type(fid).__name__})")
        
        from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository
        from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
        mapper_repo = ExternalIdMappingRepository(db)
        mapper = ExternalIdMapper(mapper_repo)
        
        ext_id = await mapper.get_external_id(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=sample.id
        )
        print(f"Mapper returns: {ext_id} (type: {type(ext_id).__name__})")
        
        # Simulate workflow comparison
        resp = await api._make_request("GET", "/odds", params={'fixture': int(fid)})
        if resp.success and resp.data:
            odds_resp = resp.data.get('response', [])
            if odds_resp:
                api_fid = odds_resp[0]['fixture']['id']
                print(f"API fixture.id: {api_fid} (type: {type(api_fid).__name__})")
                print(f"ext_id == api_fid: {ext_id == api_fid}")

    await api.close()
    await db.close()

asyncio.run(diag())
