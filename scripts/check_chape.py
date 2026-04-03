import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig; from sqlalchemy import text
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()

    today = get_chile_today()
    start, end = get_chile_day_range_utc(today)
    print(f"Chile today: {today}")
    print(f"UTC range: {start} to {end}\n")

    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT home_team, away_team, fecha, status, league_name "
            "FROM matches WHERE home_team ILIKE '%chapecoense%' AND away_team ILIKE '%atletico-mg%' "
            "ORDER BY fecha DESC LIMIT 5"
        ))
        for row in r.fetchall():
            print(f"  {row[0]} vs {row[1]} | {row[2]} | {row[3]} | {row[4]}")

        # Also check the pick
        r2 = await s.execute(text(
            "SELECT home_team, away_team, match_date, goal_line, bet_type, system_version "
            "FROM value_picks WHERE home_team ILIKE '%chapecoense%' ORDER BY match_date DESC LIMIT 3"
        ))
        print("\nPicks:")
        for row in r2.fetchall():
            print(f"  {row[0]} vs {row[1]} | date={row[2]} | GL{row[3]} {row[4]} | ver={row[5]}")
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
