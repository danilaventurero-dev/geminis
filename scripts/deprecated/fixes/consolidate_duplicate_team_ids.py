"""
Consolidar team_ids duplicados en la tabla matches.

PROBLEMA:
- Equipos con nombres similares tienen diferentes team_ids
- "Hellas Verona" (UUID_A) con 0 partidos
- "Hellas Verona FC" (UUID_B) con 28 partidos
- Workflow usa UUID_A y no encuentra datos históricos

SOLUCIÓN:
- Identificar pares de equipos duplicados
- Actualizar matches para usar el mismo team_id (el que tiene más partidos)
- Actualizar team_external_mappings para consolidar mappings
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
    
    print("=" * 80)
    print("CONSOLIDACIÓN DE TEAM_IDS DUPLICADOS")
    print("=" * 80)
    
    async with db._get_session() as session:
        # PASO 1: Identificar equipos duplicados
        # Buscar equipos con <20 partidos y luego buscar variaciones con más datos
        query = text("""
            WITH team_stats AS (
                SELECT 
                    tem.internal_team_id,
                    tem.team_name,
                    tem.team_name_normalized,
                    COUNT(DISTINCT m.id) as match_count
                FROM team_external_mappings tem
                LEFT JOIN matches m ON (
                    m.home_team_id = tem.internal_team_id 
                    OR m.away_team_id = tem.internal_team_id
                )
                AND m.status = 'FT' 
                AND m.home_goals IS NOT NULL
                WHERE tem.source = 'api_football'
                GROUP BY tem.internal_team_id, tem.team_name, tem.team_name_normalized
                HAVING COUNT(DISTINCT m.id) < 20
            )
            SELECT internal_team_id, team_name, team_name_normalized, match_count
            FROM team_stats
            ORDER BY match_count ASC
        """)
        
        result = await session.execute(query)
        teams_with_few_matches = result.fetchall()
        
        if not teams_with_few_matches:
            print("\n✅ Todos los equipos tienen suficientes datos (≥20 partidos)\n")
            await db.close()
            return
        
        print(f"\n📊 Encontrados {len(teams_with_few_matches)} equipos con <20 partidos\n")
        print("Buscando variaciones con más datos históricos...\n")
        
        # PASO 2: Para cada equipo con pocos partidos, buscar variaciones del nombre
        duplicates = []
        
        for team_id, team_name, team_name_norm, match_count in teams_with_few_matches:
            # Extraer primera palabra del nombre para buscar variaciones
            first_word = team_name.split()[0] if team_name else ""
            
            if not first_word or len(first_word) < 3:
                continue
            
            # Buscar otros equipos con nombres similares
            search_query = text("""
                SELECT 
                    tem.internal_team_id,
                    tem.team_name,
                    COUNT(DISTINCT m.id) as match_count
                FROM team_external_mappings tem
                LEFT JOIN matches m ON (
                    m.home_team_id = tem.internal_team_id 
                    OR m.away_team_id = tem.internal_team_id
                )
                AND m.status = 'FT' 
                AND m.home_goals IS NOT NULL
                WHERE tem.source = 'api_football'
                AND tem.internal_team_id != :team_id
                AND (
                    tem.team_name ILIKE :pattern
                    OR tem.team_name_normalized = :team_name_norm
                )
                GROUP BY tem.internal_team_id, tem.team_name
                HAVING COUNT(DISTINCT m.id) >= 20
                ORDER BY COUNT(DISTINCT m.id) DESC
                LIMIT 1
            """)
            
            result = await session.execute(search_query, {
                'team_id': team_id,
                'pattern': f'{first_word}%',
                'team_name_norm': team_name_norm
            })
            match_row = result.fetchone()
            
            if match_row:
                long_tid, long_name, long_count = match_row
                duplicates.append({
                    'short_tid': team_id,
                    'short_name': team_name,
                    'short_count': match_count,
                    'long_tid': long_tid,
                    'long_name': long_name,
                    'long_count': long_count
                })
        
        if not duplicates:
            print("\n✅ No se encontraron team_ids duplicados para consolidar\n")
            await db.close()
            return
        
        print(f"\n📊 Encontrados {len(duplicates)} pares de equipos para consolidar:\n")
        
        for dup in duplicates:
            print(f"  • '{dup['short_name']}' ({dup['short_count']} partidos)")
            print(f"    → '{dup['long_name']}' ({dup['long_count']} partidos)")
            print(f"    Consolidar: {dup['short_tid']} → {dup['long_tid']}\n")
        
        # PASO 2: Confirmar con el usuario
        print("=" * 80)
        print("PLAN DE CONSOLIDACIÓN")
        print("=" * 80)
        print(f"\nSe actualizarán {len(duplicates)} equipos:")
        print("1. Actualizar matches.home_team_id y matches.away_team_id")
        print("2. Actualizar team_external_mappings.internal_team_id")
        print("3. Los nombres de equipo en matches NO se modifican (solo IDs)\n")
        
        response = input("¿Proceder con la consolidación? (yes/no): ")
        if response.lower() not in ['yes', 'y', 'si', 's']:
            print("\n❌ Consolidación cancelada\n")
            await db.close()
            return
        
        # PASO 3: Ejecutar consolidación
        print("\n" + "=" * 80)
        print("EJECUTANDO CONSOLIDACIÓN")
        print("=" * 80 + "\n")
        
        total_matches_updated = 0
        total_mappings_updated = 0
        
        for dup in duplicates:
            short_tid = dup['short_tid']
            short_name = dup['short_name']
            long_tid = dup['long_tid']
            long_name = dup['long_name']
            short_count = dup['short_count']
            long_count = dup['long_count']
            
            print(f"Consolidando '{short_name}' → '{long_name}'...")
            
            # 3.1: Actualizar matches.home_team_id
            update_home = text("""
                UPDATE matches
                SET home_team_id = :new_tid
                WHERE home_team_id = :old_tid
            """)
            result = await session.execute(update_home, {
                'new_tid': long_tid,
                'old_tid': short_tid
            })
            home_updated = result.rowcount
            
            # 3.2: Actualizar matches.away_team_id
            update_away = text("""
                UPDATE matches
                SET away_team_id = :new_tid
                WHERE away_team_id = :old_tid
            """)
            result = await session.execute(update_away, {
                'new_tid': long_tid,
                'old_tid': short_tid
            })
            away_updated = result.rowcount
            
            # 3.3: Eliminar mappings del team_id antiguo (para evitar conflictos de PK)
            delete_mappings = text("""
                DELETE FROM team_external_mappings
                WHERE internal_team_id = :old_tid
            """)
            result = await session.execute(delete_mappings, {
                'old_tid': short_tid
            })
            mappings_deleted = result.rowcount
            
            total_matches_updated += (home_updated + away_updated)
            total_mappings_updated += mappings_deleted
            
            print(f"  ✓ {home_updated} home matches, {away_updated} away matches, {mappings_deleted} mappings eliminados\n")
        
        # Commit todas las actualizaciones
        await session.commit()
        
        print("=" * 80)
        print("CONSOLIDACIÓN COMPLETADA")
        print("=" * 80)
        print(f"\n✅ {len(duplicates)} equipos consolidados")
        print(f"✅ {total_matches_updated} partidos actualizados")
        print(f"✅ {total_mappings_updated} mappings eliminados (duplicados)\n")
        
        # PASO 4: Validar consolidación
        print("=" * 80)
        print("VALIDACIÓN POST-CONSOLIDACIÓN")
        print("=" * 80 + "\n")
        
        for dup in duplicates:
            long_tid = dup['long_tid']
            long_name = dup['long_name']
            short_count = dup['short_count']
            long_count = dup['long_count']
            
            # Contar partidos con el nuevo team_id
            count_query = text("""
                SELECT COUNT(DISTINCT m.id)
                FROM matches m
                WHERE (m.home_team_id = :tid OR m.away_team_id = :tid)
                AND m.status = 'FT'
                AND m.home_goals IS NOT NULL
            """)
            result = await session.execute(count_query, {'tid': long_tid})
            new_count = result.scalar()
            
            expected_count = short_count + long_count
            print(f"  '{long_name}': {new_count} partidos (esperado: ~{expected_count})")
            
            if new_count >= 20:
                print(f"    ✅ Suficientes datos históricos\n")
            else:
                print(f"    ⚠️  Menos de 20 partidos\n")
    
    await db.close()
    print("✅ Proceso completado\n")

if __name__ == "__main__":
    asyncio.run(main())
