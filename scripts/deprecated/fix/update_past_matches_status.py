#!/usr/bin/env python3
"""
Actualizar status de partidos que ya pasaron.
Marca como 'POSTPONED' los partidos cuya fecha ya pasó pero siguen con status 'NS'.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def update_past_matches():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_now
    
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
    
    now_chile = get_chile_now()
    now_utc = datetime.utcnow()
    
    print('\n' + '='*80)
    print('ACTUALIZAR STATUS DE PARTIDOS PASADOS')
    print('='*80 + '\n')
    
    print(f"Hora actual Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Hora actual UTC: {now_utc.strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    async with db._get_session() as session:
        # Buscar partidos con status 'NS' cuya fecha ya pasó (más de 2 horas)
        query = text("""
            SELECT 
                id,
                league_name,
                home_team,
                away_team,
                fecha,
                status
            FROM matches
            WHERE status = 'NS'
            AND fecha < (CURRENT_TIMESTAMP - INTERVAL '2 hours')
            ORDER BY fecha DESC
        """)
        
        result = await session.execute(query)
        past_matches = result.fetchall()
        
        if not past_matches:
            print("✓ No hay partidos pasados con status 'NS'\n")
        else:
            print(f"Encontrados {len(past_matches)} partidos que ya pasaron:\n")
            
            for match in past_matches:
                match_id = match[0]
                league = match[1]
                home = match[2]
                away = match[3]
                fecha = match[4]
                
                print(f"  {league}")
                print(f"  {home} vs {away}")
                print(f"  Fecha: {fecha} UTC")
                print(f"  → Marcando como POSTPONED\n")
                
                # Actualizar status
                update_query = text("""
                    UPDATE matches
                    SET status = 'POSTPONED',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = :match_id
                """)
                
                await session.execute(update_query, {'match_id': match_id})
            
            await session.commit()
            
            print(f"✓ {len(past_matches)} partidos actualizados a POSTPONED\n")
    
    await db.close()
    
    print('='*80)
    print('ACTUALIZACIÓN COMPLETADA')
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(update_past_matches())
