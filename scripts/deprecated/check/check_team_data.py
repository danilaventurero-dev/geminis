#!/usr/bin/env python3
"""Verificar si hay datos de los equipos."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_teams():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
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
    await db.initialize()
    
    teams = ['Botafogo', 'Barcelona SC', 'CA Tigre BA', 'Velez Sarsfield BA', 
             'Independiente', 'Union Santa Fe']
    
    async with db._get_session() as session:
        for team in teams:
            print(f"\n{team}:")
            
            # Buscar partidos como local
            query = text("""
                SELECT COUNT(*), league_name
                FROM matches
                WHERE home_team LIKE :team AND status = 'FT'
                GROUP BY league_name
            """)
            result = await session.execute(query, {'team': f'%{team}%'})
            
            home_matches = result.fetchall()
            if home_matches:
                print("  Como local:")
                for row in home_matches:
                    print(f"    {row[1]}: {row[0]} partidos")
            
            # Buscar partidos como visitante
            query2 = text("""
                SELECT COUNT(*), league_name
                FROM matches
                WHERE away_team LIKE :team AND status = 'FT'
                GROUP BY league_name
            """)
            result2 = await session.execute(query2, {'team': f'%{team}%'})
            
            away_matches = result2.fetchall()
            if away_matches:
                print("  Como visitante:")
                for row in away_matches:
                    print(f"    {row[1]}: {row[0]} partidos")
            
            if not home_matches and not away_matches:
                print("  ✗ No hay datos históricos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_teams())
