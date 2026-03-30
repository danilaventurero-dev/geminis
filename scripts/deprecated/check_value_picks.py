"""Check value_picks table structure and data."""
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
            # 1. value_picks columns
            r1 = await session.execute(text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name = 'value_picks' ORDER BY ordinal_position"
            ))
            rows = r1.fetchall()
            print("value_picks columns:")
            for r in rows:
                print(f"  {r[0]}: {r[1]}")

            # 2. Count
            r2 = await session.execute(text("SELECT COUNT(*) FROM value_picks"))
            print(f"\nTotal picks: {r2.scalar()}")

            # 3. Recent picks with fixture IDs
            r3 = await session.execute(text(
                "SELECT vp.home_team, vp.away_team, vp.match_date, "
                "vp.goal_line, vp.bet_type, vp.opening_odds, vp.model_probability, vp.edge, "
                "vp.competition, vp.match_id, "
                "mem.external_id as fixture_id "
                "FROM value_picks vp "
                "LEFT JOIN match_external_mappings mem "
                "ON vp.match_id::uuid = mem.internal_match_id "
                "AND mem.source = 'api_football' "
                "ORDER BY vp.match_date DESC"
            ))
            rows3 = r3.fetchall()
            print(f"\nTodos los picks con fixture_id:")
            for r in rows3:
                print(f"  {r[0]} vs {r[1]} | {r[2]} | GL{r[3]} {r[4]} @{r[5]} | "
                      f"prob:{r[6]:.3f} edge:{r[7]:.3f} | {r[8]} | fixture:{r[10]}")

    finally:
        await db.close()

asyncio.run(check())
