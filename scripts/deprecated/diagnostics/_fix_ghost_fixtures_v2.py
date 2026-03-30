"""
Delete ghost fixtures that have old fixture IDs from previous seasons.
These are duplicates — the correct fixtures already exist with new IDs.
"""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def fix():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))

    async with db._get_session() as session:
        # Find ALL duplicate NS matches: same date, same league, 
        # where one has old fixture ID and the other has new fixture ID
        r = await session.execute(text("""
            WITH today_ns AS (
                SELECT m.id, m.home_team, m.away_team, m.fecha, m.league_name,
                       mem.external_id as fixture_id
                FROM matches m
                JOIN match_external_mappings mem ON mem.internal_match_id::text = m.id::text
                    AND mem.source = 'api_football'
                WHERE m.status = 'NS'
                AND m.fecha::date = '2026-03-15'
            )
            SELECT t1.id as ghost_id, t1.home_team as ghost_home, t1.away_team as ghost_away,
                   t1.fixture_id as ghost_fid,
                   t2.id as real_id, t2.home_team as real_home, t2.away_team as real_away,
                   t2.fixture_id as real_fid,
                   t1.league_name
            FROM today_ns t1
            JOIN today_ns t2 ON t1.fecha = t2.fecha 
                AND t1.league_name = t2.league_name
                AND t1.id != t2.id
                AND t1.fixture_id < t2.fixture_id
            ORDER BY t1.league_name, t1.fecha
        """))
        dupes = r.fetchall()
        
        if not dupes:
            print("No duplicates found!")
            # Check for ghosts without a matching real fixture
            r2 = await session.execute(text("""
                SELECT m.id, m.home_team, m.away_team, m.league_name,
                       mem.external_id as fixture_id,
                       (SELECT COUNT(*) FROM odds_data od WHERE od.match_id = m.id::text) as odds_count
                FROM matches m
                JOIN match_external_mappings mem ON mem.internal_match_id::text = m.id::text
                    AND mem.source = 'api_football'
                WHERE m.status = 'NS'
                AND m.fecha::date = '2026-03-15'
                ORDER BY m.league_name, m.fecha
            """))
            all_matches = r2.fetchall()
            print(f"\nAll NS matches for today: {len(all_matches)}")
            for m in all_matches:
                print(f"  fixture={m.fixture_id} odds={m.odds_count} | {m.home_team} vs {m.away_team} ({m.league_name})")
            await db.close()
            return
        
        print(f"Found {len(dupes)} duplicate pairs:\n")
        ghost_ids = []
        for d in dupes:
            print(f"  GHOST: fixture {d.ghost_fid} | {d.ghost_home} vs {d.ghost_away}")
            print(f"  REAL:  fixture {d.real_fid} | {d.real_home} vs {d.real_away}")
            print(f"  League: {d.league_name}")
            print()
            ghost_ids.append(d.ghost_id)
        
        # Delete ghosts
        for gid in ghost_ids:
            # Delete odds
            await session.execute(text("DELETE FROM odds_data WHERE match_id = :mid"), {'mid': str(gid)})
            # Delete picks
            await session.execute(text("DELETE FROM value_picks WHERE match_id = :mid"), {'mid': str(gid)})
            # Delete mapping
            await session.execute(text("DELETE FROM match_external_mappings WHERE internal_match_id::text = :mid"), {'mid': str(gid)})
            # Delete match
            await session.execute(text("DELETE FROM matches WHERE id = :mid"), {'mid': gid})
        
        await session.commit()
        print(f"✅ Deleted {len(ghost_ids)} ghost fixtures")
        
        # Check remaining
        r3 = await session.execute(text("""
            SELECT COUNT(*) FROM matches WHERE status = 'NS' AND fecha::date = '2026-03-15'
        """))
        print(f"Remaining NS matches for today: {r3.scalar()}")

    await db.close()

asyncio.run(fix())
