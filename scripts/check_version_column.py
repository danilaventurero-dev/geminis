"""Check if system_version column exists and what data we have."""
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
        # Check if column exists
        r = await s.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='value_picks' AND column_name='system_version'"
        ))
        exists = r.fetchone()
        print(f"system_version column exists: {bool(exists)}")

        # Check date range and weekly distribution
        r2 = await s.execute(text("""
            SELECT 
                EXTRACT(ISOYEAR FROM match_date)::int as iso_year,
                EXTRACT(WEEK FROM match_date)::int as iso_week,
                COUNT(*) as picks,
                COUNT(CASE WHEN result='won' THEN 1 END) as won,
                COUNT(CASE WHEN result='lost' THEN 1 END) as lost,
                MIN(match_date)::date as first_date,
                MAX(match_date)::date as last_date
            FROM value_picks
            WHERE result IS NOT NULL
            GROUP BY 1, 2
            ORDER BY 1, 2
        """))
        print("\nWeekly distribution:")
        for row in r2.fetchall():
            print(f"  {row[0]}-W{row[1]:02d}: {row[2]} picks (W:{row[3]} L:{row[4]}) [{row[5]} to {row[6]}]")
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
