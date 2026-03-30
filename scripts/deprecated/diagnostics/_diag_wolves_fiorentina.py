#!/usr/bin/env python3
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
        for name in ['Wolves', 'Wolverhampton', 'Cremonese', 'Fiorentina']:
            r = await s.execute(text("""
                SELECT home_team, home_team_id, league_name, status, COUNT(*) as cnt
                FROM matches
                WHERE home_team ILIKE :pat AND home_team_id IS NOT NULL
                GROUP BY home_team, home_team_id, league_name, status
                UNION ALL
                SELECT away_team, away_team_id, league_name, status, COUNT(*)
                FROM matches
                WHERE away_team ILIKE :pat AND away_team_id IS NOT NULL
                GROUP BY away_team, away_team_id, league_name, status
                ORDER BY cnt DESC
            """), {'pat': f'%{name}%'})
            rows = r.fetchall()
            print(f"--- {name} ---")
            for row in rows:
                print(f"  \"{row[0]}\" tid={str(row[1])[:8]} liga={row[2]} status={row[3]} cnt={row[4]}")
            print()

    await db.close()

asyncio.run(main())
