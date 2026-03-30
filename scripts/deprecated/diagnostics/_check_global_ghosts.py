"""Check for ghost/duplicate matches globally (not just today)."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def check():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()
    async with db._get_session() as session:
        # 1. Future NS matches that are duplicates
        r = await session.execute(text("""
            SELECT m.home_team, m.away_team, m.league_name, m.fecha::date as match_date,
                   COUNT(*) as cnt
            FROM matches m
            WHERE m.status = 'NS' AND m.fecha > NOW()
            GROUP BY m.home_team, m.away_team, m.league_name, m.fecha::date
            HAVING COUNT(*) > 1
            ORDER BY m.fecha::date
            LIMIT 20
        """))
        dupes = r.fetchall()
        print(f"Future duplicate NS matches: {len(dupes)}")
        for d in dupes:
            print(f"  {d.match_date} | {d.league_name} | {d.home_team} vs {d.away_team} | x{d.cnt}")

        # 2. Future NS without mapping
        r2 = await session.execute(text("""
            SELECT COUNT(*) FROM matches m
            WHERE m.status = 'NS' AND m.fecha > NOW()
            AND NOT EXISTS (
                SELECT 1 FROM match_external_mappings mem
                WHERE mem.internal_match_id = m.id AND mem.source = 'api_football'
            )
        """))
        print(f"\nFuture NS without mapping: {r2.scalar()}")

        # 3. Old vs new fixture IDs
        r3 = await session.execute(text("""
            SELECT 
                CASE WHEN mem.external_id < 1000000 THEN 'old' ELSE 'new' END as id_type,
                COUNT(*) as cnt
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id 
                AND mem.source = 'api_football'
            WHERE m.status = 'NS' AND m.fecha > NOW()
            GROUP BY CASE WHEN mem.external_id < 1000000 THEN 'old' ELSE 'new' END
        """))
        print("\nFuture NS fixture ID distribution:")
        for row in r3.fetchall():
            print(f"  {row[0]} IDs (< or >= 1M): {row[1]}")

        # 4. Sample of old fixture IDs
        r4 = await session.execute(text("""
            SELECT mem.external_id, m.home_team, m.away_team, m.league_name, m.fecha::date
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id 
                AND mem.source = 'api_football'
            WHERE m.status = 'NS' AND m.fecha > NOW()
            AND mem.external_id < 1000000
            ORDER BY m.fecha
            LIMIT 30
        """))
        old_fids = r4.fetchall()
        if old_fids:
            print(f"\nSample old fixture IDs ({len(old_fids)}):")
            for row in old_fids:
                print(f"  fid={row[0]} | {row[3]} | {row[1]} vs {row[2]} | {row[4]}")

    await db.close()

asyncio.run(check())
