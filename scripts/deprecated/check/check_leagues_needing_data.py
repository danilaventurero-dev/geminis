#!/usr/bin/env python3
"""
Identificar qué ligas necesitan más datos históricos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_leagues():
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
    print('ANÁLISIS DE LIGAS - DATOS HISTÓRICOS')
    print('='*80 + '\n')
    
    # Equipos con problemas
    teams_with_issues = [
        'Aldosivi Mar del Plata', 'Argentinos Juniors', 'Atletico Mineiro',
        'Atlético Tucuman', 'Deportes Tolima', 'Gimnasia La Plata',
        'Independiente Rivadavia', 'Mirassol', "O'Higgins", 'Coritiba',
        'Vitoria', 'Santos', 'Banfield', 'Barracas Central', 'Rosario Central',
        'Bahia', 'Cruzeiro', 'Corinthians', 'Internacional', 'Flamengo'
    ]
    
    async with db._get_session() as session:
        # Ver en qué ligas están estos equipos
        print("EQUIPOS CON PROBLEMAS Y SUS LIGAS:\n")
        
        leagues_needed = {}
        
        for team in teams_with_issues:
            query = text("""
                SELECT DISTINCT league_name, COUNT(*) as match_count
                FROM matches
                WHERE (home_team = :team OR away_team = :team)
                AND status = 'FT'
                AND home_goals IS NOT NULL
                GROUP BY league_name
                ORDER BY match_count DESC
            """)
            
            result = await session.execute(query, {'team': team})
            leagues = result.fetchall()
            
            if leagues:
                print(f"{team}:")
                for league in leagues:
                    print(f"  - {league[0]}: {league[1]} partidos")
                    
                    if league[0] not in leagues_needed:
                        leagues_needed[league[0]] = {
                            'teams': [],
                            'total_matches': 0
                        }
                    leagues_needed[league[0]]['teams'].append(team)
                    leagues_needed[league[0]]['total_matches'] += league[1]
            else:
                print(f"{team}: ❌ Sin datos en ninguna liga")
                
                # Buscar en qué liga debería estar (partidos NS)
                query2 = text("""
                    SELECT DISTINCT league_name
                    FROM matches
                    WHERE (home_team = :team OR away_team = :team)
                    AND status = 'NS'
                    LIMIT 1
                """)
                
                result2 = await session.execute(query2, {'team': team})
                future_league = result2.fetchone()
                
                if future_league:
                    print(f"  → Debería estar en: {future_league[0]}")
                    
                    if future_league[0] not in leagues_needed:
                        leagues_needed[future_league[0]] = {
                            'teams': [],
                            'total_matches': 0
                        }
                    leagues_needed[future_league[0]]['teams'].append(team)
            
            print()
        
        # Resumen por liga
        print(f"{'='*80}")
        print("RESUMEN POR LIGA")
        print(f"{'='*80}\n")
        
        for league, data in sorted(leagues_needed.items()):
            print(f"{league}:")
            print(f"  Equipos con problemas: {len(data['teams'])}")
            print(f"  Total partidos históricos: {data['total_matches']}")
            print(f"  Equipos: {', '.join(data['teams'][:5])}")
            if len(data['teams']) > 5:
                print(f"           ... y {len(data['teams']) - 5} más")
            print()
        
        # Ver todas las ligas en la DB
        print(f"{'='*80}")
        print("TODAS LAS LIGAS EN LA BASE DE DATOS")
        print(f"{'='*80}\n")
        
        query3 = text("""
            SELECT 
                league_name,
                COUNT(*) as total_matches,
                COUNT(DISTINCT home_team) + COUNT(DISTINCT away_team) as total_teams,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            WHERE status = 'FT'
            AND home_goals IS NOT NULL
            GROUP BY league_name
            ORDER BY total_matches DESC
        """)
        
        result3 = await session.execute(query3)
        all_leagues = result3.fetchall()
        
        for league in all_leagues:
            print(f"{league[0]}:")
            print(f"  Partidos: {league[1]}")
            print(f"  Equipos únicos: ~{league[2] // 2}")
            print(f"  Período: {league[3].strftime('%Y-%m-%d')} a {league[4].strftime('%Y-%m-%d')}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_leagues())
