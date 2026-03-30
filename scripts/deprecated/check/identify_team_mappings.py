#!/usr/bin/env python3
"""Identificar equipos que necesitan mapeo."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def identify_mappings():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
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
    
    print("="*80)
    print("EQUIPOS QUE NECESITAN MAPEO")
    print("="*80)
    
    async with db._get_session() as session:
        # Obtener equipos de partidos de hoy
        query_today = text("""
            SELECT DISTINCT home_team as team, league_name
            FROM matches
            WHERE fecha::date = '2026-03-10'
            UNION
            SELECT DISTINCT away_team as team, league_name
            FROM matches
            WHERE fecha::date = '2026-03-10'
            ORDER BY league_name, team
        """)
        result_today = await session.execute(query_today)
        teams_today = result_today.fetchall()
        
        print("\nEquipos en partidos de hoy:")
        print("-" * 80)
        
        mappings_needed = []
        
        for team, league in teams_today:
            # Buscar variaciones del nombre en datos históricos
            query_similar = text("""
                SELECT DISTINCT home_team, league_name, COUNT(*) as matches
                FROM matches
                WHERE (home_team LIKE :pattern OR away_team LIKE :pattern)
                AND status = 'FT'
                GROUP BY home_team, league_name
                ORDER BY matches DESC
                LIMIT 3
            """)
            
            # Extraer palabra clave del nombre (sin prefijos/sufijos)
            keywords = team.replace('CA ', '').replace(' BA', '').replace('FC ', '').replace(' CF', '')
            pattern = f'%{keywords}%'
            
            result_similar = await session.execute(query_similar, {'pattern': pattern})
            similar = result_similar.fetchall()
            
            print(f"\n{team} ({league}):")
            
            if similar:
                print("  Posibles variaciones en DB:")
                for sim_team, sim_league, count in similar:
                    if sim_team != team:  # Solo mostrar si es diferente
                        print(f"    - {sim_team} ({sim_league}): {count} partidos")
                        mappings_needed.append({
                            'new_name': team,
                            'canonical_name': sim_team,
                            'league': league
                        })
            else:
                print("  ✗ No se encontraron variaciones")
        
        # Resumen de mapeos necesarios
        print("\n" + "="*80)
        print("MAPEOS A CREAR")
        print("="*80)
        
        unique_mappings = {}
        for mapping in mappings_needed:
            key = mapping['new_name']
            if key not in unique_mappings:
                unique_mappings[key] = mapping
        
        for mapping in unique_mappings.values():
            print(f"\n'{mapping['new_name']}' → '{mapping['canonical_name']}'")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(identify_mappings())
