import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text

async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3
    ))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT mem.external_id, m.home_team, m.away_team
            FROM match_external_mappings mem
            JOIN matches m ON m.id = mem.internal_match_id
            WHERE m.home_team ILIKE '%CHAPE%'
            AND mem.source = 'api_football'
            ORDER BY m.fecha DESC LIMIT 5
        """))
        for row in r.fetchall():
            print(f"fixture_id={row[0]} | {row[1]} vs {row[2]}")

        # team_external_mappings para Chapecoense
        r2 = await s.execute(text("""
            SELECT * FROM team_external_mappings
            WHERE team_name ILIKE '%chape%'
        """))
        rows = r2.fetchall()
        if rows:
            print(f"\nteam_external_mappings:")
            for row in rows:
                print(f"  {row}")
        else:
            print("\nNo hay team_external_mappings para Chapecoense")
    await db.close()

asyncio.run(main())
