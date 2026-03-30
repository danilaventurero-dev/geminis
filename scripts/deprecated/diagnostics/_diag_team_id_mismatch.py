"""Check all today's NS matches for team_id mismatches (team has 0 FT in league)."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def diag():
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
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.league_id,
                   m.home_team_id, m.away_team_id
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id
                AND mem.source = 'api_football'
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.league_name
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        matches = r.fetchall()

        print(f"Checking {len(matches)} matches for team_id issues...\n")

        problems = []
        for m in matches:
            issues = []
            
            if m.home_team_id:
                r2 = await session.execute(text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                """), {'tid': m.home_team_id, 'lid': m.league_id})
                home_ft = r2.scalar()
                if home_ft == 0:
                    issues.append(f"HOME '{m.home_team}' tid={m.home_team_id} has 0 FT in league")
            else:
                issues.append(f"HOME '{m.home_team}' has NULL team_id")

            if m.away_team_id:
                r3 = await session.execute(text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                """), {'tid': m.away_team_id, 'lid': m.league_id})
                away_ft = r3.scalar()
                if away_ft == 0:
                    issues.append(f"AWAY '{m.away_team}' tid={m.away_team_id} has 0 FT in league")
            else:
                issues.append(f"AWAY '{m.away_team}' has NULL team_id")

            if issues:
                problems.append((m, issues))

        if not problems:
            print("All matches have valid team_ids with historical data!")
        else:
            print(f"PROBLEMS FOUND: {len(problems)} matches\n")
            for m, issues in problems:
                print(f"{m.league_name} | {m.home_team} vs {m.away_team}")
                for issue in issues:
                    print(f"  -> {issue}")
                print()

    await db.close()

asyncio.run(diag())
