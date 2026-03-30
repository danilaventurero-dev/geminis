"""Quick verification of today's matches after cleanup."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def verify():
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

    async with db._get_session() as session:
        r = await session.execute(text("""
            SELECT m.home_team, m.away_team, m.league_name, mem.external_id as fid
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id 
                AND mem.source = 'api_football'
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.league_name, m.fecha
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        matches = r.fetchall()

        # Check for orphans
        r2 = await session.execute(text("""
            SELECT COUNT(*) FROM matches m
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            AND NOT EXISTS (
                SELECT 1 FROM match_external_mappings mem
                WHERE mem.internal_match_id = m.id AND mem.source = 'api_football'
            )
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        orphans = r2.scalar()

        # Check for duplicates
        r3 = await session.execute(text("""
            SELECT m.home_team, m.away_team, COUNT(*) as cnt
            FROM matches m
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            GROUP BY m.home_team, m.away_team
            HAVING COUNT(*) > 1
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        dupes = r3.fetchall()

    by_league = {}
    for m in matches:
        by_league.setdefault(m.league_name, []).append(m)

    print(f"Today's NS matches: {len(matches)}")
    print(f"Orphans (no mapping): {orphans}")
    print(f"Duplicates: {len(dupes)}\n")

    for league, lm in sorted(by_league.items()):
        print(f"{league} ({len(lm)} matches):")
        for m in lm:
            old_flag = " ⚠️OLD" if m.fid < 1000000 else ""
            print(f"  fid={m.fid} | {m.home_team} vs {m.away_team}{old_flag}")
        print()

    if dupes:
        print("DUPLICATES:")
        for d in dupes:
            print(f"  {d.home_team} vs {d.away_team} x{d.cnt}")

    await db.close()

asyncio.run(verify())
