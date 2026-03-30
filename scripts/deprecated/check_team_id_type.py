import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig; from sqlalchemy import text
async def c():
    db = DatabaseManager(DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text("SELECT column_name, data_type FROM information_schema.columns WHERE table_name='matches' AND column_name LIKE '%team_id%'"))
        for row in r.fetchall(): print(row)
        # Sample existing team_ids
        r2 = await s.execute(text("SELECT home_team_id, away_team_id FROM matches WHERE home_team_id IS NOT NULL LIMIT 3"))
        for row in r2.fetchall(): print(f"  sample: {row[0]} ({type(row[0]).__name__})")
    await db.close()
asyncio.run(c())
