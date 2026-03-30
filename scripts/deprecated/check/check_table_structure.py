#!/usr/bin/env python3
"""Verificar estructura de la tabla matches."""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_structure():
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
            # Ver estructura de la tabla
            query = text("""
                SELECT 
                    column_name, 
                    data_type, 
                    is_nullable
                FROM information_schema.columns
                WHERE table_name = 'matches'
                ORDER BY ordinal_position
            """)
            
            result = await session.execute(query)
            columns = result.fetchall()
            
            print("\nESTRUCTURA DE LA TABLA 'matches':")
            print("="*60)
            for col in columns:
                print(f"{col[0]:20} {col[1]:20} Nullable: {col[2]}")
            
            # Ver un ejemplo de datos existentes
            query2 = text("""
                SELECT id, league_id, league_name, home_team, away_team
                FROM matches
                LIMIT 3
            """)
            
            result2 = await session.execute(query2)
            samples = result2.fetchall()
            
            print("\n\nEJEMPLOS DE DATOS EXISTENTES:")
            print("="*60)
            for sample in samples:
                print(f"ID: {sample[0]}")
                print(f"League ID: {sample[1]} (tipo: {type(sample[1])})")
                print(f"League Name: {sample[2]}")
                print(f"Match: {sample[3]} vs {sample[4]}")
                print("-"*60)
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_structure())
