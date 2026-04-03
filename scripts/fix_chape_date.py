"""Fix Chapecoense match date and delete wrong pick."""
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
        # Delete wrong pick
        r1 = await s.execute(text(
            "DELETE FROM value_picks WHERE home_team ILIKE '%chapecoense%' AND away_team ILIKE '%atletico-mg%'"
        ))
        print(f"Picks eliminados: {r1.rowcount}")

        # Fix match date
        r2 = await s.execute(text(
            "UPDATE matches SET fecha = '2026-04-02 22:00:00' WHERE external_id = 1492193"
        ))
        print(f"Matches actualizados: {r2.rowcount}")
        await s.commit()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
