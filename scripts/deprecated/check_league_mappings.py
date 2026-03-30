"""Check which leagues have external mappings vs which don't."""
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
        r = await s.execute(text("""
            SELECT l.name, l.external_id, l.competition_type,
                   lem.external_id as mapped_ext,
                   lem.source
            FROM leagues l
            LEFT JOIN league_external_mappings lem ON l.id = lem.internal_league_id
            ORDER BY l.name
        """))
        print(f"{'Liga':<35} {'ext_id':>7} {'ctx':<20} {'mapped':>7} {'source':<15}")
        print("-" * 90)
        for row in r.fetchall():
            mapped = str(row[3]) if row[3] else "NONE"
            source = row[4] or ""
            print(f"{row[0]:<35} {row[1]:>7} {(row[2] or '?'):<20} {mapped:>7} {source:<15}")
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
