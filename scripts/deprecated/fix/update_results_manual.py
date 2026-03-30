#!/usr/bin/env python3
"""
Actualizar resultados manualmente para picks pendientes.
Primero intenta desde APIs, si no encuentra, pide ingreso manual.
"""

import asyncio
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def update_results_manual():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import format_chile_datetime, get_chile_now
    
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
    print('ACTUALIZAR RESULTADOS - CON INGRESO MANUAL')
    print('='*80 + '\n')
    
    print(f"Hora actual Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
    
    async with db._get_session() as session:
        # Obtener picks pendientes que ya pasaron (comparando en UTC)
        # Si ahora es 2026-03-11 10:00 Chile (UTC-3), entonces en UTC es 13:00
        # Queremos picks cuyo match_date (UTC) sea menor que ahora (UTC)
        from src.timezone_utils import chile_to_utc
        now_utc = chile_to_utc(now_chile)
        
        query = text("""
            SELECT 
                vp.pick_id,
                vp.match_id,
                vp.home_team,
                vp.away_team,
                vp.competition,
                vp.match_date,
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
            AND vp.match_date < :now_utc
            ORDER BY vp.match_date
        """)
        
        result = await session.execute(query, {'now_utc': now_utc})
        pending_picks = result.fetchall()
        
        if not pending_picks:
            print("✓ No hay picks pendientes que ya pasaron\n")
            await db.close()
            return
        
        print(f"Encontrados {len(pending_picks)} picks pendientes que ya pasaron:\n")
        
        for pick in pending_picks:
            pick_id = pick[0]
            match_id = pick[1]
            home_team = pick[2]
            away_team = pick[3]
            competition = pick[4]
            match_date = pick[5]
            goal_line = float(pick[6])
            bet_type = pick[7]
            opening_odds = float(pick[8])
            closing_odds = float(pick[9]) if pick[9] else opening_odds
            stake = float(pick[10])
            match_status = pick[11]
            home_goals = pick[12]
            away_goals = pick[13]
            
            fecha_chile = format_chile_datetime(match_date)
            
            print(f"{'='*80}")
            print(f"Pick #{pick_id}")
            print(f"{'='*80}")
            print(f"{competition}")
            print(f"{home_team} vs {away_team}")
            print(f"Fecha: {fecha_chile}")
            print(f"Apuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
            print(f"Stake: {stake:,.0f} CLP")
            print(f"Status del partido: {match_status}")
            
            # Si el partido tiene resultado en la DB, usarlo
            if match_status == 'FT' and home_goals is not None and away_goals is not None:
                print(f"\n✓ Resultado en DB: {home_goals}-{away_goals}")
                total_goals = home_goals + away_goals
            else:
                # Pedir resultado manual
                print(f"\n⚠️  No hay resultado en la base de datos")
                print(f"Por favor ingresa el resultado:\n")
                
                while True:
                    try:
                        home_input = input(f"Goles {home_team}: ").strip()
                        home_goals = int(home_input)
                        if home_goals >= 0:
                            break
                        print("Los goles deben ser >= 0")
                    except ValueError:
                        print(f"Error: '{home_input}' no es válido")
                
                while True:
                    try:
                        away_input = input(f"Goles {away_team}: ").strip()
                        away_goals = int(away_input)
                        if away_goals >= 0:
                            break
                        print("Los goles deben ser >= 0")
                    except ValueError:
                        print(f"Error: '{away_input}' no es válido")
                
                total_goals = home_goals + away_goals
                
                # Actualizar partido en DB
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
                    'match_id': str(match_id)
                })
            
            print(f"\nResultado: {home_goals}-{away_goals} (Total: {total_goals} goles)")
            
            # Determinar si ganó o perdió
            if bet_type == 'over':
                won = total_goals > goal_line
            elif bet_type == 'under':
                won = total_goals < goal_line
            else:
                print(f"✗ Tipo de apuesta desconocido: {bet_type}\n")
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
            print(f"{result_emoji} Resultado: {result_str.upper()}")
            print(f"💰 Profit/Loss: {profit_loss:+,.0f} CLP")
            if clv != 0:
                print(f"📊 CLV: {clv:+.1%}")
            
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
            
            print(f"✓ Actualizado\n")
        
        await session.commit()
        
        # Resumen
        won_count = sum(1 for p in pending_picks if (p[7] == 'over' and (p[12] or 0) + (p[13] or 0) > float(p[6])) or (p[7] == 'under' and (p[12] or 0) + (p[13] or 0) < float(p[6])))
        
        print(f"{'='*80}")
        print(f"RESUMEN")
        print(f"{'='*80}")
        print(f"Total picks actualizados: {len(pending_picks)}")
        print(f"{'='*80}\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(update_results_manual())
