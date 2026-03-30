#!/usr/bin/env python3
"""
Verificar Atletico Tucuman con y sin acento.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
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
    print('VERIFICAR ATLETICO TUCUMAN')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Buscar con acento
        query = text("""
            SELECT COUNT(*)
            FROM matches
            WHERE (home_team = :team OR away_team = :team)
            AND status = 'FT'
        """)
        
        result = await session.execute(query, {'team': 'Atlético Tucuman'})
        count_con_acento = result.scalar()
        
        result = await session.execute(query, {'team': 'Atletico Tucuman'})
        count_sin_acento = result.scalar()
        
        print(f"'Atlético Tucuman' (con acento): {count_con_acento} partidos")
        print(f"'Atletico Tucuman' (sin acento): {count_sin_acento} partidos")
        
        # Buscar todas las variaciones
        query2 = text("""
            SELECT DISTINCT home_team
            FROM matches
            WHERE home_team LIKE '%Tucuman%'
            
            UNION
            
            SELECT DISTINCT away_team
            FROM matches
            WHERE away_team LIKE '%Tucuman%'
        """)
        
        result = await session.execute(query2)
        variations = result.fetchall()
        
        print(f"\nTodas las variaciones con 'Tucuman':")
        for var in variations:
            # Contar partidos
            result = await session.execute(query, {'team': var[0]})
            count = result.scalar()
            print(f"  - '{var[0]}': {count} partidos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
