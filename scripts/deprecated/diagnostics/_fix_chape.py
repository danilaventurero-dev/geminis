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
        old_tid = '7f374457-5cab-465d-a498-6b8ddb620b28'
        new_tid = '5f44dc8b-8eee-413a-81c0-33d7ca65a0f5'

        for tid, label in [(old_tid, 'Chapecoense'), (new_tid, 'CHAPECOENSE-SC')]:
            r = await s.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': tid})
            print(f"{label} ({tid[:8]}): {r.scalar()} FT")

        # Fix: actualizar partidos NS que usan CHAPECOENSE-SC al tid de Chapecoense
        r2 = await s.execute(text("""
            UPDATE matches SET home_team_id = :old_tid
            WHERE home_team_id = :new_tid
            RETURNING id, home_team
        """), {'old_tid': old_tid, 'new_tid': new_tid})
        home_fixed = r2.fetchall()

        r3 = await s.execute(text("""
            UPDATE matches SET away_team_id = :old_tid
            WHERE away_team_id = :new_tid
            RETURNING id, away_team
        """), {'old_tid': old_tid, 'new_tid': new_tid})
        away_fixed = r3.fetchall()

        await s.commit()
        print(f"\nFixed {len(home_fixed)} home + {len(away_fixed)} away matches")
        for m in home_fixed:
            print(f"  home: {m[1]}")
        for m in away_fixed:
            print(f"  away: {m[1]}")

    await db.close()

asyncio.run(main())
