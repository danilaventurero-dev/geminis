#!/usr/bin/env python3
"""Eliminar partidos con external_ids incorrectos (muy largos)."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def clean():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print("\n=== BUSCANDO PARTIDOS CON EXTERNAL_IDS INCORRECTOS ===\n")
    
    async with db._get_session() as session:
        # Buscar partidos con external_id > 100000000 (IDs incorrectos son muy largos)
        query = text("""
            SELECT id, home_team, away_team, external_id, fecha, league_name
            FROM matches
            WHERE external_id > 100000000
            ORDER BY fecha DESC
        """)
        result = await session.execute(query)
        bad_matches = result.fetchall()
        
        if not bad_matches:
            print("No se encontraron partidos con external_ids incorrectos\n")
        else:
            print(f"Encontrados {len(bad_matches)} partidos con external_ids incorrectos:\n")
            
            for match in bad_matches:
                print(f"{match[1]} vs {match[2]}")
                print(f"  ID: {match[0]}")
                print(f"  External ID: {match[3]} (INCORRECTO)")
                print(f"  Fecha: {match[4]}")
                print(f"  Liga: {match[5]}")
                
                # Verificar si hay picks asociados
                check_picks = text("SELECT COUNT(*) FROM value_picks WHERE match_id = :match_id")
                result_picks = await session.execute(check_picks, {'match_id': str(match[0])})
                picks_count = result_picks.scalar()
                
                if picks_count > 0:
                    print(f"  [WARN] Tiene {picks_count} picks asociados - eliminando picks...")
                    
                    # Eliminar picks del partido incorrecto
                    delete_picks = text("DELETE FROM value_picks WHERE match_id = :match_id")
                    await session.execute(delete_picks, {'match_id': str(match[0])})
                
                # Eliminar el partido con ID incorrecto
                delete_query = text("DELETE FROM matches WHERE id = :match_id")
                await session.execute(delete_query, {'match_id': str(match[0])})
                print(f"  [DELETED]\n")
            
            await session.commit()
            print(f"=== {len(bad_matches)} partidos eliminados ===\n")
    
    await db.close()

asyncio.run(clean())
