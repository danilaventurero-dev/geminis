#!/usr/bin/env python3
"""
Agregar mapeos de nombres de equipos argentinos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def add_mappings():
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
    print('AGREGAR MAPEOS DE EQUIPOS ARGENTINOS')
    print('='*80 + '\n')
    
    # Mapeos a agregar
    mappings = [
        # The Odds API → API-Football (nombre canónico)
        ('Argentinos Juniors', 'Argentinos JRS'),
        ('Atlético Tucuman', 'Atletico Tucuman'),
        ('Gimnasia La Plata', 'Gimnasia L.P.'),
        ('Independiente Rivadavia', 'Independ. Rivadavia'),
    ]
    
    async with db._get_session() as session:
        for odds_name, canonical_name in mappings:
            print(f"Agregando: '{odds_name}' → '{canonical_name}'")
            
            # Verificar que el nombre canónico existe en matches
            check_query = text("""
                SELECT COUNT(*)
                FROM matches
                WHERE (home_team = :team OR away_team = :team)
                AND status = 'FT'
            """)
            
            result = await session.execute(check_query, {'team': canonical_name})
            count = result.scalar()
            
            if count > 0:
                print(f"  ✓ Nombre canónico verificado: {count} partidos históricos")
                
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
                
                print(f"  ✓ Mapeo agregado\n")
            else:
                print(f"  ⚠️  Nombre canónico no encontrado en DB\n")
        
        await session.commit()
    
    print(f"{'='*80}")
    print("✓ MAPEOS AGREGADOS")
    print(f"{'='*80}\n")
    
    # Verificar mapeos
    async with db._get_session() as session:
        query = text("""
            SELECT team_name, canonical_team_name
            FROM team_mapping
            WHERE team_name IN ('Argentinos Juniors', 'Atlético Tucuman', 
                               'Gimnasia La Plata', 'Independiente Rivadavia')
        """)
        
        result = await session.execute(query)
        mappings_db = result.fetchall()
        
        print("Mapeos en DB:")
        for mapping in mappings_db:
            print(f"  {mapping[0]} → {mapping[1]}")
        print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(add_mappings())
