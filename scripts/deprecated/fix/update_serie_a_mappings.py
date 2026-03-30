#!/usr/bin/env python3
"""
Actualizar Serie A brasileñas para usar el mismo nombre canónico que Brasileirão.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def update_mappings():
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
    print('ACTUALIZAR SERIE A BRASILEÑAS')
    print('='*80 + '\n')
    
    serie_a_ids = [
        '95b9efae-cdbf-57ba-ab34-fcd6e6ad6c77',
        'c36060c5-f2b9-5b74-9a58-9b14c8c6ebf9'
    ]
    
    canonical_name = "Brasileirão"
    
    async with db._get_session() as session:
        # Ver estado actual
        query = text("""
            SELECT league_id, canonical_league_name, season
            FROM league_mapping
            WHERE league_id = ANY(:ids)
        """)
        
        result = await session.execute(query, {'ids': serie_a_ids})
        current = result.fetchall()
        
        print("Estado actual:")
        for row in current:
            print(f"  {row[0]}")
            print(f"    Nombre canónico: {row[1]}")
            print(f"    Temporada: {row[2]}")
            print()
        
        # Actualizar
        print(f"Actualizando a nombre canónico: '{canonical_name}'...\n")
        
        for league_id in serie_a_ids:
            update_query = text("""
                UPDATE league_mapping
                SET canonical_league_name = :canonical_name
                WHERE league_id = :league_id
            """)
            
            await session.execute(update_query, {
                'canonical_name': canonical_name,
                'league_id': league_id
            })
        
        await session.commit()
        
        print("✓ Actualizado\n")
        
        # Verificar
        result2 = await session.execute(query, {'ids': serie_a_ids})
        updated = result2.fetchall()
        
        print("Estado final:")
        for row in updated:
            print(f"  {row[0]}")
            print(f"    Nombre canónico: {row[1]}")
            print(f"    Temporada: {row[2]}")
            print()
        
        # Ver todos los mapeos de Brasileirão
        query3 = text("""
            SELECT league_id, season, source
            FROM league_mapping
            WHERE canonical_league_name = :canonical_name
            ORDER BY season
        """)
        
        result3 = await session.execute(query3, {'canonical_name': canonical_name})
        all_mappings = result3.fetchall()
        
        print(f"{'='*80}")
        print(f"TODOS LOS MAPEOS DE '{canonical_name}'")
        print(f"{'='*80}\n")
        
        for mapping in all_mappings:
            print(f"  Temporada {mapping[1]}: {mapping[0]} ({mapping[2]})")
        print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(update_mappings())
