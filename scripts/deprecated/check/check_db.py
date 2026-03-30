#!/usr/bin/env python3
"""
Script para verificar qué hay en la base de datos.
"""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

async def check_database():
    """Verificar contenido de la base de datos."""
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from sqlalchemy import text
    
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
        
        print(f"\n{'='*80}")
        print("VERIFICANDO BASE DE DATOS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Contar partidos totales
            result = await session.execute(text("SELECT COUNT(*) FROM matches"))
            total_matches = result.scalar()
            print(f"Total de partidos en DB: {total_matches}")
            
            # Contar partidos por estado
            result = await session.execute(text("""
                SELECT status, COUNT(*) 
                FROM matches 
                GROUP BY status
            """))
            print("\nPartidos por estado:")
            for row in result:
                print(f"  {row[0]}: {row[1]}")
            
            # Partidos próximos (NS = Not Started)
            result = await session.execute(text("""
                SELECT 
                    DATE(m.fecha) as fecha,
                    COUNT(*) as cantidad
                FROM matches m
                WHERE m.status = 'NS'
                GROUP BY DATE(m.fecha)
                ORDER BY DATE(m.fecha)
                LIMIT 10
            """))
            
            print("\nPartidos próximos (Not Started):")
            rows = result.fetchall()
            if rows:
                for row in rows:
                    print(f"  {row[0]}: {row[1]} partidos")
            else:
                print("  No hay partidos pendientes")
            
            # Ligas disponibles
            result = await session.execute(text("""
                SELECT name, COUNT(DISTINCT m.id) as matches
                FROM leagues l
                LEFT JOIN matches m ON l.id = m.league_id
                GROUP BY l.name
                ORDER BY matches DESC
            """))
            
            print("\nLigas en la base de datos:")
            for row in result:
                print(f"  {row[0]}: {row[1]} partidos")
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_database())
