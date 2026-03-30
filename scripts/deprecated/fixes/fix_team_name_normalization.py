#!/usr/bin/env python3
"""
Arreglar normalización de nombres en team_external_mappings.

Problema: Los team_name_normalized no están usando normalize_name() correctamente.
Ejemplo: 'ESTUDIANTES L.P.' debería ser 'ESTUDIANTESLP' pero está como 'ESTUDIANTES L.P.'

Solución: Re-normalizar todos los team_name_normalized usando normalize_name().
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.name_normalizer import normalize_name
from sqlalchemy import text

load_dotenv()

async def fix_normalization():
    db = DatabaseManager(DatabaseManager(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print("="*80)
    print("ARREGLANDO NORMALIZACION DE NOMBRES EN TEAM MAPPINGS")
    print("="*80)
    print()
    
    async with db._get_session() as session:
        # 1. Obtener todos los team mappings
        result = await session.execute(text("""
            SELECT internal_team_id, team_name, team_name_normalized, source, season
            FROM team_external_mappings
            ORDER BY team_name
        """))
        
        mappings = result.fetchall()
        print(f"Total mappings: {len(mappings)}")
        print()
        
        # 2. Verificar cuántos tienen normalización incorrecta
        incorrect = 0
        updates = []
        
        for mapping in mappings:
            team_id, team_name, current_normalized, source, season = mapping
            correct_normalized = normalize_name(team_name)
            
            if current_normalized != correct_normalized:
                incorrect += 1
                updates.append({
                    'team_id': team_id,
                    'source': source,
                    'season': season,
                    'team_name': team_name,
                    'current': current_normalized,
                    'correct': correct_normalized
                })
                
                if incorrect <= 10:  # Mostrar primeros 10
                    print(f"[!] '{team_name}':")
                    print(f"    Actual: '{current_normalized}'")
                    print(f"    Correcto: '{correct_normalized}'")
        
        print()
        print(f"Mappings con normalizacion incorrecta: {incorrect}")
        print()
        
        if incorrect == 0:
            print("[OK] Todos los mappings tienen normalizacion correcta")
            await db.close()
            return
        
        # 3. Actualizar todos los mappings incorrectos
        print(f"Actualizando {len(updates)} mappings...")
        
        for i, update in enumerate(updates):
            await session.execute(text("""
                UPDATE team_external_mappings
                SET team_name_normalized = :correct_normalized
                WHERE internal_team_id = :team_id
                AND source = :source
                AND season = :season
            """), {
                'correct_normalized': update['correct'],
                'team_id': update['team_id'],
                'source': update['source'],
                'season': update['season']
            })
            
            if (i + 1) % 100 == 0:
                print(f"  Actualizados {i + 1}/{len(updates)}...")
        
        await session.commit()
        
        print(f"[OK] {len(updates)} mappings actualizados")
        print()
        
        # 4. Verificar resultado
        verify_result = await session.execute(text("""
            SELECT COUNT(*) 
            FROM team_external_mappings tem
            WHERE tem.team_name_normalized != (
                SELECT UPPER(REGEXP_REPLACE(REGEXP_REPLACE(tem.team_name, '[^a-zA-Z0-9 ]', '', 'g'), ' ', '', 'g'))
            )
        """))
        
        remaining = verify_result.scalar()
        
        if remaining == 0:
            print("[OK] Todos los mappings ahora tienen normalizacion correcta")
        else:
            print(f"[!] Aun quedan {remaining} mappings con normalizacion incorrecta")
    
    await db.close()
    
    print()
    print("="*80)
    print("PROCESO COMPLETADO")
    print("="*80)

if __name__ == '__main__':
    asyncio.run(fix_normalization())
