#!/usr/bin/env python3
"""
Investigar equipos restantes sin xG.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def investigate():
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
    print('INVESTIGAR EQUIPOS RESTANTES')
    print('='*80 + '\n')
    
    teams = [
        'Mirassol',
        'Santos',
        'Deportes Tolima',
        "O'Higgins",
        'Atlético Tucuman',
        'Aldosivi Mar del Plata'
    ]
    
    async with db._get_session() as session:
        for team in teams:
            print(f"\n{'='*80}")
            print(f"EQUIPO: {team}")
            print(f"{'='*80}\n")
            
            # Buscar variaciones del nombre
            query = text("""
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
            """)
            
            # Buscar con diferentes patrones
            patterns = [
                f'%{team}%',
                f'{team.split()[0]}%' if ' ' in team else f'%{team}%'
            ]
            
            found_any = False
            for pattern in patterns:
                result = await session.execute(query, {'pattern': pattern})
                variations = result.fetchall()
                
                if variations:
                    found_any = True
                    print(f"Patrón '{pattern}':")
                    for var in variations:
                        print(f"  - '{var[0]}': {var[1]} partidos")
            
            if not found_any:
                print(f"  ❌ No se encontraron variaciones del nombre")
            
            # Buscar en team_mapping
            mapping_query = text("""
                SELECT team_name, canonical_team_name
                FROM team_mapping
                WHERE team_name ILIKE :pattern
                OR canonical_team_name ILIKE :pattern
            """)
            
            result = await session.execute(mapping_query, {'pattern': f'%{team}%'})
            mappings = result.fetchall()
            
            if mappings:
                print(f"\n  Mapeos existentes:")
                for mapping in mappings:
                    print(f"    '{mapping[0]}' → '{mapping[1]}'")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(investigate())
