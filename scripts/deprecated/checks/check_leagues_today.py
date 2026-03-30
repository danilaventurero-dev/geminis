#!/usr/bin/env python3
"""
Verificar qué ligas tienen partidos hoy y cuántos partidos históricos tienen.
"""

import asyncio
import os
from datetime import date
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def check_leagues_today():
    """Verificar ligas con partidos hoy."""
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    await db.initialize()
    
    try:
        async with db._get_session() as session:
            # Obtener ligas con partidos de hoy y sus estadísticas
            query = text("""
                WITH today_matches AS (
                    SELECT DISTINCT league_name
                    FROM matches
                    WHERE status = 'NS'
                    AND DATE(fecha) = CURRENT_DATE
                ),
                historical_stats AS (
                    SELECT 
                        league_name,
                        COUNT(*) as total_matches,
                        COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished_matches,
                        COUNT(CASE WHEN status = 'FT' AND fecha >= '2025-07-01' THEN 1 END) as current_season_finished
                    FROM matches
                    GROUP BY league_name
                )
                SELECT 
                    tm.league_name,
                    COALESCE(hs.total_matches, 0) as total_matches,
                    COALESCE(hs.finished_matches, 0) as finished_matches,
                    COALESCE(hs.current_season_finished, 0) as current_season_finished,
                    COUNT(m.id) as matches_today
                FROM today_matches tm
                LEFT JOIN historical_stats hs ON tm.league_name = hs.league_name
                LEFT JOIN matches m ON tm.league_name = m.league_name 
                    AND m.status = 'NS' 
                    AND DATE(m.fecha) = CURRENT_DATE
                GROUP BY tm.league_name, hs.total_matches, hs.finished_matches, hs.current_season_finished
                ORDER BY hs.current_season_finished DESC, tm.league_name
            """)
            
            result = await session.execute(query)
            leagues = result.fetchall()
            
            if not leagues:
                print("❌ No hay partidos para hoy")
                return
            
            print(f"\n{'='*100}")
            print(f"LIGAS CON PARTIDOS HOY - {date.today()}")
            print(f"{'='*100}\n")
            
            high_confidence = []
            low_confidence = []
            
            for league in leagues:
                league_name = league[0]
                total = league[1]
                finished = league[2]
                current_season = league[3]
                today = league[4]
                
                is_high_confidence = current_season >= 50
                
                if is_high_confidence:
                    high_confidence.append(league)
                else:
                    low_confidence.append(league)
            
            # Mostrar ligas con alta confianza
            if high_confidence:
                print(f"✅ ALTA CONFIANZA (≥50 partidos finalizados temporada actual):\n")
                for league in high_confidence:
                    print(f"   {league[0]}")
                    print(f"      Partidos hoy: {league[4]}")
                    print(f"      Histórico total: {league[1]} ({league[2]} finalizados)")
                    print(f"      Temporada actual: {league[3]} finalizados")
                    print()
            
            # Mostrar ligas con baja confianza
            if low_confidence:
                print(f"⚠️  BAJA CONFIANZA (<50 partidos finalizados temporada actual):\n")
                for league in low_confidence:
                    print(f"   {league[0]}")
                    print(f"      Partidos hoy: {league[4]}")
                    print(f"      Histórico total: {league[1]} ({league[2]} finalizados)")
                    print(f"      Temporada actual: {league[3]} finalizados")
                    print()
            
            print(f"{'='*100}")
            print(f"RESUMEN:")
            print(f"   Alta confianza: {len(high_confidence)} ligas")
            print(f"   Baja confianza: {len(low_confidence)} ligas")
            print(f"   Total: {len(leagues)} ligas con partidos hoy")
            print(f"{'='*100}\n")
            
            # Verificar si hay picks existentes
            print(f"{'='*100}")
            print("PICKS EXISTENTES HOY:")
            print(f"{'='*100}\n")
            
            picks_query = text("""
                SELECT 
                    competition,
                    COUNT(*) as picks_count,
                    STRING_AGG(home_team || ' vs ' || away_team, ', ') as matches
                FROM value_picks
                WHERE match_date >= CURRENT_DATE
                GROUP BY competition
                ORDER BY competition
            """)
            
            result = await session.execute(picks_query)
            existing_picks = result.fetchall()
            
            if existing_picks:
                for pick in existing_picks:
                    print(f"   {pick[0]}: {pick[1]} picks")
                    print(f"      {pick[2]}")
                    print()
            else:
                print("   No hay picks para hoy\n")
    
    finally:
        await db.close()

if __name__ == '__main__':
    asyncio.run(check_leagues_today())
