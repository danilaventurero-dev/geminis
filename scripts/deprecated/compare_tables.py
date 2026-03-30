"""Compare value_picks vs value_bets tables."""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text

async def check():
    config = ConfigurationManager.load()._config
    db = DatabaseManager(config.database)
    await db.initialize()
    try:
        async with db._get_session() as session:
            # value_picks
            r1 = await session.execute(text("SELECT COUNT(*) FROM value_picks"))
            print(f"value_picks: {r1.scalar()} rows")
            r1b = await session.execute(text(
                "SELECT MIN(match_date), MAX(match_date) FROM value_picks"
            ))
            row = r1b.fetchone()
            print(f"  rango: {row[0]} → {row[1]}")

            # value_bets
            r2 = await session.execute(text("SELECT COUNT(*) FROM value_bets"))
            print(f"\nvalue_bets: {r2.scalar()} rows")
            r2b = await session.execute(text(
                "SELECT MIN(match_date), MAX(match_date) FROM value_bets"
            ))
            row2 = r2b.fetchone()
            print(f"  rango: {row2[0]} → {row2[1]}")

            # value_bets columns
            r3 = await session.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'value_bets' ORDER BY ordinal_position"
            ))
            print(f"\nvalue_bets columns: {[r[0] for r in r3.fetchall()]}")

            # value_picks columns
            r4 = await session.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'value_picks' ORDER BY ordinal_position"
            ))
            print(f"\nvalue_picks columns: {[r[0] for r in r4.fetchall()]}")

            # Check overlap - same match_id in both?
            r5 = await session.execute(text(
                "SELECT COUNT(*) FROM value_picks vp "
                "JOIN value_bets vb ON vp.match_id = vb.match_id"
            ))
            print(f"\nOverlap (same match_id in both): {r5.scalar()}")

            # Who writes to value_bets?
            r6 = await session.execute(text(
                "SELECT DISTINCT bookmaker FROM value_bets WHERE bookmaker IS NOT NULL"
            ))
            print(f"value_bets bookmakers: {[r[0] for r in r6.fetchall()]}")

            r7 = await session.execute(text(
                "SELECT DISTINCT competition FROM value_picks WHERE competition IS NOT NULL LIMIT 10"
            ))
            print(f"value_picks competitions: {[r[0] for r in r7.fetchall()]}")
    finally:
        await db.close()

asyncio.run(check())
