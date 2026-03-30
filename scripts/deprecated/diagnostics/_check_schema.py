import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def check():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    async with db._get_session() as s:
        r = await s.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='leagues' ORDER BY ordinal_position"))
        print("LEAGUES columns:")
        for row in r.fetchall():
            print(f"  {row[0]}")
        
        r2 = await s.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='league_mapping' ORDER BY ordinal_position"))
        print("\nLEAGUE_MAPPING columns:")
        for row in r2.fetchall():
            print(f"  {row[0]}")
    await db.close()

asyncio.run(check())
