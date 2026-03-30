#!/usr/bin/env python3
"""
Verificar nombres de ligas argentinas en picks.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_leagues():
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
    
    print('\n' + '='*80)
    print('PICKS DE LIGAS ARGENTINAS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                pick_id,
                competition,
                home_team,
                away_team,
                match_id,
                result
            FROM value_picks
            WHERE competition ILIKE '%argentina%'
            ORDER BY pick_id
        """)
        
        result = await session.execute(query)
        picks = result.fetchall()
        
        print(f"Encontrados {len(picks)} picks de ligas argentinas:\n")
        
        for pick in picks:
            print(f"Pick #{pick[0]}: {pick[1]}")
            print(f"  {pick[2]} vs {pick[3]}")
            print(f"  Match ID: {pick[4]}")
            print(f"  Resultado: {pick[5]}")
            print()
        
        # Ver qué nombres únicos hay
        query2 = text("""
            SELECT DISTINCT competition
            FROM value_picks
            WHERE competition ILIKE '%argentina%'
            ORDER BY competition
        """)
        
        result2 = await session.execute(query2)
        competitions = result2.fetchall()
        
        print(f"{'='*80}")
        print("NOMBRES ÚNICOS DE COMPETICIONES ARGENTINAS:")
        print(f"{'='*80}\n")
        
        for comp in competitions:
            print(f"  - {comp[0]}")
        
        print()
        
        # Ver en la tabla matches
        query3 = text("""
            SELECT DISTINCT league_name
            FROM matches
            WHERE league_name ILIKE '%argentina%'
            ORDER BY league_name
        """)
        
        result3 = await session.execute(query3)
        leagues = result3.fetchall()
        
        print(f"{'='*80}")
        print("NOMBRES EN TABLA MATCHES:")
        print(f"{'='*80}\n")
        
        for league in leagues:
            print(f"  - {league[0]}")
        
        print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_leagues())
