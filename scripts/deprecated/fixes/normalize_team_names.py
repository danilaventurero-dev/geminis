#!/usr/bin/env python3
"""
Normalizar nombres de equipos en la base de datos.
Actualiza nombres inconsistentes al nombre canónico de API-Football.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def normalize_team_names():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print(f"\n{'='*80}")
    print("NORMALIZANDO NOMBRES DE EQUIPOS")
    print(f"{'='*80}\n")
    
    # Mapeo de nombres antiguos -> nombres canónicos (API-Football)
    name_mappings = {
        'FC St. Pauli 1910': 'FC St. Pauli',
        'Torino FC': 'Torino',
        'Parma Calcio 1913': 'Parma'
    }
    
    total_updated = 0
    
    async with db._get_session() as session:
        for old_name, new_name in name_mappings.items():
            print(f"Normalizando: '{old_name}' -> '{new_name}'")
            
            # Contar partidos afectados
            count_query = text("""
                SELECT COUNT(*) 
                FROM matches 
                WHERE home_team = :old_name OR away_team = :old_name
            """)
            result = await session.execute(count_query, {'old_name': old_name})
            count = result.scalar()
            
            if count == 0:
                print(f"  ⏭️  No hay partidos con este nombre\n")
                continue
            
            print(f"  📊 {count} partidos encontrados")
            
            # Actualizar home_team
            update_home = text("""
                UPDATE matches 
                SET home_team = :new_name 
                WHERE home_team = :old_name
            """)
            result_home = await session.execute(update_home, {
                'new_name': new_name,
                'old_name': old_name
            })
            
            # Actualizar away_team
            update_away = text("""
                UPDATE matches 
                SET away_team = :new_name 
                WHERE away_team = :old_name
            """)
            result_away = await session.execute(update_away, {
                'new_name': new_name,
                'old_name': old_name
            })
            
            updated = result_home.rowcount + result_away.rowcount
            total_updated += updated
            
            print(f"  ✓ {updated} registros actualizados\n")
        
        await session.commit()
    
    await db.close()
    
    print(f"{'='*80}")
    print(f"RESUMEN")
    print(f"{'='*80}")
    print(f"Total registros actualizados: {total_updated}")
    print(f"{'='*80}\n")
    
    if total_updated > 0:
        print("✅ Normalización completada")
        print("Ahora el modelo xG podrá encontrar los partidos históricos correctamente.\n")

if __name__ == "__main__":
    asyncio.run(normalize_team_names())
