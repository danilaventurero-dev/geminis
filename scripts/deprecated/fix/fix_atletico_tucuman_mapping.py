#!/usr/bin/env python3
"""
Corregir mapeo de Atlético Tucuman (con acento → sin acento).
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def fix_mapping():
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
    print('CORREGIR MAPEO DE ATLÉTICO TUCUMAN')
    print('='*80 + '\n')
    
    odds_name = 'Atlético Tucuman'  # Con acento (The Odds API)
    canonical_name = 'Atletico Tucuman'  # Sin acento (DB)
    
    async with db._get_session() as session:
        # Verificar datos históricos
        query = text("""
            SELECT COUNT(*)
            FROM matches
            WHERE (home_team = :team OR away_team = :team)
            AND status = 'FT'
        """)
        
        result = await session.execute(query, {'team': canonical_name})
        count = result.scalar()
        
        print(f"Verificando '{canonical_name}': {count} partidos históricos")
        
        # Actualizar mapeo
        update_query = text("""
            INSERT INTO team_mapping (team_name, canonical_team_name)
            VALUES (:team_name, :canonical_name)
            ON CONFLICT (team_name) 
            DO UPDATE SET canonical_team_name = EXCLUDED.canonical_team_name
        """)
        
        await session.execute(update_query, {
            'team_name': odds_name,
            'canonical_name': canonical_name
        })
        
        await session.commit()
        
        print(f"✓ Mapeo corregido: '{odds_name}' → '{canonical_name}'\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(fix_mapping())
