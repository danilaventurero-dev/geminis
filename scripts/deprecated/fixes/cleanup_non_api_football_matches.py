"""
Limpieza: Eliminar partidos que NO fueron creados por API-Football.
Estos son duplicados creados por The Odds API u otras fuentes que violan
la regla de que solo API-Football puede crear partidos.

Solo elimina partidos con status='NS' (no tocamos resultados históricos).
"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

async def cleanup():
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
        # Find matches without API-Football mapping
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.fecha, m.home_team_id
            FROM matches m
            LEFT JOIN match_external_mappings mem
                ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            AND m.status = 'NS'
            AND mem.id IS NULL
            ORDER BY m.fecha
        """)
        result = await session.execute(query, {
            'start_utc': start_utc, 'end_utc': end_utc
        })
        orphan_matches = result.fetchall()
        
        print(f"{'='*80}")
        print(f"PARTIDOS SIN MAPPING API-FOOTBALL ({today_chile})")
        print(f"{'='*80}\n")
        print(f"Total: {len(orphan_matches)}\n")
        
        if not orphan_matches:
            print("✅ No hay partidos huérfanos. Todo limpio.")
            return
        
        for m in orphan_matches:
            tid = "NULL" if m.home_team_id is None else str(m.home_team_id)[:8]
            print(f"  🗑️  {m.home_team} vs {m.away_team} ({m.league_name}) - team_id: {tid}...")
        
        print(f"\n¿Eliminar estos {len(orphan_matches)} partidos? (s/n): ", end="")
        confirm = input().strip().lower()
        
        if confirm != 's':
            print("Cancelado.")
            return
        
        # Delete odds first (FK constraint)
        match_ids = [m.id for m in orphan_matches]
        
        delete_odds = text("""
            DELETE FROM odds WHERE match_id = ANY(:match_ids)
        """)
        odds_result = await session.execute(delete_odds, {'match_ids': match_ids})
        print(f"\n  Odds eliminadas: {odds_result.rowcount}")
        
        # Delete value_picks
        delete_picks = text("""
            DELETE FROM value_picks WHERE match_id = ANY(:match_ids)
        """)
        picks_result = await session.execute(delete_picks, {'match_ids': match_ids})
        print(f"  Picks eliminados: {picks_result.rowcount}")
        
        # Delete any other mappings (the_odds_api, etc.)
        delete_mappings = text("""
            DELETE FROM match_external_mappings WHERE internal_match_id = ANY(:match_ids)
        """)
        map_result = await session.execute(delete_mappings, {'match_ids': match_ids})
        print(f"  Mappings eliminados: {map_result.rowcount}")
        
        # Delete the matches
        delete_matches = text("""
            DELETE FROM matches WHERE id = ANY(:match_ids)
        """)
        match_result = await session.execute(delete_matches, {'match_ids': match_ids})
        print(f"  Partidos eliminados: {match_result.rowcount}")
        
        await session.commit()
        print(f"\n✅ Limpieza completada. {match_result.rowcount} partidos duplicados eliminados.")

asyncio.run(cleanup())
