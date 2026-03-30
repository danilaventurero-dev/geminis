#!/usr/bin/env python3
"""Mostrar todos los picks de Champions."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def show():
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
        r = await s.execute(text("""
            SELECT 
                vp.home_team, 
                vp.away_team, 
                m.home_goals,
                m.away_goals,
                vp.goal_line, 
                vp.bet_type, 
                vp.opening_odds,
                vp.actual_goals,
                vp.result, 
                vp.profit_loss
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.competition = 'UEFA Champions League'
            ORDER BY vp.match_date
        """))
        picks = r.fetchall()
        
        print('\n' + '='*80)
        print('TODOS LOS PICKS DE CHAMPIONS')
        print('='*80 + '\n')
        
        for pick in picks:
            home = pick[0]
            away = pick[1]
            home_goals = pick[2]
            away_goals = pick[3]
            goal_line = pick[4]
            bet_type = pick[5]
            odds = pick[6]
            actual_goals = pick[7]
            result = pick[8]
            pl = pick[9]
            
            total_goals = home_goals + away_goals if home_goals is not None else None
            
            print(f'{home} vs {away}')
            if total_goals is not None:
                print(f'  Resultado: {home_goals}-{away_goals} (Total: {total_goals} goles)')
            else:
                print(f'  Resultado: Pendiente')
            
            print(f'  Pick: GL{goal_line} {bet_type.upper()} @ {odds}')
            
            if result:
                emoji = '✅' if result == 'won' else '❌' if result == 'lost' else '⚪'
                print(f'  {emoji} {result.upper()} ({pl:+,.0f} CLP)')
            else:
                print(f'  ⏳ PENDIENTE')
            
            # Verificar lógica
            if total_goals is not None:
                if bet_type == 'over':
                    should_win = total_goals > float(goal_line)
                    print(f'  Verificación: {total_goals} > {goal_line} = {should_win} → {"WON" if should_win else "LOST"}')
                else:
                    should_win = total_goals < float(goal_line)
                    print(f'  Verificación: {total_goals} < {goal_line} = {should_win} → {"WON" if should_win else "LOST"}')
            
            print()
    
    await db.close()

asyncio.run(show())
