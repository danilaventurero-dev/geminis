#!/usr/bin/env python3
"""Verificar pick del Atlético."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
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
    
    async with db._get_session() as s:
        # Verificar el partido
        r = await s.execute(text("""
            SELECT home_team, away_team, home_goals, away_goals, status
            FROM matches 
            WHERE home_team LIKE '%Atlético%' 
            AND fecha::date = '2026-03-10'
        """))
        match = r.fetchone()
        
        print('\nPartido:')
        print(f'{match[0]} vs {match[1]}')
        print(f'Resultado: {match[2]}-{match[3]} ({match[4]})')
        print(f'Total goles: {match[2] + match[3]}')
        
        # Verificar el pick
        r = await s.execute(text("""
            SELECT home_team, away_team, goal_line, bet_type, opening_odds, 
                   result, actual_goals, profit_loss
            FROM value_picks 
            WHERE home_team LIKE '%Atlético%'
        """))
        pick = r.fetchone()
        
        print('\nPick:')
        print(f'Apuesta: GL{pick[2]} {pick[3].upper()} @ {pick[4]}')
        print(f'Goles reales: {pick[6]}')
        print(f'Resultado guardado: {pick[5]}')
        print(f'P/L: {pick[7]} CLP')
        
        # Verificar lógica
        total_goals = match[2] + match[3]
        goal_line = float(pick[2])
        bet_type = pick[3]
        
        print('\nVerificación:')
        print(f'Total goles ({total_goals}) vs Goal line ({goal_line})')
        
        if bet_type == 'over':
            should_win = total_goals > goal_line
            print(f'Apuesta OVER: {total_goals} > {goal_line} = {should_win}')
        else:
            should_win = total_goals < goal_line
            print(f'Apuesta UNDER: {total_goals} < {goal_line} = {should_win}')
        
        print(f'Debería ser: {"WON" if should_win else "LOST"}')
    
    await db.close()

asyncio.run(check())
