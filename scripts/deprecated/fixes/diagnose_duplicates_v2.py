"""
Diagnóstico v2: Partidos duplicados con diferentes team_ids.
Muestra pares de partidos que parecen ser el mismo pero con IDs diferentes.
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
        # Get ALL today's matches with their mapping source
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_name, m.fecha,
                   mem.source, mem.external_id as api_football_id
            FROM matches m
            LEFT JOIN match_external_mappings mem
                ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            AND m.status = 'NS'
            ORDER BY m.fecha, m.home_team
        """)
        result = await session.execute(query, {
            'start_utc': start_utc, 'end_utc': end_utc
        })
        rows = result.fetchall()
        
        print(f"{'='*80}")
        print(f"TODOS LOS PARTIDOS NS DE HOY ({today_chile}) - {len(rows)} total")
        print(f"{'='*80}\n")
        
        # Group by approximate time to find duplicates
        from collections import defaultdict
        time_groups = defaultdict(list)
        
        for r in rows:
            # Group by hour (approximate)
            hour_key = r.fecha.strftime('%Y-%m-%d %H')
            time_groups[hour_key].append(r)
        
        # Find groups with potential duplicates (same time, similar teams)
        problem_matches = []
        
        for r in rows:
            has_mapping = r.source == 'api_football'
            marker = "✅ API-Football" if has_mapping else "❌ SIN MAPPING"
            
            # Count historical matches for away team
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
            
            home_ok = "✅" if home_count >= 10 else "❌"
            away_ok = "✅" if away_count >= 10 else "❌"
            
            print(f"  [{marker:15s}] {r.home_team} vs {r.away_team} ({r.league_name})")
            print(f"    {home_ok} home: {r.home_team} ({home_count} FT matches, id={str(r.home_team_id)[:8] if r.home_team_id else 'NULL'})")
            print(f"    {away_ok} away: {r.away_team} ({away_count} FT matches, id={str(r.away_team_id)[:8] if r.away_team_id else 'NULL'})")
            if has_mapping:
                print(f"    api_football_id: {r.api_football_id}")
            print()
            
            if home_count < 10 or away_count < 10:
                problem_matches.append(r)
        
        print(f"\n{'='*80}")
        print(f"PARTIDOS CON DATOS INSUFICIENTES: {len(problem_matches)}")
        print(f"{'='*80}")
        for p in problem_matches:
            print(f"  - {p.home_team} vs {p.away_team} (mapping: {p.source or 'NONE'})")

asyncio.run(diagnose())
