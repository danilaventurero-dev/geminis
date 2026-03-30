#!/usr/bin/env python3
"""Verificar todos los partidos disponibles para hoy."""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_today():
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
    
    try:
        await db.initialize()
        
        async with db._get_session() as session:
            # Verificar partidos de hoy de TODAS las ligas
            query = text("""
                SELECT 
                    league_name,
                    home_team,
                    away_team,
                    fecha,
                    status
                FROM matches
                WHERE DATE(fecha) = CURRENT_DATE
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(query)
            today_matches = result.fetchall()
            
            print(f"\n{'='*80}")
            print(f"PARTIDOS DISPONIBLES HOY ({datetime.now().strftime('%Y-%m-%d')})")
            print(f"{'='*80}\n")
            
            if today_matches:
                # Agrupar por liga
                leagues = {}
                for match in today_matches:
                    league = match[0]
                    if league not in leagues:
                        leagues[league] = []
                    leagues[league].append(match)
                
                print(f"✓ {len(today_matches)} partidos encontrados en {len(leagues)} ligas:\n")
                
                for league, matches in leagues.items():
                    print(f"\n{league} ({len(matches)} partidos):")
                    print("-" * 80)
                    for match in matches:
                        hora = match[3].strftime('%H:%M')
                        print(f"  {hora} - {match[1]} vs {match[2]} [{match[4]}]")
            else:
                print("⚠️  No hay partidos programados para hoy en ninguna liga sincronizada\n")
            
            # Verificar próximos partidos por liga
            print(f"\n{'='*80}")
            print("PRÓXIMOS PARTIDOS POR LIGA")
            print(f"{'='*80}\n")
            
            for league_name in ['UEFA Champions League', 'CONMEBOL Libertadores', 
                               'Brasileirão Serie A', 'Liga Profesional Argentina']:
                query2 = text("""
                    SELECT 
                        home_team,
                        away_team,
                        fecha,
                        status
                    FROM matches
                    WHERE league_name LIKE :league_pattern
                    AND fecha > CURRENT_DATE
                    ORDER BY fecha
                    LIMIT 3
                """)
                
                result2 = await session.execute(query2, {
                    'league_pattern': f'%{league_name}%'
                })
                upcoming = result2.fetchall()
                
                if upcoming:
                    print(f"\n{league_name}:")
                    print("-" * 80)
                    for match in upcoming:
                        fecha = match[2].strftime('%Y-%m-%d %H:%M')
                        print(f"  {fecha} - {match[0]} vs {match[1]} [{match[3]}]")
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_today())
