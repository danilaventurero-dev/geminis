#!/usr/bin/env python3
"""
Actualizar partido de Sarmiento vs Racing Club manualmente.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def update_match():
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
    
    match_id = 'cad69321-8844-48aa-987a-1b4a4ed1de89'
    
    print('\n' + '='*80)
    print('ACTUALIZAR PARTIDO: Sarmiento vs Racing Club')
    print('='*80 + '\n')
    
    print("Por favor ingresa el resultado del partido:\n")
    
    while True:
        try:
            home_input = input("Goles Sarmiento de Junin: ").strip()
            home_goals = int(home_input)
            if home_goals >= 0:
                break
            print("Los goles deben ser >= 0")
        except ValueError:
            print(f"Error: '{home_input}' no es válido")
    
    while True:
        try:
            away_input = input("Goles Racing Club: ").strip()
            away_goals = int(away_input)
            if away_goals >= 0:
                break
            print("Los goles deben ser >= 0")
        except ValueError:
            print(f"Error: '{away_input}' no es válido")
    
    total_goals = home_goals + away_goals
    
    print(f"\nResultado: {home_goals}-{away_goals} (Total: {total_goals} goles)")
    
    async with db._get_session() as session:
        # Actualizar partido
        await session.execute(text("""
            UPDATE matches
            SET status = 'FT',
                home_goals = :home_goals,
                away_goals = :away_goals,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :match_id
        """), {
            'home_goals': home_goals,
            'away_goals': away_goals,
            'match_id': match_id
        })
        
        # Obtener el pick asociado
        query = text("""
            SELECT pick_id, goal_line, bet_type, opening_odds, closing_odds, stake
            FROM value_picks
            WHERE match_id = :match_id
        """)
        
        result = await session.execute(query, {'match_id': match_id})
        pick = result.fetchone()
        
        if pick:
            pick_id = pick[0]
            goal_line = float(pick[1])
            bet_type = pick[2]
            opening_odds = float(pick[3])
            closing_odds = float(pick[4]) if pick[4] else opening_odds
            stake = float(pick[5])
            
            print(f"\nPick encontrado:")
            print(f"  GL{goal_line} {bet_type.upper()} @ {opening_odds}")
            print(f"  Stake: {stake:,.0f} CLP")
            
            # Determinar resultado
            if bet_type == 'over':
                won = total_goals > goal_line
            else:
                won = total_goals < goal_line
            
            if total_goals == goal_line:
                result_str = 'void'
                profit_loss = 0.0
            else:
                result_str = 'won' if won else 'lost'
                if won:
                    profit_loss = stake * (closing_odds - 1)
                else:
                    profit_loss = -stake
            
            clv = (closing_odds - opening_odds) / opening_odds if closing_odds else 0.0
            
            result_emoji = "✅" if won else "❌" if result_str == 'lost' else "⚪"
            print(f"\n{result_emoji} Resultado: {result_str.upper()}")
            print(f"💰 Profit/Loss: {profit_loss:+,.0f} CLP")
            if clv != 0:
                print(f"📊 CLV: {clv:+.1%}")
            
            # Actualizar pick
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
            
            print(f"\n✓ Pick actualizado")
        
        await session.commit()
    
    print(f"\n{'='*80}")
    print("✓ Partido y pick actualizados correctamente")
    print(f"{'='*80}\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(update_match())
