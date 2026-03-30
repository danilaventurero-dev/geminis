#!/usr/bin/env python3
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text

async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3
    ))
    await db.initialize()
    today = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today)

    async with db._get_session() as s:
        # Partido de hoy
        r = await s.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_id, m.league_name,
                   m.home_team_id, m.away_team_id
            FROM matches m
            WHERE m.home_team ILIKE '%CHAPE%'
            AND m.fecha >= :start AND m.fecha <= :end
        """), {'start': start_utc, 'end': end_utc})
        row = r.fetchone()
        if row:
            print(f"Partido: {row.home_team} vs {row.away_team} ({row.league_name})")
            print(f"  home_tid: {row.home_team_id}")
            print(f"  away_tid: {row.away_team_id}")
            print()

            for role, tid, name in [('HOME', row.home_team_id, row.home_team),
                                     ('AWAY', row.away_team_id, row.away_team)]:
                # FT con este tid
                r2 = await s.execute(text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND status = 'FT' AND home_goals IS NOT NULL
                """), {'tid': tid})
                print(f"  {role} {name} tid={str(tid)[:8]}: {r2.scalar()} FT")

            # Buscar variantes
            for pat in ['%Chape%', '%CHAPE%', '%Gremio%', '%GREMIO%', '%Grêmio%']:
                r3 = await s.execute(text("""
                    SELECT DISTINCT home_team, home_team_id, league_name, status, COUNT(*) cnt
                    FROM matches
                    WHERE home_team ILIKE :p AND home_team_id IS NOT NULL
                    GROUP BY home_team, home_team_id, league_name, status
                    UNION ALL
                    SELECT DISTINCT away_team, away_team_id, league_name, status, COUNT(*)
                    FROM matches
                    WHERE away_team ILIKE :p AND away_team_id IS NOT NULL
                    GROUP BY away_team, away_team_id, league_name, status
                    ORDER BY cnt DESC
                """), {'p': pat})
                rows = r3.fetchall()
                if rows:
                    print(f"\n  Búsqueda '{pat}':")
                    for r in rows:
                        print(f"    \"{r[0]}\" tid={str(r[1])[:8]} liga={r[2]} {r[3]} cnt={r[4]}")

    await db.close()

asyncio.run(main())
