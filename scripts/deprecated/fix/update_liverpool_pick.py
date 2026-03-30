#!/usr/bin/env python3
"""
Script para actualizar manualmente el resultado del pick de Liverpool.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def update_liverpool():
    """Actualizar resultado del pick Liverpool."""
    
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
        
        print("\nActualizando resultado del pick Liverpool...\n")
        
        async with db._get_session() as session:
            # Resultado: Galatasaray 1-0 Liverpool
            # Total goles: 1
            # Apuesta: GL2.5 UNDER @ 2.43
            # Stake: 5000 CLP
            
            total_goals = 1
            goal_line = 2.5
            bet_type = 'under'
            opening_odds = 2.43
            closing_odds = 2.43  # Asumimos que es la misma si no se actualizó
            stake = 5000.0
            
            # Como total_goals (1) < goal_line (2.5), UNDER gana
            won = total_goals < goal_line
            result_str = 'won' if won else 'lost'
            
            # Calcular profit/loss
            if won:
                profit_loss = stake * (closing_odds - 1)  # 5000 * (2.43 - 1) = 5000 * 1.43 = 7150
            else:
                profit_loss = -stake
            
            # CLV (asumimos closing = opening por ahora)
            clv = 0.0
            
            print(f"Partido: Galatasaray 1-0 Liverpool")
            print(f"Total goles: {total_goals}")
            print(f"Apuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
            print(f"Stake: {stake:,.0f} CLP")
            print(f"Resultado: {result_str.upper()} ✓")
            print(f"Profit: {profit_loss:,.0f} CLP")
            print()
            
            # Actualizar en base de datos
            query = text("""
                UPDATE value_picks
                SET 
                    actual_goals = :actual_goals,
                    result = :result,
                    profit_loss = :profit_loss,
                    clv = :clv,
                    closing_odds = :closing_odds,
                    updated_at = CURRENT_TIMESTAMP
                WHERE home_team LIKE '%Galatasaray%'
                AND away_team LIKE '%Liverpool%'
                AND goal_line = :goal_line
                AND bet_type = :bet_type
            """)
            
            await session.execute(query, {
                'actual_goals': total_goals,
                'result': result_str,
                'profit_loss': profit_loss,
                'clv': clv,
                'closing_odds': closing_odds,
                'goal_line': goal_line,
                'bet_type': bet_type
            })
            
            await session.commit()
            
            print("✓ Pick actualizado en la base de datos\n")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(update_liverpool())
