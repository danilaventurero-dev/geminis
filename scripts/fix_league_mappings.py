"""Create missing league_external_mappings from leagues.external_id."""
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
        # Find leagues without mapping
        r = await s.execute(text("""
            SELECT l.id, l.external_id, l.name
            FROM leagues l
            WHERE NOT EXISTS (
                SELECT 1 FROM league_external_mappings lem
                WHERE lem.internal_league_id = l.id AND lem.source = 'api_football'
            )
            AND l.external_id IS NOT NULL
            AND l.external_id < 100000000
        """))
        missing = r.fetchall()
        print(f"Ligas sin mapping: {len(missing)}\n")
        for row in missing:
            lid, ext_id, name = row
            await s.execute(text("""
                INSERT INTO league_external_mappings (internal_league_id, source, external_id)
                VALUES (:lid, 'api_football', :eid)
                ON CONFLICT DO NOTHING
            """), {"lid": lid, "eid": ext_id})
            print(f"  {name} (ext={ext_id}): mapping creado")
        await s.commit()
    print(f"\n[OK] {len(missing)} mappings creados")
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
