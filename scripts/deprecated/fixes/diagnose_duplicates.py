"""
Diagnóstico: Partidos duplicados de diferentes fuentes.
Muestra qué fuente creó cada partido de hoy.
"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

async def diagnose():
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
        # Get today's matches with their external mappings
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_id, m.fecha,
                   eim.source, eim.external_id as match_ext_id
            FROM matches m
            LEFT JOIN external_id_mappings eim 
                ON eim.internal_id = m.id::text AND eim.entity_type = 'match'
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.home_team, m.away_team, eim.source
        """)
        result = await session.execute(query, {
            'start_utc': start_utc, 'end_utc': end_utc
        })
        rows = result.fetchall()
        
        print(f"{'='*80}")
        print(f"PARTIDOS DE HOY CON FUENTE ({today_chile})")
        print(f"{'='*80}\n")
        
        # Group by similar matches
        from collections import defaultdict
        groups = defaultdict(list)
        for r in rows:
            # Normalize for grouping
            key = f"{r.fecha}_{r.league_id}"
            groups[key].append(r)
        
        # Show all matches sorted
        prev_home = None
        for r in rows:
            source = r.source or "SIN MAPPING"
            marker = ""
            if r.home_team_id is None:
                marker = " ⚠️ NULL team_ids"
            print(f"  [{source:15s}] {r.home_team} vs {r.away_team}{marker}")
            print(f"                   home_id={r.home_team_id}, away_id={r.away_team_id}")
            print(f"                   match_ext_id={r.match_ext_id}")
            print()
        
        # Now find the problematic teams: same team, different IDs
        print(f"\n{'='*80}")
        print("EQUIPOS CON MÚLTIPLES team_ids HOY")
        print(f"{'='*80}\n")
        
        team_ids_query = text("""
            SELECT team_name, array_agg(DISTINCT team_id::text) as ids, COUNT(DISTINCT team_id) as cnt
            FROM (
                SELECT home_team as team_name, home_team_id as team_id FROM matches
                WHERE fecha >= :start_utc AND fecha <= :end_utc AND home_team_id IS NOT NULL
                UNION ALL
                SELECT away_team, away_team_id FROM matches
                WHERE fecha >= :start_utc AND fecha <= :end_utc AND away_team_id IS NOT NULL
            ) sub
            GROUP BY team_name
            HAVING COUNT(DISTINCT team_id) > 1
        """)
        team_result = await session.execute(team_ids_query, {
            'start_utc': start_utc, 'end_utc': end_utc
        })
        multi_id_teams = team_result.fetchall()
        
        if multi_id_teams:
            for t in multi_id_teams:
                print(f"  {t.team_name}: {t.cnt} IDs diferentes: {t.ids}")
        else:
            print("  Ninguno (los duplicados usan nombres diferentes)")

asyncio.run(diagnose())
