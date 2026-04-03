"""Create match_readiness table for preflight validation tracking."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig; from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        await s.execute(text("""
            CREATE TABLE IF NOT EXISTS match_readiness (
                id SERIAL PRIMARY KEY,
                match_id UUID NOT NULL REFERENCES matches(id),
                check_date DATE NOT NULL,
                is_ready BOOLEAN NOT NULL DEFAULT FALSE,
                has_team_ids BOOLEAN DEFAULT FALSE,
                has_league_mapping BOOLEAN DEFAULT FALSE,
                has_league_context BOOLEAN DEFAULT FALSE,
                has_sufficient_history BOOLEAN DEFAULT FALSE,
                home_ft_count INTEGER DEFAULT 0,
                away_ft_count INTEGER DEFAULT 0,
                date_is_current BOOLEAN DEFAULT FALSE,
                auto_fixes TEXT[],
                issues TEXT[],
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(match_id, check_date)
            )
        """))
        await s.execute(text("CREATE INDEX IF NOT EXISTS idx_readiness_date ON match_readiness(check_date)"))
        await s.execute(text("CREATE INDEX IF NOT EXISTS idx_readiness_ready ON match_readiness(check_date, is_ready)"))
        await s.commit()
        print("[OK] match_readiness table created")
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
