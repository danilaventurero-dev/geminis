"""
Final cleanup: Delete all ghost matches (old season fixture IDs) for today.
Ghost = match that has a mapping to an old fixture_id where API has no bookmakers.
Also delete matches without any mapping.
"""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def cleanup():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()

    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)

    # Known old-season fixture IDs from diagnostic (API returns no bookmakers)
    # These are ghost fixtures from previous seasons
    old_fixture_ids = [
        540632,  # SV Werder Bremen vs 1. FSV Mainz 05 (old Bundesliga)
        540636,  # SC Freiburg vs 1. FC Union Berlin (old Bundesliga)
        540633,  # VfB Stuttgart vs RB Leipzig (old Bundesliga)
        544488,  # RCD Mallorca vs RCD Espanyol (old La Liga)
        544483,  # FC Barcelona vs Sevilla FC (old La Liga)
        544484,  # Real Betis Balompié vs RC Celta de Vigo (old La Liga)
        544490,  # Real Sociedad de Fútbol vs CA Osasuna (old La Liga)
        538083,  # Nottingham Forest FC vs Fulham FC (old Premier League)
        538081,  # Liverpool FC vs Tottenham Hotspur FC (old Premier League)
        537097,  # Hellas Verona FC vs Genoa CFC (old Serie A)
        537095,  # Como 1907 vs AS Roma (old Serie A)
        537099,  # SS Lazio vs AC Milan (old Serie A)
    ]

    async with db._get_session() as session:
        # Step 1: Delete ghost matches by old fixture IDs
        print(f"Deleting {len(old_fixture_ids)} ghost matches with old fixture IDs...")
        
        deleted_ghosts = 0
        for fid in old_fixture_ids:
            # Find the match via mapping
            r = await session.execute(text("""
                SELECT mem.internal_match_id, m.home_team, m.away_team, m.league_name
                FROM match_external_mappings mem
                JOIN matches m ON m.id = mem.internal_match_id
                WHERE mem.source = 'api_football' AND mem.external_id = :fid
            """), {'fid': fid})
            row = r.fetchone()
            
            if row:
                mid = row[0]
                print(f"  Deleting fid={fid}: {row.home_team} vs {row.away_team} ({row.league_name})")
                
                # Delete mapping first, then match (CASCADE should handle it but be explicit)
                await session.execute(text("""
                    DELETE FROM match_external_mappings WHERE internal_match_id = :mid
                """), {'mid': mid})
                await session.execute(text("""
                    DELETE FROM value_picks WHERE match_id = :mid_str
                """), {'mid_str': str(mid)})
                await session.execute(text("""
                    DELETE FROM odds_data WHERE match_id = :mid_str
                """), {'mid_str': str(mid)})
                await session.execute(text("""
                    DELETE FROM matches WHERE id = :mid
                """), {'mid': mid})
                deleted_ghosts += 1
            else:
                print(f"  fid={fid}: not found (already deleted?)")
        
        print(f"\nDeleted {deleted_ghosts} ghost matches.\n")

        # Step 2: Delete matches without any mapping (orphans)
        print("Deleting orphan matches (no API-Football mapping) for today...")
        
        r2 = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name
            FROM matches m
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            AND m.status = 'NS'
            AND NOT EXISTS (
                SELECT 1 FROM match_external_mappings mem
                WHERE mem.internal_match_id = m.id AND mem.source = 'api_football'
            )
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        orphans = r2.fetchall()
        
        deleted_orphans = 0
        for o in orphans:
            print(f"  Deleting orphan: {o.home_team} vs {o.away_team} ({o.league_name})")
            await session.execute(text("""
                DELETE FROM value_picks WHERE match_id = :mid_str
            """), {'mid_str': str(o.id)})
            await session.execute(text("""
                DELETE FROM odds_data WHERE match_id = :mid_str
            """), {'mid_str': str(o.id)})
            await session.execute(text("""
                DELETE FROM matches WHERE id = :mid
            """), {'mid': o.id})
            deleted_orphans += 1
        
        print(f"\nDeleted {deleted_orphans} orphan matches.\n")
        
        await session.commit()

    # Verify
    async with db._get_session() as session:
        r3 = await session.execute(text("""
            SELECT COUNT(*) FROM matches m
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc AND m.status = 'NS'
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        remaining = r3.scalar()
        print(f"Remaining NS matches for today: {remaining}")

    await db.close()

asyncio.run(cleanup())
