#!/usr/bin/env python3
"""
Arreglar picks pendientes que tienen resultados en la DB.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def fix_pending_picks():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_now, utc_to_chile
    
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
    
    print('\n' + '='*80)
    print('ARREGLAR PICKS PENDIENTES CON RESULTADOS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Obtener picks pendientes que tienen resultado en el partido
        query = text("""
            SELECT 
                vp.pick_id,
                vp.match_id,
                vp.home_team,
                vp.away_team,
                vp.goal_line,
                vp.bet_type,
                vp.opening_odds,
                vp.closing_odds,
                vp.stake,
                m.status,
                m.home_goals,
                m.away_goals
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.result IS NULL
            AND m.status = 'FT'
            AND m.home_goals IS NOT NULL
            AND m.away_goals IS NOT NULL
        """)
        
        result = await session.execute(query)
        picks_to_fix = result.fetchall()
        
        if not picks_to_fix:
            print("✓ No hay picks pendientes con resultados disponibles\n")
            await db.close()
            return
        
        print(f"Encontrados {len(picks_to_fix)} picks para arreglar:\n")
        
        fixed_count = 0
        
        for pick in picks_to_fix:
            pick_id = pick[0]
            match_id = pick[1]
            home_team = pick[2]
            away_team = pick[3]
            goal_line = float(pick[4])
            bet_type = pick[5]
            opening_odds = float(pick[6])
            closing_odds = float(pick[7]) if pick[7] else opening_odds
            stake = float(pick[8])
            match_status = pick[9]
            home_goals = pick[10]
            away_goals = pick[11]
            
            total_goals = home_goals + away_goals
            
            print(f"Pick #{pick_id}: {home_team} vs {away_team}")
            print(f"  Resultado: {home_goals}-{away_goals} (Total: {total_goals})")
            print(f"  Apuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
            
            # Determinar si ganó o perdió
            if bet_type == 'over':
                won = total_goals > goal_line
            elif bet_type == 'under':
                won = total_goals < goal_line
            else:
                print(f"  ✗ Tipo de apuesta desconocido: {bet_type}\n")
                continue
            
            # Si el total es exactamente la línea, es void (push)
            if total_goals == goal_line:
                result_str = 'void'
                profit_loss = 0.0
            else:
                result_str = 'won' if won else 'lost'
                if won:
                    profit_loss = stake * (closing_odds - 1)
                else:
                    profit_loss = -stake
            
            # Calcular CLV
            clv = (closing_odds - opening_odds) / opening_odds if closing_odds else 0.0
            
            result_emoji = "✅" if won else "❌" if result_str == 'lost' else "⚪"
            print(f"  {result_emoji} Resultado: {result_str.upper()}")
            print(f"  💰 Profit/Loss: {profit_loss:+,.0f} CLP")
            if clv != 0:
                print(f"  📊 CLV: {clv:+.1%}")
            
            # Actualizar pick en base de datos
            await session.execute(text("""
                UPDATE value_picks
                SET 
                    actual_goals = :actual_goals,
                    result = :result,
                    profit_loss = :profit_loss,
                    clv = :clv,
                    updated_at = CURRENT_TIMESTAMP
                WHERE pick_id = :pick_id
            """), {
                'actual_goals': total_goals,
                'result': result_str,
                'profit_loss': profit_loss,
                'clv': clv,
                'pick_id': pick_id
            })
            
            print(f"  ✓ Actualizado\n")
            fixed_count += 1
        
        await session.commit()
        
        print(f"{'='*80}")
        print(f"✓ {fixed_count} picks arreglados")
        print(f"{'='*80}\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(fix_pending_picks())
