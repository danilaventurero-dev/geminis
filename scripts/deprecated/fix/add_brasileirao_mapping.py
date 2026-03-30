#!/usr/bin/env python3
"""
Agregar league_mapping para Brasileirão.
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
    print('AGREGAR LEAGUE_MAPPING PARA BRASILEIRÃO')
    print('='*80 + '\n')
    
    brasileirao_id = 'c1adc483-ea04-45de-ac84-1843e4cc61de'
    
    async with db._get_session() as session:
        # Verificar qué nombre canónico usa Serie A
        query = text("""
            SELECT DISTINCT canonical_league_name
            FROM league_mapping
            WHERE canonical_league_name LIKE '%Brasil%'
            OR canonical_league_name LIKE '%Serie A%'
        """)
        
        result = await session.execute(query)
        existing = result.fetchall()
        
        print("Nombres canónicos existentes para ligas brasileñas:")
        for name in existing:
            print(f"  - {name[0]}")
        print()
        
        # Usar "Brasileirão" como nombre canónico
        canonical_name = "Brasileirão"
        
        print(f"Agregando mapeo:")
        print(f"  League ID: {brasileirao_id}")
        print(f"  Nombre canónico: {canonical_name}")
        print(f"  Temporada: 2026")
        print()
        
        # Insertar mapeo
        insert_query = text("""
            INSERT INTO league_mapping (league_id, canonical_league_name, season, source)
            VALUES (:league_id, :canonical_name, :season, :source)
            ON CONFLICT (league_id) 
            DO UPDATE SET 
                canonical_league_name = EXCLUDED.canonical_league_name,
                season = EXCLUDED.season
        """)
        
        await session.execute(insert_query, {
            'league_id': brasileirao_id,
            'canonical_name': canonical_name,
            'season': 2026,
            'source': 'the_odds_api'
        })
        
        await session.commit()
        
        print("✓ Mapeo agregado\n")
        
        # Ahora necesitamos mapear las Serie A al mismo nombre canónico
        print("Actualizando Serie A para usar el mismo nombre canónico...\n")
        
        query2 = text("""
            SELECT league_id, canonical_league_name, season
            FROM league_mapping
            WHERE canonical_league_name LIKE '%Serie A%'
            OR league_id IN (
                '95b9efae-cdbf-57ba-ab34-fcd6e6ad6c77',
                'c36060c5-f2b9-5b74-9a58-9b14c8c6ebf9'
            )
        """)
        
        result2 = await session.execute(query2)
        serie_a_leagues = result2.fetchall()
        
        if serie_a_leagues:
            print("Serie A encontradas:")
            for league in serie_a_leagues:
                print(f"  {league[0]} - {league[1]} (Temporada {league[2]})")
            print()
            
            # Actualizar todas las Serie A brasileñas al mismo nombre canónico
            update_query = text("""
                UPDATE league_mapping
                SET canonical_league_name = :canonical_name
                WHERE league_id IN (
                    '95b9efae-cdbf-57ba-ab34-fcd6e6ad6c77',
                    'c36060c5-f2b9-5b74-9a58-9b14c8c6ebf9'
                )
            """)
            
            await session.execute(update_query, {'canonical_name': canonical_name})
            await session.commit()
            
            print(f"✓ Serie A actualizadas a '{canonical_name}'\n")
        
        # Verificar resultado final
        query3 = text("""
            SELECT league_id, canonical_league_name, season
            FROM league_mapping
            WHERE canonical_league_name = :canonical_name
            ORDER BY season
        """)
        
        result3 = await session.execute(query3, {'canonical_name': canonical_name})
        final_mappings = result3.fetchall()
        
        print(f"{'='*80}")
        print(f"MAPEOS FINALES PARA '{canonical_name}'")
        print(f"{'='*80}\n")
        
        for mapping in final_mappings:
            print(f"  {mapping[0]}")
            print(f"    Temporada: {mapping[2]}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(add_mapping())
