"""
Consolidar los 4 equipos restantes que no fueron detectados.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    # Equipos a consolidar (short_name → long_name)
    teams_to_consolidate = [
        ('Sassuolo', 'US Sassuolo Calcio'),
        ('Werder Bremen', 'SV Werder Bremen'),
        ('FSV Mainz 05', '1. FSV Mainz 05'),
        ('Lazio', 'SS Lazio'),
    ]
    
    print("=" * 80)
    print("CONSOLIDACIÓN DE EQUIPOS RESTANTES")
    print("=" * 80 + "\n")
    
    async with db._get_session() as session:
        duplicates = []
        
        for short_name, long_name in teams_to_consolidate:
            # Buscar team_ids
            query = text("""
                SELECT internal_team_id, team_name,
                       (SELECT COUNT(DISTINCT m.id)
                        FROM matches m
                        WHERE (m.home_team_id = tem.internal_team_id 
                               OR m.away_team_id = tem.internal_team_id)
                        AND m.status = 'FT'
                        AND m.home_goals IS NOT NULL) as match_count
                FROM team_external_mappings tem
                WHERE tem.team_name = :team_name
                AND tem.source = 'api_football'
                LIMIT 1
            """)
            
            # Obtener short team
            result = await session.execute(query, {'team_name': short_name})
            short_row = result.fetchone()
            
            # Obtener long team
            result = await session.execute(query, {'team_name': long_name})
            long_row = result.fetchone()
            
            if short_row and long_row:
                duplicates.append({
                    'short_tid': short_row[0],
                    'short_name': short_row[1],
                    'short_count': short_row[2],
                    'long_tid': long_row[0],
                    'long_name': long_row[1],
                    'long_count': long_row[2]
                })
                print(f"✓ Encontrado: '{short_name}' ({short_row[2]}p) → '{long_name}' ({long_row[2]}p)")
            else:
                print(f"✗ No encontrado: '{short_name}' → '{long_name}'")
        
        if not duplicates:
            print("\n❌ No se encontraron equipos para consolidar\n")
            await db.close()
            return
        
        print(f"\n{'='*80}")
        print(f"Se consolidarán {len(duplicates)} equipos")
        print(f"{'='*80}\n")
        
        response = input("¿Proceder? (yes/no): ")
        if response.lower() not in ['yes', 'y', 'si', 's']:
            print("\n❌ Cancelado\n")
            await db.close()
            return
        
        print("\n" + "=" * 80)
        print("EJECUTANDO CONSOLIDACIÓN")
        print("=" * 80 + "\n")
        
        total_matches = 0
        total_mappings = 0
        
        for dup in duplicates:
            print(f"Consolidando '{dup['short_name']}' → '{dup['long_name']}'...")
            
            # Actualizar matches.home_team_id
            update_home = text("""
                UPDATE matches
                SET home_team_id = :new_tid
                WHERE home_team_id = :old_tid
            """)
            result = await session.execute(update_home, {
                'new_tid': dup['long_tid'],
                'old_tid': dup['short_tid']
            })
            home_updated = result.rowcount
            
            # Actualizar matches.away_team_id
            update_away = text("""
                UPDATE matches
                SET away_team_id = :new_tid
                WHERE away_team_id = :old_tid
            """)
            result = await session.execute(update_away, {
                'new_tid': dup['long_tid'],
                'old_tid': dup['short_tid']
            })
            away_updated = result.rowcount
            
            # Eliminar mappings duplicados
            delete_mappings = text("""
                DELETE FROM team_external_mappings
                WHERE internal_team_id = :old_tid
            """)
            result = await session.execute(delete_mappings, {
                'old_tid': dup['short_tid']
            })
            mappings_deleted = result.rowcount
            
            total_matches += (home_updated + away_updated)
            total_mappings += mappings_deleted
            
            print(f"  ✓ {home_updated} home, {away_updated} away, {mappings_deleted} mappings eliminados\n")
        
        await session.commit()
        
        print("=" * 80)
        print("CONSOLIDACIÓN COMPLETADA")
        print("=" * 80)
        print(f"\n✅ {len(duplicates)} equipos consolidados")
        print(f"✅ {total_matches} partidos actualizados")
        print(f"✅ {total_mappings} mappings eliminados\n")
        
        # Validar
        print("=" * 80)
        print("VALIDACIÓN")
        print("=" * 80 + "\n")
        
        for dup in duplicates:
            query = text("""
                SELECT COUNT(DISTINCT m.id)
                FROM matches m
                WHERE (m.home_team_id = :tid OR m.away_team_id = :tid)
                AND m.status = 'FT'
                AND m.home_goals IS NOT NULL
            """)
            result = await session.execute(query, {'tid': dup['long_tid']})
            new_count = result.scalar()
            
            expected = dup['short_count'] + dup['long_count']
            print(f"  '{dup['long_name']}': {new_count} partidos (esperado: ~{expected})")
            
            if new_count >= 20:
                print(f"    ✅ Suficientes datos históricos\n")
            else:
                print(f"    ⚠️  Menos de 20 partidos\n")
    
    await db.close()
    print("✅ Proceso completado\n")

if __name__ == "__main__":
    asyncio.run(main())
