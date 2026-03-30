#!/usr/bin/env python3
"""
Verificar picks de hoy para entender el problema.
"""

import asyncio
import os
from datetime import date
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_todays_picks():
    """Ver todos los picks de hoy agrupados por partido."""
    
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
        
        async with db._get_session() as session:
            
            # Ver picks de hoy agrupados por partido
            query = text("""
                SELECT 
                    match_id,
                    home_team,
                    away_team,
                    goal_line,
                    bet_type,
                    edge,
                    opening_odds,
                    created_at,
                    updated_at
                FROM value_picks
                WHERE match_date >= CURRENT_DATE
                ORDER BY home_team, away_team, goal_line
            """)
            
            result = await session.execute(query)
            picks = result.fetchall()
            
            if not picks:
                print("No hay picks para hoy")
                return
            
            print(f"\n{'='*100}")
            print(f"PICKS DE HOY - AGRUPADOS POR PARTIDO")
            print(f"{'='*100}\n")
            
            current_match = None
            pick_count = 0
            
            for pick in picks:
                match_key = f"{pick[1]} vs {pick[2]}"
                
                if match_key != current_match:
                    if current_match:
                        print(f"  → Total picks para este partido: {pick_count}\n")
                    
                    current_match = match_key
                    pick_count = 0
                    print(f"🏟️  {match_key}")
                    print(f"   Match ID: {pick[0]}")
                
                pick_count += 1
                
                print(f"   {pick_count}. GL{pick[3]} {pick[4].upper()} @ {pick[6]} | Edge: {pick[5]:.1%}")
                print(f"      Created: {pick[7]} | Updated: {pick[8]}")
            
            if current_match:
                print(f"  → Total picks para este partido: {pick_count}\n")
            
            # Resumen
            print(f"{'='*100}")
            print(f"RESUMEN")
            print(f"{'='*100}\n")
            
            query = text("""
                SELECT 
                    home_team || ' vs ' || away_team as match,
                    COUNT(*) as num_picks
                FROM value_picks
                WHERE match_date >= CURRENT_DATE
                GROUP BY home_team, away_team
                ORDER BY num_picks DESC
            """)
            
            result = await session.execute(query)
            summary = result.fetchall()
            
            for row in summary:
                print(f"{row[0]}: {row[1]} picks")
            
            print(f"\nTotal picks: {len(picks)}")
            print(f"Total partidos: {len(summary)}")
            print(f"Promedio picks por partido: {len(picks) / len(summary):.1f}")
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_todays_picks())
