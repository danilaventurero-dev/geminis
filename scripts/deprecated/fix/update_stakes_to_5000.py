#!/usr/bin/env python3
"""
Script para actualizar los stakes de los picks de hoy a 5000 CLP.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def update_stakes():
    """Actualizar stakes a 5000 CLP."""
    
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
        
        print("\nActualizando stakes a 5000 CLP...\n")
        
        async with db._get_session() as session:
            query = text("""
                UPDATE value_picks
                SET stake = 5000.0,
                    updated_at = CURRENT_TIMESTAMP
                WHERE DATE(match_date) = '2026-03-10'
            """)
            
            result = await session.execute(query)
            await session.commit()
            
            print(f"✓ {result.rowcount} picks actualizados a 5000 CLP\n")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(update_stakes())
