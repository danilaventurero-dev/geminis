#!/usr/bin/env python3
"""
Agregar columnas normalizadas a las tablas para matching consistente.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def add_normalized_columns():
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
    
    print('\n' + '='*80)
    print('AGREGAR COLUMNAS NORMALIZADAS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # 1. Agregar columnas a tabla matches
        print("1. Agregando columnas a tabla 'matches'...")
        
        try:
            await session.execute(text("""
                ALTER TABLE matches 
                ADD COLUMN IF NOT EXISTS home_team_normalized VARCHAR(255),
                ADD COLUMN IF NOT EXISTS away_team_normalized VARCHAR(255),
                ADD COLUMN IF NOT EXISTS league_name_normalized VARCHAR(255)
            """))
            await session.commit()
            print("   ✓ Columnas agregadas\n")
        except Exception as e:
            print(f"   ⚠️  {e}\n")
            await session.rollback()
        
        # 2. Actualizar valores normalizados en matches
        print("2. Actualizando valores normalizados en 'matches'...")
        
        query = text("SELECT id, home_team, away_team, league_name FROM matches")
        result = await session.execute(query)
        matches = result.fetchall()
        
        update_query = text("""
            UPDATE matches 
            SET home_team_normalized = :home_norm,
                away_team_normalized = :away_norm,
                league_name_normalized = :league_norm
            WHERE id = :match_id
        """)
        
        batch_size = 1000
        for i in range(0, len(matches), batch_size):
            batch = matches[i:i+batch_size]
            for match in batch:
                await session.execute(update_query, {
                    'match_id': match[0],
                    'home_norm': normalize_name(match[1]),
                    'away_norm': normalize_name(match[2]),
                    'league_norm': normalize_name(match[3])
                })
            await session.commit()
            print(f"   Procesados {min(i+batch_size, len(matches))}/{len(matches)} partidos")
        
        print("   ✓ Valores actualizados\n")
        
        # 3. Agregar columnas a tabla team_mapping
        print("3. Agregando columnas a tabla 'team_mapping'...")
        
        try:
            await session.execute(text("""
                ALTER TABLE team_mapping 
                ADD COLUMN IF NOT EXISTS team_name_normalized VARCHAR(255),
                ADD COLUMN IF NOT EXISTS canonical_team_name_normalized VARCHAR(255)
            """))
            await session.commit()
            print("   ✓ Columnas agregadas\n")
        except Exception as e:
            print(f"   ⚠️  {e}\n")
            await session.rollback()
        
        # 4. Actualizar valores normalizados en team_mapping
        print("4. Actualizando valores normalizados en 'team_mapping'...")
        
        query = text("SELECT id, team_name, canonical_team_name FROM team_mapping")
        result = await session.execute(query)
        mappings = result.fetchall()
        
        update_query = text("""
            UPDATE team_mapping 
            SET team_name_normalized = :team_norm,
                canonical_team_name_normalized = :canonical_norm
            WHERE id = :mapping_id
        """)
        
        for mapping in mappings:
            await session.execute(update_query, {
                'mapping_id': mapping[0],
                'team_norm': normalize_name(mapping[1]),
                'canonical_norm': normalize_name(mapping[2])
            })
        
        await session.commit()
        print(f"   ✓ {len(mappings)} mapeos actualizados\n")
        
        # 5. Agregar columnas a tabla league_mapping
        print("5. Agregando columnas a tabla 'league_mapping'...")
        
        try:
            await session.execute(text("""
                ALTER TABLE league_mapping 
                ADD COLUMN IF NOT EXISTS canonical_league_name_normalized VARCHAR(255)
            """))
            await session.commit()
            print("   ✓ Columnas agregadas\n")
        except Exception as e:
            print(f"   ⚠️  {e}\n")
            await session.rollback()
        
        # 6. Actualizar valores normalizados en league_mapping
        print("6. Actualizando valores normalizados en 'league_mapping'...")
        
        query = text("SELECT league_id, canonical_league_name FROM league_mapping")
        result = await session.execute(query)
        league_mappings = result.fetchall()
        
        update_query = text("""
            UPDATE league_mapping 
            SET canonical_league_name_normalized = :league_norm
            WHERE league_id = :league_id
        """)
        
        for mapping in league_mappings:
            await session.execute(update_query, {
                'league_id': mapping[0],
                'league_norm': normalize_name(mapping[1])
            })
        
        await session.commit()
        print(f"   ✓ {len(league_mappings)} mapeos de liga actualizados\n")
        
        # 7. Crear índices para búsquedas rápidas
        print("7. Creando índices...")
        
        try:
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_matches_home_team_normalized 
                ON matches(home_team_normalized)
            """))
            
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_matches_away_team_normalized 
                ON matches(away_team_normalized)
            """))
            
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_matches_league_name_normalized 
                ON matches(league_name_normalized)
            """))
            
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_team_mapping_team_name_normalized 
                ON team_mapping(team_name_normalized)
            """))
            
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_team_mapping_canonical_normalized 
                ON team_mapping(canonical_team_name_normalized)
            """))
            
            await session.commit()
            print("   ✓ Índices creados\n")
        except Exception as e:
            print(f"   ⚠️  {e}\n")
            await session.rollback()
        
        # 8. Mostrar ejemplos
        print(f"{'='*80}")
        print("EJEMPLOS DE NORMALIZACIÓN")
        print(f"{'='*80}\n")
        
        query = text("""
            SELECT home_team, home_team_normalized, away_team, away_team_normalized
            FROM matches
            WHERE home_team != home_team_normalized
            OR away_team != away_team_normalized
            LIMIT 10
        """)
        
        result = await session.execute(query)
        examples = result.fetchall()
        
        if examples:
            for ex in examples:
                if ex[0] != ex[1]:
                    print(f"  '{ex[0]}' → '{ex[1]}'")
                if ex[2] != ex[3]:
                    print(f"  '{ex[2]}' → '{ex[3]}'")
        else:
            print("  (Todos los nombres ya estaban normalizados)")
        
        print()
    
    await db.close()
    
    print(f"{'='*80}")
    print("✓ NORMALIZACIÓN COMPLETADA")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(add_normalized_columns())
