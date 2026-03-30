#!/usr/bin/env python3
"""
Script para actualizar closing odds antes de que empiecen los partidos.
Este script debe ejecutarse justo antes del inicio de los partidos.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def update_closing_odds():
    """Actualizar closing odds de picks pendientes."""
    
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
        print("ACTUALIZANDO CLOSING ODDS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Obtener picks sin closing odds cuyo partido está por empezar
            query = text("""
                SELECT 
                    vp.pick_id,
                    vp.match_id,
                    vp.home_team,
                    vp.away_team,
                    vp.goal_line,
                    vp.bet_type,
                    vp.opening_odds,
                    vp.match_date,
                    m.status
                FROM value_picks vp
                JOIN matches m ON vp.match_id = m.id
                WHERE vp.closing_odds IS NULL
                AND vp.result IS NULL
                AND m.status IN ('NS', 'TBD')
                ORDER BY vp.match_date
            """)
            
            result = await session.execute(query)
            picks = result.fetchall()
            
            if not picks:
                print("No hay picks pendientes de actualizar closing odds")
                return
            
            print(f"Picks a actualizar: {len(picks)}\n")
            
            for pick in picks:
                pick_id = pick[0]
                match_id = pick[1]
                home_team = pick[2]
                away_team = pick[3]
                goal_line = float(pick[4])
                bet_type = pick[5]
                opening_odds = float(pick[6])
                match_date = pick[7]
                
                print(f"Pick #{pick_id}: {home_team} vs {away_team}")
                print(f"  Fecha: {match_date.strftime('%Y-%m-%d %H:%M')}")
                print(f"  Apuesta: GL{goal_line} {bet_type.upper()}")
                print(f"  Cuota apertura: {opening_odds}")
                
                # Solicitar closing odds manualmente
                while True:
                    try:
                        closing_input = input(f"  Closing odds (Enter para usar apertura {opening_odds}): ").strip()
                        
                        if not closing_input:
                            closing_odds = opening_odds
                            break
                        
                        closing_input = closing_input.replace(',', '.')
                        closing_odds = float(closing_input)
                        
                        if closing_odds >= 1.01:
                            break
                        print("  Las cuotas deben ser >= 1.01")
                    except ValueError:
                        print(f"  Error: '{closing_input}' no es válido")
                
                # Calcular CLV
                clv = (closing_odds - opening_odds) / opening_odds
                
                print(f"  Cuota cierre: {closing_odds}")
                print(f"  CLV: {clv:+.1%}")
                
                # Actualizar en base de datos
                update_query = text("""
                    UPDATE value_picks
                    SET 
                        closing_odds = :closing_odds,
                        clv = :clv,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE pick_id = :pick_id
                """)
                
                await session.execute(update_query, {
                    'closing_odds': closing_odds,
                    'clv': clv,
                    'pick_id': pick_id
                })
                
                print(f"  ✓ Actualizado\n")
            
            await session.commit()
            
            print(f"{'='*80}")
            print(f"✓ {len(picks)} CLOSING ODDS ACTUALIZADOS")
            print(f"{'='*80}\n")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(update_closing_odds())
