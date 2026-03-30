#!/usr/bin/env python3
"""
Eliminar todos los picks de hoy.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def delete_todays_picks():
    """Eliminar todos los picks de hoy."""
    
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
            
            # Contar picks de hoy
            query = text("""
                SELECT COUNT(*) 
                FROM value_picks
                WHERE match_date >= CURRENT_DATE
            """)
            
            result = await session.execute(query)
            count = result.scalar()
            
            if count == 0:
                print("\n✓ No hay picks para hoy\n")
                return
            
            print(f"\n⚠️  Se eliminarán {count} picks de hoy")
            print(f"\n¿Estás seguro? (s/n): ", end='')
            response = input().strip().lower()
            
            if response not in ['s', 'si', 'yes', 'y']:
                print("\n❌ Operación cancelada\n")
                return
            
            # Eliminar picks de hoy
            delete_query = text("""
                DELETE FROM value_picks
                WHERE match_date >= CURRENT_DATE
            """)
            
            await session.execute(delete_query)
            await session.commit()
            
            print(f"\n✓ {count} picks eliminados\n")
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(delete_todays_picks())
