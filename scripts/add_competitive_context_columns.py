"""
Migration: agregar columnas de contexto competitivo a leagues y value_picks.

Columnas en leagues:
  - league_type VARCHAR(10)       -> "League" o "Cup" de API-Football
  - team_type VARCHAR(20)         -> "club" o "national_team"
  - competition_type VARCHAR(30)  -> "league", "cup_domestic", etc.
  - importance VARCHAR(10)        -> "high", "medium", "low"

Columnas en value_picks:
  - competition_type VARCHAR(30)
  - team_type VARCHAR(20)
  - context_penalty NUMERIC(4,2)
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

COLUMNS = [
    ("leagues", "league_type", "VARCHAR(10)"),
    ("leagues", "team_type", "VARCHAR(20)"),
    ("leagues", "competition_type", "VARCHAR(30)"),
    ("leagues", "importance", "VARCHAR(10)"),
    ("value_picks", "competition_type", "VARCHAR(30)"),
    ("value_picks", "team_type", "VARCHAR(20)"),
    ("value_picks", "context_penalty", "NUMERIC(4,2)"),
]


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

    async with db._get_session() as session:
        for table, col, col_type in COLUMNS:
            check = await session.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = :table AND column_name = :col"
            ), {"table": table, "col": col})
            if check.fetchone():
                print(f"  [OK] {table}.{col} ya existe")
            else:
                await session.execute(text(
                    f"ALTER TABLE {table} ADD COLUMN {col} {col_type}"
                ))
                print(f"  [+] {table}.{col} agregada ({col_type})")
        await session.commit()

    print("\n[OK] Migration completada")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
