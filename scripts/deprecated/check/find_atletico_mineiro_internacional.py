#!/usr/bin/env python3
"""
Buscar Atletico Mineiro e Internacional con nombres similares.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find_teams():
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
    print('BUSCAR ATLETICO MINEIRO E INTERNACIONAL')
    print('='*80 + '\n')
    
    teams_to_find = [
        ('Atletico Mineiro', ['%Atletico%', '%Mineiro%', '%Atl%Mineiro%']),
        ('Internacional', ['%Internacional%', '%Inter%'])
    ]
    
    async with db._get_session() as session:
        for team_name, patterns in teams_to_find:
            print(f"{'='*80}")
            print(f"BUSCANDO: {team_name}")
            print(f"{'='*80}\n")
            
            found_teams = set()
            
            for pattern in patterns:
                query = text("""
                    SELECT DISTINCT home_team
                    FROM matches
                    WHERE home_team ILIKE :pattern
                    AND status = 'FT'
                    AND home_goals IS NOT NULL
                    
                    UNION
                    
                    SELECT DISTINCT away_team
                    FROM matches
                    WHERE away_team ILIKE :pattern
                    AND status = 'FT'
                    AND home_goals IS NOT NULL
                """)
                
                result = await session.execute(query, {'pattern': pattern})
                teams = result.fetchall()
                
                for team in teams:
                    found_teams.add(team[0])
            
            if found_teams:
                print(f"Equipos encontrados con nombres similares:\n")
                
                for found_team in sorted(found_teams):
                    # Contar partidos
                    count_query = text("""
                        SELECT 
                            COUNT(*) as total,
                            COUNT(DISTINCT league_name) as leagues
                        FROM matches
                        WHERE (home_team = :team OR away_team = :team)
                        AND status = 'FT'
                        AND home_goals IS NOT NULL
                    """)
                    
                    count_result = await session.execute(count_query, {'team': found_team})
                    counts = count_result.fetchone()
                    
                    # Ver ligas
                    league_query = text("""
                        SELECT DISTINCT league_name, COUNT(*) as match_count
                        FROM matches
                        WHERE (home_team = :team OR away_team = :team)
                        AND status = 'FT'
                        AND home_goals IS NOT NULL
                        GROUP BY league_name
                        ORDER BY match_count DESC
                    """)
                    
                    league_result = await session.execute(league_query, {'team': found_team})
                    leagues = league_result.fetchall()
                    
                    print(f"  {found_team}:")
                    print(f"    Total partidos: {counts[0]}")
                    print(f"    Ligas: {counts[1]}")
                    for league in leagues:
                        print(f"      - {league[0]}: {league[1]} partidos")
                    print()
            else:
                print(f"❌ No se encontraron equipos similares\n")
            
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(find_teams())
