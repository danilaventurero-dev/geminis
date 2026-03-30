#!/usr/bin/env python3
"""
Debuggear por qué los equipos brasileños no calculan xG.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def debug_brazilian():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('DEBUG: EQUIPOS BRASILEÑOS')
    print('='*80 + '\n')
    
    # Equipos brasileños con problemas
    teams = ['Flamengo', 'Corinthians', 'Internacional', 'Bahia', 'Cruzeiro']
    
    async with db._get_session() as session:
        for team in teams:
            print(f"{'='*80}")
            print(f"EQUIPO: {team}")
            print(f"{'='*80}\n")
            
            # 1. Ver en qué ligas tiene partidos históricos
            query = text("""
                SELECT 
                    league_name,
                    league_id,
                    COUNT(*) as match_count
                FROM matches
                WHERE (home_team = :team OR away_team = :team)
                AND status = 'FT'
                AND home_goals IS NOT NULL
                GROUP BY league_name, league_id
                ORDER BY match_count DESC
            """)
            
            result = await session.execute(query, {'team': team})
            historical_leagues = result.fetchall()
            
            print("Ligas con datos históricos:")
            for league in historical_leagues:
                print(f"  {league[0]} (ID: {league[1]}): {league[2]} partidos")
            print()
            
            # 2. Ver partido de hoy
            query2 = text("""
                SELECT 
                    league_name,
                    league_id,
                    home_team,
                    away_team
                FROM matches
                WHERE (home_team = :team OR away_team = :team)
                AND status = 'NS'
                AND fecha >= CURRENT_DATE
                LIMIT 1
            """)
            
            result2 = await session.execute(query2, {'team': team})
            today_match = result2.fetchone()
            
            if today_match:
                print("Partido de hoy:")
                print(f"  Liga: {today_match[0]} (ID: {today_match[1]})")
                print(f"  {today_match[2]} vs {today_match[3]}")
                print()
                
                # 3. Verificar league_mapping para la liga de hoy
                query3 = text("""
                    SELECT league_id, canonical_league_name, season
                    FROM league_mapping
                    WHERE league_id = :league_id
                """)
                
                result3 = await session.execute(query3, {'league_id': str(today_match[1])})
                today_mapping = result3.fetchone()
                
                if today_mapping:
                    print("League mapping del partido de hoy:")
                    print(f"  League ID: {today_mapping[0]}")
                    print(f"  Nombre canónico: {today_mapping[1]}")
                    print(f"  Temporada: {today_mapping[2]}")
                    print()
                    
                    # 4. Ver todas las ligas con ese nombre canónico
                    query4 = text("""
                        SELECT league_id, canonical_league_name, season
                        FROM league_mapping
                        WHERE canonical_league_name = :canonical_name
                        ORDER BY season
                    """)
                    
                    result4 = await session.execute(query4, {'canonical_name': today_mapping[1]})
                    related_mappings = result4.fetchall()
                    
                    print(f"Todas las ligas con nombre canónico '{today_mapping[1]}':")
                    for rm in related_mappings:
                        print(f"  {rm[0]} - Temporada {rm[2]}")
                    print()
                    
                    # 5. Verificar si los datos históricos están en esas ligas
                    historical_league_ids = [str(hl[1]) for hl in historical_leagues]
                    related_league_ids = [rm[0] for rm in related_mappings]
                    
                    print("Análisis de coincidencia:")
                    print(f"  League IDs históricos: {historical_league_ids}")
                    print(f"  League IDs relacionados: {related_league_ids}")
                    
                    match_found = any(lid in related_league_ids for lid in historical_league_ids)
                    
                    if match_found:
                        print(f"  ✓ HAY coincidencia - El modelo DEBERÍA encontrar datos")
                    else:
                        print(f"  ❌ NO hay coincidencia - El modelo NO encontrará datos")
                        print(f"\n  PROBLEMA: Los datos históricos están en '{historical_leagues[0][0]}'")
                        print(f"            pero el partido de hoy es en '{today_match[0]}'")
                        print(f"            y no están mapeadas al mismo nombre canónico")
                    
                    print()
                else:
                    print(f"❌ No hay league_mapping para la liga del partido de hoy")
                    print()
            
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(debug_brazilian())
