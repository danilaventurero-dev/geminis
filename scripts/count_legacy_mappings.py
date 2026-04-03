"""Quick count of remaining legacy mappings."""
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
        r1 = await s.execute(text("SELECT COUNT(*) FROM team_external_mappings WHERE external_id ~ '^[0-9]+$'"))
        r2 = await s.execute(text("SELECT COUNT(*) FROM team_external_mappings WHERE external_id !~ '^[0-9]+$'"))
        r3 = await s.execute(text("SELECT COUNT(*) FROM team_external_mappings"))
        print(f"Total mappings: {r3.scalar()}")
        print(f"Numeric (correct): {r1.scalar()}")
        print(f"Legacy (non-numeric): {r2.scalar()}")

        # Sample of remaining legacy
        r4 = await s.execute(text(
            "SELECT DISTINCT team_name, external_id FROM team_external_mappings "
            "WHERE external_id !~ '^[0-9]+$' ORDER BY team_name LIMIT 20"
        ))
        print("\nSample remaining legacy:")
        for row in r4.fetchall():
            print(f"  {row[0]} -> '{row[1]}'")
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
