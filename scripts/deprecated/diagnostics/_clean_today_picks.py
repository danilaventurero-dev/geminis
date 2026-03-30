"""Delete today's picks so workflow can regenerate them."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def clean():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()
    async with db._get_session() as session:
        r = await session.execute(text("""
            DELETE FROM value_picks WHERE match_date::date = '2026-03-15'
            RETURNING match_id
        """))
        deleted = r.fetchall()
        print(f"Deleted {len(deleted)} picks for today")
        await session.commit()
    await db.close()

asyncio.run(clean())
