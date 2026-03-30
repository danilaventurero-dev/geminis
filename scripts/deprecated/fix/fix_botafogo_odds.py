#!/usr/bin/env python3
"""
Copiar cuotas del partido duplicado al correcto y eliminar duplicado.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def fix_odds():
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
    print('CORREGIR CUOTAS DE BOTAFOGO')
    print('='*80 + '\n')
    
    # IDs de los partidos
    match_21_30 = 'af759a30-7f09-4503-bcea-04e41ba992cc'  # Sin cuotas (correcto)
    match_22_30 = '53221d40-81ee-43e4-91e8-0c32aec6ff98'  # Con cuotas (duplicado)
    
    async with db._get_session() as session:
        # 1. Obtener cuotas del partido de 22:30
        print("1. Obteniendo cuotas del partido de 22:30...")
        result = await session.execute(text("""
            SELECT goal_line, over_odds, under_odds, bookmaker, odds_type, fetched_at
            FROM odds_data
            WHERE match_id = :match_id
        """), {'match_id': match_22_30})
        
        odds = result.fetchall()
        print(f"   ✓ Encontradas {len(odds)} cuotas\n")
        
        # 2. Copiar cuotas al partido de 21:30
        print("2. Copiando cuotas al partido de 21:30...")
        for o in odds:
            await session.execute(text("""
                INSERT INTO odds_data (match_id, goal_line, over_odds, under_odds, bookmaker, odds_type, fetched_at)
                VALUES (:match_id, :goal_line, :over_odds, :under_odds, :bookmaker, :odds_type, :fetched_at)
                ON CONFLICT (match_id, goal_line, odds_type) DO NOTHING
            """), {
                'match_id': match_21_30,
                'goal_line': o[0],
                'over_odds': o[1],
                'under_odds': o[2],
                'bookmaker': o[3],
                'odds_type': o[4],
                'fetched_at': o[5]
            })
            print(f"   ✓ GL{o[0]}: Over {o[1]} / Under {o[2]}")
        
        print()
        
        # 3. Actualizar picks para que apunten al partido correcto
        print("3. Actualizando picks al partido correcto de 21:30...")
        result = await session.execute(text("""
            UPDATE value_picks
            SET match_id = :new_match_id,
                match_date = (SELECT fecha FROM matches WHERE id = :new_match_id)
            WHERE match_id = :old_match_id
        """), {
            'new_match_id': match_21_30,
            'old_match_id': match_22_30
        })
        
        picks_updated = result.rowcount
        print(f"   ✓ {picks_updated} picks actualizados\n")
        
        # 4. Eliminar partido duplicado de 22:30
        print("4. Eliminando partido duplicado de 22:30...")
        
        # Primero eliminar cuotas
        await session.execute(text("""
            DELETE FROM odds_data WHERE match_id = :match_id
        """), {'match_id': match_22_30})
        
        # Luego eliminar partido
        await session.execute(text("""
            DELETE FROM matches WHERE id = :match_id
        """), {'match_id': match_22_30})
        
        print(f"   ✓ Partido eliminado\n")
        
        await session.commit()
    
    await db.close()
    
    print('='*80)
    print('CORRECCIÓN COMPLETADA')
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(fix_odds())
