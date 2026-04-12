"""Create rejected_picks table for tracking picks filtered out by context rules."""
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

    async with db._get_session() as session:
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS rejected_picks (
                id SERIAL PRIMARY KEY,
                match_id UUID,
                home_team VARCHAR(255),
                away_team VARCHAR(255),
                competition VARCHAR(255),
                match_date TIMESTAMP,
                goal_line NUMERIC(3,1),
                bet_type VARCHAR(10),
                model_probability NUMERIC(5,4),
                edge_raw NUMERIC(5,4),
                edge_adjusted NUMERIC(5,4),
                opening_odds NUMERIC(6,2),
                rejection_reason VARCHAR(50),
                competition_type VARCHAR(30),
                team_type VARCHAR(20),
                context_penalty NUMERIC(4,2),
                min_edge_threshold NUMERIC(4,2),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await session.commit()
        print("[OK] Tabla rejected_picks creada")

    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
