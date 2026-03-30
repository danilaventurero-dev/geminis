#!/usr/bin/env python3
"""
Buscar partidos duplicados de Tigre vs Velez Sarsfield.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find_duplicates():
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
    print('BUSCAR PARTIDOS: Tigre vs Velez Sarsfield')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Buscar todos los partidos con estos equipos
        result = await session.execute(text("""
            SELECT 
                id,
                league_name,
                home_team,
                away_team,
                fecha,
                status,
                home_goals,
                away_goals,
                created_at
            FROM matches
            WHERE (home_team ILIKE '%tigre%' AND away_team ILIKE '%velez%')
            OR (home_team ILIKE '%velez%' AND away_team ILIKE '%tigre%')
            ORDER BY fecha DESC
        """))
        
        matches = result.fetchall()
        
        print(f"Encontrados {len(matches)} partidos:\n")
        
        for i, m in enumerate(matches, 1):
            print(f"{i}. {m[1]} - {m[2]} vs {m[3]}")
            print(f"   ID: {m[0]}")
            print(f"   Fecha: {m[4]}")
            print(f"   Status: {m[5]}")
            if m[6] is not None:
                print(f"   Resultado: {m[6]}-{m[7]}")
            print(f"   Creado: {m[8]}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(find_duplicates())
