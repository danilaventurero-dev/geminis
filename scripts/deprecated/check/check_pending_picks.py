#!/usr/bin/env python3
"""
Verificar picks pendientes y su estado real.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_pending_picks():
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
    print('VERIFICAR PICKS PENDIENTES')
    print('='*80 + '\n')
    
    print(f"Hora actual Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
    
    async with db._get_session() as session:
        # Obtener todos los picks pendientes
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
                vp.result,
                m.status,
                m.home_goals,
                m.away_goals,
                m.fecha
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.result IS NULL
            ORDER BY vp.match_date
        """)
        
        result = await session.execute(query)
        pending_picks = result.fetchall()
        
        if not pending_picks:
            print("✓ No hay picks pendientes\n")
            await db.close()
            return
        
        print(f"Encontrados {len(pending_picks)} picks pendientes:\n")
        
        for pick in pending_picks:
            pick_id = pick[0]
            match_id = pick[1]
            home_team = pick[2]
            away_team = pick[3]
            competition = pick[4]
            match_date = pick[5]
            goal_line = float(pick[6])
            bet_type = pick[7]
            result = pick[8]
            match_status = pick[9]
            home_goals = pick[10]
            away_goals = pick[11]
            match_fecha = pick[12]
            
            # Convertir a hora Chile
            match_date_chile = utc_to_chile(match_date)
            fecha_chile = utc_to_chile(match_fecha) if match_fecha else match_date_chile
            
            print(f"{'='*80}")
            print(f"Pick #{pick_id}")
            print(f"{'='*80}")
            print(f"{competition}")
            print(f"{home_team} vs {away_team}")
            print(f"Fecha partido (Chile): {fecha_chile.strftime('%Y-%m-%d %H:%M')}")
            print(f"Apuesta: GL{goal_line} {bet_type.upper()}")
            print(f"Match ID: {match_id}")
            print(f"\nEstado del partido: {match_status}")
            
            if home_goals is not None and away_goals is not None:
                print(f"Resultado: {home_goals}-{away_goals}")
                total_goals = home_goals + away_goals
                
                # Verificar si debería tener resultado
                if match_status == 'FT':
                    print(f"\n⚠️  PROBLEMA: Partido terminado pero pick sin resultado")
                    
                    # Calcular qué debería ser
                    if bet_type == 'over':
                        should_win = total_goals > goal_line
                    else:
                        should_win = total_goals < goal_line
                    
                    if total_goals == goal_line:
                        print(f"   → Debería ser: VOID (total {total_goals} = línea {goal_line})")
                    else:
                        print(f"   → Debería ser: {'WON' if should_win else 'LOST'}")
            else:
                print(f"Resultado: Sin datos")
                
                if match_status == 'FT':
                    print(f"\n⚠️  PROBLEMA: Partido marcado como FT pero sin goles")
                elif match_status == 'NS':
                    # Verificar si ya pasó la hora del partido
                    if fecha_chile < now_chile:
                        print(f"\n⚠️  PROBLEMA: Partido ya pasó pero status sigue en NS")
                    else:
                        print(f"\n✓ OK: Partido aún no ha comenzado")
            
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_pending_picks())
