#!/usr/bin/env python3
"""
Agregar mapeo para Atletico Mineiro.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def add_mapping():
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
    print('AGREGAR MAPEO PARA ATLETICO MINEIRO')
    print('='*80 + '\n')
    
    odds_name = 'Atletico Mineiro'
    canonical_name = 'Atletico-MG'
    
    async with db._get_session() as session:
        # Verificar que el nombre canónico existe
        query = text("""
            SELECT COUNT(*)
            FROM matches
            WHERE (home_team = :team OR away_team = :team)
            AND status = 'FT'
        """)
        
        result = await session.execute(query, {'team': canonical_name})
        count = result.scalar()
        
        print(f"Verificando '{canonical_name}': {count} partidos históricos")
        
        if count > 0:
            # Insertar mapeo
            insert_query = text("""
                INSERT INTO team_mapping (team_name, canonical_team_name)
                VALUES (:team_name, :canonical_name)
                ON CONFLICT (team_name) 
                DO UPDATE SET canonical_team_name = EXCLUDED.canonical_team_name
            """)
            
            await session.execute(insert_query, {
                'team_name': odds_name,
                'canonical_name': canonical_name
            })
            
            await session.commit()
            
            print(f"✓ Mapeo agregado: '{odds_name}' → '{canonical_name}'\n")
        else:
            print(f"❌ Nombre canónico no encontrado\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(add_mapping())
