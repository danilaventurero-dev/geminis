import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def check():
    db = DatabaseManager(DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5))
    async with db._get_session() as s:
        r = await s.execute(text("SELECT column_name, data_type FROM information_schema.columns WHERE table_name='matches' AND column_name IN ('home_xg','away_xg')"))
        rows = r.fetchall()
        if rows:
            for row in rows:
                print(f"{row[0]}: {row[1]}")
        else:
            print("NO home_xg/away_xg columns found")
    await db.close()

asyncio.run(check())
