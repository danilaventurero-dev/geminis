#!/usr/bin/env python3
"""
Verificar picks de Independiente vs Union Santa Fe.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_picks():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import utc_to_chile
    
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
    print('PICKS DE INDEPENDIENTE VS UNION SANTA FE')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                vp.pick_id,
                vp.match_id,
                vp.home_team,
                vp.away_team,
                vp.match_date,
                vp.goal_line,
                vp.bet_type,
                vp.opening_odds,
                vp.edge,
                vp.stake,
                vp.result,
                vp.profit_loss,
                vp.actual_goals,
                vp.created_at,
                m.home_goals,
                m.away_goals,
                m.status
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.home_team ILIKE '%Independiente%'
            AND vp.away_team ILIKE '%Union%'
            ORDER BY vp.created_at
        """)
        
        result = await session.execute(query)
        picks = result.fetchall()
        
        if not picks:
            print("No se encontraron picks\n")
            await db.close()
            return
        
        print(f"Encontrados {len(picks)} picks:\n")
        
        for pick in picks:
            pick_id = pick[0]
            match_id = pick[1]
            home_team = pick[2]
            away_team = pick[3]
            match_date = pick[4]
            goal_line = float(pick[5])
            bet_type = pick[6]
            opening_odds = float(pick[7])
            edge = float(pick[8])
            stake = float(pick[9])
            result_str = pick[10]
            profit_loss = pick[11]
            actual_goals = pick[12]
            created_at = pick[13]
            home_goals = pick[14]
            away_goals = pick[15]
            match_status = pick[16]
            
            match_date_chile = utc_to_chile(match_date)
            created_at_chile = utc_to_chile(created_at)
            
            print(f"{'='*80}")
            print(f"Pick #{pick_id}")
            print(f"{'='*80}")
            print(f"{home_team} vs {away_team}")
            print(f"Match ID: {match_id}")
            print(f"Fecha partido (Chile): {match_date_chile.strftime('%Y-%m-%d %H:%M')}")
            print(f"Creado (Chile): {created_at_chile.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"\nApuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
            print(f"Edge: {edge:.1%}")
            print(f"Stake: {stake:,.0f} CLP")
            print(f"\nResultado partido: {home_goals}-{away_goals} (Status: {match_status})")
            print(f"Total goles: {home_goals + away_goals if home_goals is not None else 'N/A'}")
            print(f"Actual goals (pick): {actual_goals}")
            print(f"Resultado pick: {result_str}")
            print(f"Profit/Loss: {profit_loss:+,.0f} CLP" if profit_loss else "Profit/Loss: N/A")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_picks())
