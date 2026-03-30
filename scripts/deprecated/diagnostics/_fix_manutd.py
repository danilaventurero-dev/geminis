"""Fix Manchester United team_id - was incorrectly mapped to Man City."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def fix():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()

    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)

    async with db._get_session() as session:
        # Find Man Utd in historical PL matches
        r = await session.execute(text("""
            SELECT DISTINCT home_team_id as tid, home_team as name, COUNT(*) as cnt
            FROM matches
            WHERE league_name = 'Premier League' AND status = 'FT'
            AND (home_team ILIKE '%manchester united%' OR home_team ILIKE '%man united%')
            AND home_team_id IS NOT NULL
            GROUP BY home_team_id, home_team
            UNION
            SELECT DISTINCT away_team_id, away_team, COUNT(*)
            FROM matches
            WHERE league_name = 'Premier League' AND status = 'FT'
            AND (away_team ILIKE '%manchester united%' OR away_team ILIKE '%man united%')
            AND away_team_id IS NOT NULL
            GROUP BY away_team_id, away_team
        """))
        candidates = r.fetchall()
        print("Manchester United candidates:")
        for c in candidates:
            print(f"  tid={c.tid} name='{c.name}' cnt={c.cnt}")

        if candidates:
            correct_tid = candidates[0].tid
            print(f"\nUsing: {correct_tid} ('{candidates[0].name}')")

            # Find the NS match
            r2 = await session.execute(text("""
                SELECT id, home_team, home_team_id FROM matches
                WHERE home_team ILIKE '%manchester u%'
                AND status = 'NS'
                AND fecha >= :start_utc AND fecha <= :end_utc
            """), {'start_utc': start_utc, 'end_utc': end_utc})
            ns = r2.fetchone()
            if ns:
                print(f"NS match: {ns.home_team} (current tid={ns.home_team_id})")
                await session.execute(text("""
                    UPDATE matches SET home_team_id = :tid WHERE id = :mid
                """), {'tid': correct_tid, 'mid': ns.id})
                await session.commit()
                print(f"Fixed to: {correct_tid}")
            else:
                print("NS match not found")
        else:
            print("No candidates found!")

    await db.close()

asyncio.run(fix())
