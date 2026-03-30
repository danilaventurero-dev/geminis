#!/usr/bin/env python3
"""Diagnosticar por qué Cremonese y Brentford no tienen xG."""
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text

async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    from src.name_normalizer import normalize_name

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3
    ))
    await db.initialize()
    today = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today)

    async with db._get_session() as s:
        for home in ['Cremonese', 'Brentford']:
            r = await s.execute(text("""
                SELECT m.id, m.home_team, m.away_team, m.league_name, m.league_id,
                       m.home_team_id, m.away_team_id, m.status, m.home_xg, m.away_xg
                FROM matches m
                WHERE m.home_team ILIKE :h
                AND m.fecha >= :start AND m.fecha <= :end
            """), {'h': f'%{home}%', 'start': start_utc, 'end': end_utc})
            row = r.fetchone()
            if not row:
                print(f"{home}: NO ENCONTRADO en partidos de hoy\n")
                continue

            print(f"=== {row.home_team} vs {row.away_team} ({row.league_name}) ===")
            print(f"  match_id: {row.id}")
            print(f"  home_team_id: {row.home_team_id}")
            print(f"  away_team_id: {row.away_team_id}")
            print(f"  xG: home={row.home_xg} away={row.away_xg}")
            print()

            for role, tid, name in [('HOME', row.home_team_id, row.home_team),
                                     ('AWAY', row.away_team_id, row.away_team)]:
                if tid:
                    r2 = await s.execute(text("""
                        SELECT COUNT(*) FROM matches
                        WHERE (home_team_id = :tid OR away_team_id = :tid)
                        AND status = 'FT' AND home_goals IS NOT NULL
                    """), {'tid': tid})
                    ft_count = r2.scalar()

                    r3 = await s.execute(text("""
                        SELECT COUNT(*) FROM matches
                        WHERE (home_team_id = :tid OR away_team_id = :tid)
                        AND league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                    """), {'tid': tid, 'lid': row.league_id})
                    ft_league = r3.scalar()

                    print(f"  {role} {name} (tid={str(tid)[:8]}): {ft_count} FT total, {ft_league} FT en liga")
                else:
                    print(f"  {role} {name}: SIN team_id")

                    norm = normalize_name(name)
                    r4 = await s.execute(text("""
                        SELECT home_team_id as tid, home_team, COUNT(*) as cnt FROM matches
                        WHERE home_team_normalized = :n AND status = 'FT' AND home_goals IS NOT NULL
                        AND home_team_id IS NOT NULL
                        GROUP BY home_team_id, home_team
                        UNION ALL
                        SELECT away_team_id, away_team, COUNT(*) FROM matches
                        WHERE away_team_normalized = :n AND status = 'FT' AND home_goals IS NOT NULL
                        AND away_team_id IS NOT NULL
                        GROUP BY away_team_id, away_team
                        ORDER BY cnt DESC
                    """), {'n': norm})
                    alts = r4.fetchall()
                    if alts:
                        print(f"    Alternativas por nombre normalizado ({norm}):")
                        for a in alts:
                            print(f"      tid={str(a.tid)[:8]} name=\"{a.home_team}\" FT={a.cnt}")
                    else:
                        # Buscar con LIKE
                        r5 = await s.execute(text("""
                            SELECT DISTINCT home_team, home_team_id, home_team_normalized
                            FROM matches WHERE home_team ILIKE :pat
                            AND status = 'FT' AND home_team_id IS NOT NULL
                            LIMIT 5
                        """), {'pat': f'%{name[:5]}%'})
                        fuzzy = r5.fetchall()
                        if fuzzy:
                            print(f"    Búsqueda fuzzy ({name[:5]}%):")
                            for f in fuzzy:
                                print(f"      \"{f.home_team}\" norm={f.home_team_normalized} tid={str(f.home_team_id)[:8]}")
                        else:
                            print(f"    No hay datos históricos para \"{name}\"")
            print()

    await db.close()

asyncio.run(main())
