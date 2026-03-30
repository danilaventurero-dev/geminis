#!/usr/bin/env python3
"""
Script para ver los picks guardados y métricas de performance.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def view_picks():
    """Ver picks guardados y métricas."""
    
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
        print("PICKS GUARDADOS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Ver todos los picks
            query = text("""
                SELECT 
                    pick_id,
                    home_team,
                    away_team,
                    competition,
                    match_date,
                    goal_line,
                    bet_type,
                    xg_home,
                    xg_away,
                    opening_odds,
                    closing_odds,
                    model_probability,
                    market_probability,
                    edge,
                    stake,
                    result,
                    profit_loss,
                    clv,
                    created_at
                FROM value_picks
                ORDER BY match_date DESC, created_at DESC
            """)
            
            result = await session.execute(query)
            picks = result.fetchall()
            
            if not picks:
                print("No hay picks guardados")
                return
            
            print(f"Total de picks: {len(picks)}\n")
            
            for pick in picks:
                print(f"Pick #{pick[0]}")
                print(f"  Partido: {pick[1]} vs {pick[2]}")
                print(f"  Competición: {pick[3]}")
                print(f"  Fecha: {pick[4].strftime('%Y-%m-%d %H:%M')}")
                print(f"  Apuesta: GL{pick[5]} {pick[6].upper()}")
                print(f"  xG: Home {pick[7]:.2f}, Away {pick[8]:.2f}")
                print(f"  Cuota apertura: {pick[9]}")
                if pick[10]:
                    print(f"  Cuota cierre: {pick[10]}")
                print(f"  Prob Modelo: {pick[11]:.1%}")
                print(f"  Prob Mercado: {pick[12]:.1%}")
                print(f"  Edge: {pick[13]:.1%}")
                print(f"  Stake: {pick[14]:,.0f} CLP")
                if pick[15]:
                    print(f"  Resultado: {pick[15].upper()}")
                if pick[16] is not None:
                    print(f"  P/L: {pick[16]:+,.0f} CLP")
                if pick[17] is not None:
                    print(f"  CLV: {pick[17]:.1%}")
                print(f"  Creado: {pick[18].strftime('%Y-%m-%d %H:%M')}")
                print()
            
            # Ver métricas de performance (si hay resultados)
            perf_query = text("SELECT * FROM picks_performance")
            perf_result = await session.execute(perf_query)
            perf = perf_result.fetchone()
            
            if perf and perf[0] > 0:
                print(f"{'='*80}")
                print("MÉTRICAS DE PERFORMANCE")
                print(f"{'='*80}\n")
                print(f"Total picks: {perf[0]}")
                print(f"Ganados: {perf[1]}")
                print(f"Perdidos: {perf[2]}")
                print(f"Void: {perf[3]}")
                print(f"Hit rate: {perf[4]}%")
                print(f"Total apostado: {perf[5]:,.0f} CLP")
                print(f"Profit total: {perf[6]:+,.0f} CLP")
                print(f"ROI: {perf[7]}%")
                print(f"Profit promedio: {perf[8]:+,.0f} CLP")
                print(f"CLV promedio: {perf[9]}%")
                print(f"Edge promedio: {perf[10]}%")
                print()
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(view_picks())
