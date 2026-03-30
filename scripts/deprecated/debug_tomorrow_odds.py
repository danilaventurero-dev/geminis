"""Quick debug: check league mappings and odds for tomorrow's matches."""
import asyncio, os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        # Check league external mappings for qualifier leagues
        r = await s.execute(text("""
            SELECT l.name, l.id, l.external_id,
                   lem.external_id as mapped_ext_id
            FROM leagues l
            LEFT JOIN league_external_mappings lem ON l.id = lem.league_id
            WHERE l.name ILIKE '%qualification%' OR l.name ILIKE '%nations%'
        """))
        rows = r.fetchall()
        print("League mappings:")
        for row in rows:
            print(f"  {row[0]}: id={row[1]}, ext_id={row[2]}, mapped={row[3]}")

        # Check if league_external_mappings table exists and has data
        r2 = await s.execute(text("SELECT COUNT(*) FROM league_external_mappings"))
        print(f"\nTotal league_external_mappings: {r2.scalar()}")

        # Check what the ExternalIdMapper would return
        r3 = await s.execute(text("""
            SELECT l.name, l.id, lem.external_id, lem.source
            FROM leagues l
            JOIN league_external_mappings lem ON l.id = lem.league_id
            ORDER BY l.name
        """))
        print("\nAll league mappings:")
        for row in r3.fetchall():
            print(f"  {row[0]}: league_id={row[1]}, ext={row[2]}, source={row[3]}")

    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
