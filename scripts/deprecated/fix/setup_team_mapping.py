#!/usr/bin/env python3
"""Crear tabla de mapeo de nombres de equipos."""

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
    
    print("Creando tabla de mapeo de nombres de equipos...")
    
    async with db._get_session() as session:
        # Crear tabla
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS team_mapping (
                id SERIAL PRIMARY KEY,
                team_name VARCHAR(255) NOT NULL,
                canonical_team_name VARCHAR(255) NOT NULL,
                source VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(team_name)
            )
        """))
        await session.commit()
        print("✓ Tabla creada")
        
        # Crear índices
        await session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_team_mapping_canonical 
            ON team_mapping(canonical_team_name)
        """))
        await session.commit()
        print("✓ Índice canonical creado")
        
        await session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_team_mapping_team_name 
            ON team_mapping(team_name)
        """))
        await session.commit()
        print("✓ Índice team_name creado")
        
        # Insertar mapeos - Liga Argentina
        await session.execute(text("""
            INSERT INTO team_mapping (team_name, canonical_team_name, source) VALUES
            ('CA Tigre BA', 'Tigre', 'the_odds_api'),
            ('Velez Sarsfield BA', 'Velez Sarsfield', 'the_odds_api'),
            ('Sarmiento de Junin', 'Sarmiento Junin', 'the_odds_api'),
            ('Independiente', 'Independiente', 'both'),
            ('Union Santa Fe', 'Union Santa Fe', 'both'),
            ('Newells Old Boys', 'Newells Old Boys', 'both'),
            ('Platense', 'Platense', 'both'),
            ('Racing Club', 'Racing Club', 'both')
            ON CONFLICT (team_name) DO NOTHING
        """))
        await session.commit()
        print("✓ Mapeos insertados")
        
        # Verificar
        result = await session.execute(text("SELECT COUNT(*) FROM team_mapping"))
        count = result.scalar()
        print(f"\n✓ Total: {count} mapeos en la tabla")
        
        # Mostrar mapeos
        result2 = await session.execute(text("""
            SELECT team_name, canonical_team_name, source
            FROM team_mapping
            ORDER BY team_name
        """))
        print("\nMapeos creados:")
        for row in result2.fetchall():
            if row[0] != row[1]:  # Solo mostrar si son diferentes
                print(f"  '{row[0]}' → '{row[1]}' ({row[2]})")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(setup_mapping())
