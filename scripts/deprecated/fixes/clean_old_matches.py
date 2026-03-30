#!/usr/bin/env python3
"""
Eliminar partidos con external_ids viejos (incorrectos) de Liga Argentina y Brasileirão.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def clean_old_matches():
    """Eliminar partidos con external_ids que no existen en API-Football."""
    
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
    
    try:
        await db.initialize()
        
        print(f"\n{'='*80}")
        print("LIMPIANDO PARTIDOS CON IDs INCORRECTOS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Los external_ids correctos de API-Football son >= 1491000 (aproximadamente)
            # Los viejos son números más pequeños o muy grandes sin patrón
            
            # Primero, ver qué partidos se van a eliminar
            query = text("""
                SELECT 
                    league_name,
                    home_team,
                    away_team,
                    external_id,
                    fecha
                FROM matches 
                WHERE league_name IN ('Liga Argentina', 'Brasileirão')
                AND status = 'NS'
                AND DATE(fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') >= CURRENT_DATE
                AND (
                    external_id < 1491000  -- IDs viejos
                    OR external_id > 10000000  -- IDs muy grandes (incorrectos)
                )
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(query)
            old_matches = result.fetchall()
            
            if not old_matches:
                print("✓ No hay partidos con IDs incorrectos\n")
            else:
                print(f"Partidos a eliminar ({len(old_matches)}):\n")
                for match in old_matches:
                    print(f"{match[0]}: {match[1]} vs {match[2]}")
                    print(f"   External ID: {match[3]} (INCORRECTO)")
                    print()
                
                # Eliminar
                delete_query = text("""
                    DELETE FROM matches 
                    WHERE league_name IN ('Liga Argentina', 'Brasileirão')
                    AND status = 'NS'
                    AND DATE(fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') >= CURRENT_DATE
                    AND (
                        external_id < 1491000
                        OR external_id > 10000000
                    )
                """)
                
                result = await session.execute(delete_query)
                await session.commit()
                
                print(f"✓ {result.rowcount} partidos eliminados\n")
            
            # Verificar partidos restantes
            print(f"{'='*80}")
            print("PARTIDOS RESTANTES DE HOY")
            print(f"{'='*80}\n")
            
            verify_query = text("""
                SELECT 
                    league_name,
                    home_team,
                    away_team,
                    external_id
                FROM matches 
                WHERE status = 'NS' 
                AND DATE(fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') = CURRENT_DATE
                AND league_name IN ('Liga Argentina', 'Brasileirão')
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(verify_query)
            matches = result.fetchall()
            
            if matches:
                print(f"Partidos de hoy con IDs correctos:\n")
                for match in matches:
                    print(f"{match[0]}: {match[1]} vs {match[2]}")
                    print(f"   External ID: {match[3]}")
                    print()
            else:
                print("⚠️  No hay partidos de hoy\n")
            
            print(f"{'='*80}")
            print("✅ LIMPIEZA COMPLETADA")
            print(f"{'='*80}\n")
            print("Ahora ejecuta: py cli.py predict --high-confidence")
            print()
    
    finally:
        await db.close()

if __name__ == '__main__':
    asyncio.run(clean_old_matches())
