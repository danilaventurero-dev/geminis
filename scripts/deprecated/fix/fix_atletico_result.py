#!/usr/bin/env python3
"""Corregir resultado del Atlético vs Tottenham."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def fix():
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
    print('CORRIGIENDO RESULTADO ATLÉTICO VS TOTTENHAM')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Actualizar resultado del partido
        query = text("""
            UPDATE matches
            SET home_goals = 5,
                away_goals = 2
            WHERE home_team = 'Club Atlético de Madrid'
            AND away_team = 'Tottenham Hotspur FC'
            AND fecha::date = '2026-03-10'
        """)
        
        await session.execute(query)
        print('✓ Resultado del partido actualizado: Atlético 5-2 Tottenham')
        
        # Actualizar el pick
        # Total goles: 7
        # Pick: GL2.5 OVER
        # 7 > 2.5 = WON
        
        query = text("""
            UPDATE value_picks
            SET actual_goals = 7,
                result = 'won',
                profit_loss = 5000 * (1.92 - 1),
                updated_at = CURRENT_TIMESTAMP
            WHERE home_team = 'Club Atlético de Madrid'
            AND away_team = 'Tottenham Hotspur FC'
            AND goal_line = 2.5
            AND bet_type = 'over'
        """)
        
        result = await session.execute(query)
        
        if result.rowcount > 0:
            print('✓ Pick actualizado: GL2.5 OVER @ 1.92')
            print('  Total goles: 7')
            print('  7 > 2.5 = WON ✅')
            print('  Profit: +4,600 CLP')
        
        await session.commit()
    
    await db.close()
    
    print('\n' + '='*80)
    print('✓ RESULTADO CORREGIDO')
    print('='*80 + '\n')
    print('Ahora ejecuta:')
    print('  py view_performance.py')
    print()

asyncio.run(fix())
