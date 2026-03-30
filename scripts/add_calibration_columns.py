"""Add calibration columns to value_picks table."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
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

    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'value_picks'"
        ))
        existing = {row[0] for row in r.fetchall()}

        cols = {
            "model_probability_raw": "NUMERIC(8,6)",
            "model_probability_calibrated": "NUMERIC(8,6)",
            "edge_raw": "NUMERIC(8,6)",
            "edge_calibrated": "NUMERIC(8,6)",
            "ev_raw": "NUMERIC(10,2)",
            "ev_calibrated": "NUMERIC(10,2)",
            "calibration_method": "VARCHAR(50)",
        }

        for col, dtype in cols.items():
            if col not in existing:
                await s.execute(text(f"ALTER TABLE value_picks ADD COLUMN {col} {dtype}"))
                print(f"  Added {col} {dtype}")
            else:
                print(f"  {col} already exists")

        await s.commit()

    # Backfill: copy model_probability to model_probability_raw for existing picks
    async with db._get_session() as s:
        r = await s.execute(text(
            "UPDATE value_picks SET model_probability_raw = model_probability "
            "WHERE model_probability_raw IS NULL AND model_probability IS NOT NULL"
        ))
        print(f"  Backfilled model_probability_raw for {r.rowcount} rows")

        r2 = await s.execute(text(
            "UPDATE value_picks SET edge_raw = edge "
            "WHERE edge_raw IS NULL AND edge IS NOT NULL"
        ))
        print(f"  Backfilled edge_raw for {r2.rowcount} rows")

        await s.commit()

    await db.close()
    print("Done")


if __name__ == "__main__":
    asyncio.run(main())
