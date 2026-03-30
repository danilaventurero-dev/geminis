#!/usr/bin/env python3
"""
Buscar todas las variaciones de Aldosivi.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.name_normalizer import normalize_name
    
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
    
    print('\nBuscando variaciones de Aldosivi...\n')
    
    # Patrones a buscar
    patterns = [
        '%aldosivi%',
        'aldosivi',
        'ca aldosivi',
        'club atletico aldosivi',
        'club atlético aldosivi'
    ]
    
    async with db._get_session() as session:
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
        
        # Buscar equipos argentinos que puedan ser Aldosivi
        print("="*80)
        print("Todos los equipos argentinos en DB:")
        print("="*80 + "\n")
        
        query2 = text("""
            SELECT DISTINCT home_team, COUNT(*) as count
            FROM matches
            WHERE league_name ILIKE '%argentina%'
            AND status = 'FT'
            GROUP BY home_team
            ORDER BY home_team
        """)
        
        result = await session.execute(query2)
        teams = result.fetchall()
        
        for team in teams:
            print(f"  - {team[0]}: {team[1]} partidos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(find())
