#!/usr/bin/env python3
"""Crear tabla de mapeo de league_id."""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

async def setup_mapping():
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
    
    print("Creando tabla de mapeo de league_id...")
    
    # Leer y ejecutar el SQL
    with open('create_league_mapping.sql', 'r', encoding='utf-8') as f:
        sql = f.read()
    
    from sqlalchemy import text
    
    async with db._get_session() as session:
        # Ejecutar cada statement por separado
        statements = [s.strip() for s in sql.split(';') if s.strip()]
        
        for statement in statements:
            if statement and not statement.startswith('--'):
                try:
                    await session.execute(text(statement))
                    await session.commit()
                    print(f"✓ Ejecutado: {statement[:50]}...")
                except Exception as e:
                    print(f"✗ Error: {e}")
                    await session.rollback()
    
    print("✓ Tabla de mapeo creada exitosamente")
    
    # Verificar
    from sqlalchemy import text
    async with db._get_session() as session:
        result = await session.execute(text("SELECT COUNT(*) FROM league_mapping"))
        count = result.scalar()
        print(f"✓ {count} mapeos insertados")
        
        result2 = await session.execute(text("SELECT * FROM league_family"))
        print("\nLigas canónicas:")
        for row in result2.fetchall():
            print(f"  - {row[0]}: {row[3]} variantes")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(setup_mapping())
