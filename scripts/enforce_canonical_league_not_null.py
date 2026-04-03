#!/usr/bin/env python3
"""
Enforce NOT NULL constraint on matches.canonical_league_id.

Safety check: only applies ALTER TABLE if zero matches have NULL canonical_league_id.
If any NULLs remain, reports the count and exits without altering.

Usage:
    python scripts/enforce_canonical_league_not_null.py
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()


async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from sqlalchemy import text

    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=3,
    )

    db = DatabaseManager(db_config)
    await db.initialize()

    try:
        async with db._get_session() as session:
            # Step 1: Count matches with NULL canonical_league_id
            result = await session.execute(text(
                "SELECT COUNT(*) FROM matches WHERE canonical_league_id IS NULL"
            ))
            null_count = result.scalar()

            total_result = await session.execute(text("SELECT COUNT(*) FROM matches"))
            total = total_result.scalar()

            print(f"Total matches: {total}")
            print(f"Matches with NULL canonical_league_id: {null_count}")

            if null_count > 0:
                pct = (null_count / total * 100) if total > 0 else 0
                print(
                    f"\n❌ Cannot enforce NOT NULL: {null_count} matches ({pct:.2f}%) "
                    f"still have NULL canonical_league_id."
                )
                print("Resolve these before running this script again.")
                sys.exit(1)

            # Step 2: Apply NOT NULL constraint
            print("\n✅ All matches have canonical_league_id. Applying NOT NULL constraint...")
            await session.execute(text(
                "ALTER TABLE matches ALTER COLUMN canonical_league_id SET NOT NULL"
            ))
            await session.commit()
            print("✅ ALTER TABLE matches ALTER COLUMN canonical_league_id SET NOT NULL — done.")

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
