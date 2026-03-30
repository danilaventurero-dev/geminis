#!/usr/bin/env python3
"""
Insertar league_mappings para Serie A brasileñas.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def insert_mappings():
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
    print('INSERTAR LEAGUE_MAPPINGS PARA SERIE A BRASILEÑAS')
    print('='*80 + '\n')
    
    # Mapeos a insertar
    mappings = [
        ('95b9efae-cdbf-57ba-ab34-fcd6e6ad6c77', 'Brasileirão', 2024, 'api_football'),
        ('c36060c5-f2b9-5b74-9a58-9b14c8c6ebf9', 'Brasileirão', 2025, 'api_football'),
    ]
    
    async with db._get_session() as session:
        for league_id, canonical_name, season, source in mappings:
            print(f"Insertando: {league_id}")
            print(f"  Nombre canónico: {canonical_name}")
            print(f"  Temporada: {season}")
            print(f"  Source: {source}")
            
            query = text("""
                INSERT INTO league_mapping (league_id, canonical_league_name, season, source)
                VALUES (:league_id, :canonical_name, :season, :source)
                ON CONFLICT (league_id) 
                DO UPDATE SET 
                    canonical_league_name = EXCLUDED.canonical_league_name,
                    season = EXCLUDED.season,
                    source = EXCLUDED.source
            """)
            
            await session.execute(query, {
                'league_id': league_id,
                'canonical_name': canonical_name,
                'season': season,
                'source': source
            })
            
            print("  ✓ Insertado\n")
        
        await session.commit()
        
        # Verificar todos los mapeos de Brasileirão
        query2 = text("""
            SELECT league_id, canonical_league_name, season, source
            FROM league_mapping
            WHERE canonical_league_name = 'Brasileirão'
            ORDER BY season
        """)
        
        result = await session.execute(query2)
        all_mappings = result.fetchall()
        
        print(f"{'='*80}")
        print("TODOS LOS MAPEOS DE 'Brasileirão'")
        print(f"{'='*80}\n")
        
        for mapping in all_mappings:
            print(f"  Temporada {mapping[2]}: {mapping[0]}")
            print(f"    Source: {mapping[3]}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(insert_mappings())
