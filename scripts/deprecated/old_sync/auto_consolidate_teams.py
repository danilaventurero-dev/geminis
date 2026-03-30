"""
Script automático para consolidar team_ids duplicados.

Ejecutar periódicamente (ej: antes del workflow diario) para mantener
la base de datos limpia de duplicados.

Uso:
    py auto_consolidate_teams.py           # Modo interactivo
    py auto_consolidate_teams.py --auto    # Modo automático (sin confirmación)
"""

import asyncio
import os
import sys
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    auto_mode = '--auto' in sys.argv
    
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
    print("AUTO-CONSOLIDACIÓN DE TEAM_IDS DUPLICADOS")
    print("=" * 80 + "\n")
    
    async with db._get_session() as session:
        # Buscar equipos con <20 partidos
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
            print("✅ No hay equipos con <20 partidos. Sistema limpio.\n")
            await db.close()
            return
        
        print(f"📊 Encontrados {len(teams_with_few_matches)} equipos con <20 partidos")
        print("Buscando variaciones con más datos...\n")
        
        duplicates = []
        
        for team_id, team_name, team_name_norm, match_count in teams_with_few_matches:
            first_word = team_name.split()[0] if team_name else ""
            
            if not first_word or len(first_word) < 3:
                continue
            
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
            print("✅ No se encontraron duplicados para consolidar.\n")
            await db.close()
            return
        
        print(f"📊 Encontrados {len(duplicates)} pares para consolidar:\n")
        
        for dup in duplicates:
            print(f"  • '{dup['short_name']}' ({dup['short_count']}p) → '{dup['long_name']}' ({dup['long_count']}p)")
        
        print()
        
        if not auto_mode:
            response = input("¿Proceder con la consolidación? (yes/no): ")
            if response.lower() not in ['yes', 'y', 'si', 's']:
                print("\n❌ Consolidación cancelada\n")
                await db.close()
                return
        else:
            print("🤖 Modo automático: Consolidando sin confirmación...\n")
        
        total_matches = 0
        total_mappings = 0
        
        for dup in duplicates:
            # Actualizar matches
            update_home = text("UPDATE matches SET home_team_id = :new_tid WHERE home_team_id = :old_tid")
            result = await session.execute(update_home, {'new_tid': dup['long_tid'], 'old_tid': dup['short_tid']})
            home_updated = result.rowcount
            
            update_away = text("UPDATE matches SET away_team_id = :new_tid WHERE away_team_id = :old_tid")
            result = await session.execute(update_away, {'new_tid': dup['long_tid'], 'old_tid': dup['short_tid']})
            away_updated = result.rowcount
            
            # Eliminar mappings duplicados
            delete_mappings = text("DELETE FROM team_external_mappings WHERE internal_team_id = :old_tid")
            result = await session.execute(delete_mappings, {'old_tid': dup['short_tid']})
            mappings_deleted = result.rowcount
            
            total_matches += (home_updated + away_updated)
            total_mappings += mappings_deleted
            
            print(f"  ✓ {dup['short_name']} → {dup['long_name']}: {home_updated + away_updated} partidos, {mappings_deleted} mappings")
        
        await session.commit()
        
        print(f"\n✅ Consolidación completada:")
        print(f"   • {len(duplicates)} equipos consolidados")
        print(f"   • {total_matches} partidos actualizados")
        print(f"   • {total_mappings} mappings eliminados\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
