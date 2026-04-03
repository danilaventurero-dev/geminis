"""Add system_version column to value_picks and backfill existing as 'legacy'."""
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
        # Add column if not exists
        r = await s.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='value_picks' AND column_name='system_version'"
        ))
        if r.fetchone():
            print("[OK] system_version already exists")
        else:
            await s.execute(text(
                "ALTER TABLE value_picks ADD COLUMN system_version VARCHAR(20) DEFAULT 'legacy'"
            ))
            print("[+] system_version column added")

        # Backfill existing picks
        r2 = await s.execute(text(
            "UPDATE value_picks SET system_version = 'legacy' WHERE system_version IS NULL"
        ))
        print(f"[OK] Backfilled {r2.rowcount} picks as 'legacy'")
        await s.commit()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
