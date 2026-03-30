"""
Verificar qué partidos procesaría el workflow ahora
(solo los que tienen mapping a API-Football) y cuáles tienen datos insuficientes.
"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

async def check():
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1, max_pool_size=5
    )
    db = DatabaseManager(db_config)
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_name, mem.external_id as api_football_id
            FROM matches m
            INNER JOIN match_external_mappings mem
                ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.fecha
        """)
        result = await session.execute(query, {
            'start_utc': start_utc, 'end_utc': end_utc
        })
        rows = result.fetchall()
        
        print(f"Partidos que procesaría el workflow: {len(rows)}\n")

        problems = []
        for r in rows:
            count_q = text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """)
            home_count = 0
            away_count = 0
            if r.home_team_id:
                res = await session.execute(count_q, {'tid': str(r.home_team_id)})
                home_count = res.scalar()
            if r.away_team_id:
                res = await session.execute(count_q, {'tid': str(r.away_team_id)})
                away_count = res.scalar()
            
            h_ok = "✅" if home_count >= 10 else "❌"
            a_ok = "✅" if away_count >= 10 else "❌"
            
            status = "✅" if home_count >= 10 and away_count >= 10 else "⚠️"
            print(f"  {status} {r.home_team} vs {r.away_team} ({r.league_name}) [fixture:{r.api_football_id}]")
            if home_count < 10 or away_count < 10:
                print(f"     {h_ok} {r.home_team}: {home_count} FT | {a_ok} {r.away_team}: {away_count} FT")
                problems.append(r)
        
        print(f"\n{'='*60}")
        print(f"Total: {len(rows)} partidos | Problemas: {len(problems)}")
        if problems:
            print(f"\nPartidos con datos insuficientes (<10 FT):")
            for p in problems:
                print(f"  - {p.home_team} vs {p.away_team} (fixture:{p.api_football_id})")

asyncio.run(check())
