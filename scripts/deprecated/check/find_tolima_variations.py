#!/usr/bin/env python3
"""
Buscar todas las variaciones de Tolima.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find():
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
    
    print('\nBuscando variaciones de Tolima...\n')
    
    async with db._get_session() as session:
        # Buscar con diferentes patrones
        patterns = [
            '%tolima%',
            'tolima',
            'deportes tolima',
            'cd tolima',
            'club tolima'
        ]
        
        for pattern in patterns:
            print(f"Patrón: '{pattern}'")
            
            query = text("""
                SELECT DISTINCT home_team, home_team_normalized, COUNT(*) as count
                FROM matches
                WHERE home_team ILIKE :pattern
                AND status = 'FT'
                GROUP BY home_team, home_team_normalized
                
                UNION
                
                SELECT DISTINCT away_team, away_team_normalized, COUNT(*) as count
                FROM matches
                WHERE away_team ILIKE :pattern
                AND status = 'FT'
                GROUP BY away_team, away_team_normalized
                
                ORDER BY count DESC
            """)
            
            result = await session.execute(query, {'pattern': pattern})
            teams = result.fetchall()
            
            if teams:
                for team in teams:
                    print(f"  ✓ '{team[0]}' (normalizado: '{team[1]}'): {team[2]} partidos")
            else:
                print(f"  ✗ No encontrado")
            
            print()
        
        # Buscar equipos colombianos
        print("="*80)
        print("Buscar equipos que puedan ser colombianos:")
        print("="*80 + "\n")
        
        colombian_patterns = [
            '%america%cali%',
            '%millonarios%',
            '%nacional%',
            '%junior%',
            '%santa%fe%',
            '%medellin%',
            '%cali%',
            '%bogota%'
        ]
        
        for pattern in colombian_patterns:
            query2 = text("""
                SELECT DISTINCT home_team, COUNT(*) as count
                FROM matches
                WHERE home_team ILIKE :pattern
                AND status = 'FT'
                GROUP BY home_team
                
                UNION
                
                SELECT DISTINCT away_team, COUNT(*) as count
                FROM matches
                WHERE away_team ILIKE :pattern
                AND status = 'FT'
                GROUP BY away_team
                
                ORDER BY count DESC
                LIMIT 3
            """)
            
            result = await session.execute(query2, {'pattern': pattern})
            teams = result.fetchall()
            
            if teams:
                print(f"Patrón '{pattern}':")
                for team in teams:
                    print(f"  - {team[0]}: {team[1]} partidos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(find())
