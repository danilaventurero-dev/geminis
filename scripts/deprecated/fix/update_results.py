#!/usr/bin/env python3
"""
Script para actualizar resultados de picks después de que terminen los partidos.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def update_pick_results():
    """Actualizar resultados de picks finalizados."""
    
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
        print("ACTUALIZANDO RESULTADOS DE PICKS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Primero, verificar cuántos picks hay pendientes
            count_query = text("""
                SELECT COUNT(*) 
                FROM value_picks 
                WHERE result IS NULL
            """)
            result = await session.execute(count_query)
            pending_count = result.scalar()
            
            print(f"Picks pendientes de actualizar: {pending_count}\n")
            
            if pending_count == 0:
                print("✓ No hay picks pendientes\n")
                return
            
            # Obtener picks sin resultado cuyo partido ya terminó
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
                    m.home_goals,
                    m.away_goals,
                    m.status
                FROM value_picks vp
                JOIN matches m ON vp.match_id = m.id
                WHERE vp.result IS NULL
                AND m.status = 'FT'
                ORDER BY vp.match_date
            """)
            
            result = await session.execute(query)
            picks = result.fetchall()
            
            if not picks:
                print("⏳ Los partidos aún no han terminado o los resultados no están en la DB\n")
                
                # Mostrar picks pendientes
                pending_query = text("""
                    SELECT 
                        vp.home_team,
                        vp.away_team,
                        vp.goal_line,
                        vp.bet_type,
                        m.status,
                        vp.match_date
                    FROM value_picks vp
                    JOIN matches m ON vp.match_id = m.id
                    WHERE vp.result IS NULL
                    ORDER BY vp.match_date
                """)
                
                result = await session.execute(pending_query)
                pending = result.fetchall()
                
                if pending:
                    print("Picks pendientes:")
                    for p in pending:
                        status_emoji = "⏳" if p[4] in ('NS', 'TBD') else "🔴"
                        print(f"  {status_emoji} {p[0]} vs {p[1]} - GL{p[2]} {p[3].upper()} - Status: {p[4]} - {p[5].strftime('%H:%M')}")
                    print()
                
                return
            
            print(f"✓ {len(picks)} partidos terminados listos para actualizar\n")
            
            for pick in picks:
                pick_id = pick[0]
                match_id = pick[1]
                home_team = pick[2]
                away_team = pick[3]
                goal_line = float(pick[4])
                bet_type = pick[5]
                opening_odds = float(pick[6])
                closing_odds = float(pick[7]) if pick[7] else opening_odds
                stake = float(pick[8])
                home_score = pick[9]
                away_score = pick[10]
                
                print(f"Pick #{pick_id}: {home_team} vs {away_team}")
                print(f"  Resultado: {home_score}-{away_score} (Total: {total_goals} goles)")
                print(f"  Apuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
                print(f"  Stake: {stake:,.0f} CLP")
                
                # Calcular total de goles
                total_goals = home_score + away_score
                
                # Determinar si ganó o perdió
                if bet_type == 'over':
                    won = total_goals > goal_line
                elif bet_type == 'under':
                    won = total_goals < goal_line
                else:
                    print(f"  ✗ Tipo de apuesta desconocido: {bet_type}")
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
                
                result_emoji = "✅" if won else "❌"
                print(f"  {result_emoji} Resultado: {result_str.upper()}")
                print(f"  💰 Profit/Loss: {profit_loss:+,.0f} CLP")
                if clv != 0:
                    print(f"  📊 CLV: {clv:+.1%}")
                
                # Actualizar en base de datos
                update_query = text("""
                    UPDATE value_picks
                    SET 
                        actual_goals = :actual_goals,
                        result = :result,
                        profit_loss = :profit_loss,
                        clv = :clv,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE pick_id = :pick_id
                """)
                
                await session.execute(update_query, {
                    'actual_goals': total_goals,
                    'result': result_str,
                    'profit_loss': profit_loss,
                    'clv': clv,
                    'pick_id': pick_id
                })
                
                print(f"  ✓ Actualizado\n")
            
            await session.commit()
            
            # Calcular resumen
            won_picks = sum(1 for p in picks if p[5] == 'over' and p[9] + p[10] > p[4] or p[5] == 'under' and p[9] + p[10] < p[4])
            total_profit = sum(
                p[8] * (p[7] - 1) if (p[5] == 'over' and p[9] + p[10] > p[4]) or (p[5] == 'under' and p[9] + p[10] < p[4])
                else -p[8]
                for p in picks if p[9] + p[10] != p[4]
            )
            
            print(f"{'='*80}")
            print(f"✓ {len(picks)} PICKS ACTUALIZADOS")
            print(f"{'='*80}")
            print(f"Ganados: {won_picks}/{len(picks)}")
            print(f"Profit total: {total_profit:+,.0f} CLP")
            print(f"{'='*80}\n")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(update_pick_results())
