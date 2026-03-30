#!/usr/bin/env python3
"""Crear tabla de mapeo de league_id - versión simple."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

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
    
    async with db._get_session() as session:
        # Crear tabla
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS league_mapping (
                id SERIAL PRIMARY KEY,
                league_id UUID NOT NULL,
                canonical_league_name VARCHAR(255) NOT NULL,
                season INTEGER,
                source VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(league_id)
            )
        """))
        await session.commit()
        print("✓ Tabla creada")
        
        # Crear índices
        await session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_league_mapping_canonical 
            ON league_mapping(canonical_league_name)
        """))
        await session.commit()
        print("✓ Índice canonical creado")
        
        await session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_league_mapping_league_id 
            ON league_mapping(league_id)
        """))
        await session.commit()
        print("✓ Índice league_id creado")
        
        # Insertar mapeos
        await session.execute(text("""
            INSERT INTO league_mapping (league_id, canonical_league_name, season, source) VALUES
            ('ce30b260-843d-5650-9ca7-59e80a840116', 'Copa Libertadores', 2023, 'api_football'),
            ('38c522fb-c6d1-5207-b820-84e4bb1bb1c6', 'Copa Libertadores', 2024, 'api_football'),
            ('98cf2092-fe7a-5ff8-bedf-193b6a0d0bfc', 'Copa Libertadores', 2026, 'the_odds_api'),
            ('2166fb0c-6b78-50bd-808c-2a155decb13f', 'Liga Argentina', 2023, 'api_football'),
            ('ce032bf2-a75d-572d-92b0-90b2f868b8c6', 'Liga Argentina', 2024, 'api_football'),
            ('edb7d0a4-1bca-572b-bc9f-ed0adf21eb59', 'Liga Argentina', 2026, 'the_odds_api')
            ON CONFLICT (league_id) DO NOTHING
        """))
        await session.commit()
        print("✓ Mapeos insertados")
        
        # Verificar
        result = await session.execute(text("SELECT COUNT(*) FROM league_mapping"))
        count = result.scalar()
        print(f"\n✓ Total: {count} mapeos en la tabla")
        
        # Mostrar mapeos
        result2 = await session.execute(text("""
            SELECT canonical_league_name, COUNT(*) as variants
            FROM league_mapping
            GROUP BY canonical_league_name
        """))
        print("\nLigas canónicas:")
        for row in result2.fetchall():
            print(f"  - {row[0]}: {row[1]} variantes")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(setup_mapping())
