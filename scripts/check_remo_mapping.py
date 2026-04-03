import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig; from sqlalchemy import text
async def main():
    db = DatabaseManager(DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text("SELECT external_id, team_name, internal_team_id FROM team_external_mappings WHERE team_name = 'Remo'"))
        for row in r.fetchall():
            print(f"  {row[1]}: ext_id={row[0]} tid={row[2]}")
    await db.close()
if __name__ == "__main__":
    asyncio.run(main())
