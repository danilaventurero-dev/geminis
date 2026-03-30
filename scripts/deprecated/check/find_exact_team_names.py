#!/usr/bin/env python3
"""Buscar nombres exactos de equipos en la DB."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find_teams():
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
    
    # Equipos que necesitan mapeo
    teams_to_find = {
        'CA Tigre BA': 'Tigre',
        'Velez Sarsfield BA': 'Velez',
        'Independiente': 'Independiente',
        'Union Santa Fe': 'Union',
        'Newells Old Boys': 'Newells',
        'Platense': 'Platense',
        'Racing Club': 'Racing',
        'Sarmiento de Junin': 'Sarmiento'
    }
    
    print("="*80)
    print("BÚSQUEDA DE NOMBRES EXACTOS EN DB")
    print("="*80)
    
    async with db._get_session() as session:
        for new_name, keyword in teams_to_find.items():
            query = text("""
                SELECT DISTINCT team_name, league_name, match_count
                FROM (
                    SELECT home_team as team_name, league_name, COUNT(*) as match_count
                    FROM matches
                    WHERE home_team ILIKE :keyword
                    AND status = 'FT'
                    AND league_name LIKE '%Argentina%'
                    GROUP BY home_team, league_name
                    UNION
                    SELECT away_team as team_name, league_name, COUNT(*) as match_count
                    FROM matches
                    WHERE away_team ILIKE :keyword
                    AND status = 'FT'
                    AND league_name LIKE '%Argentina%'
                    GROUP BY away_team, league_name
                ) subq
                ORDER BY match_count DESC
                LIMIT 1
            """)
            
            result = await session.execute(query, {'keyword': f'%{keyword}%'})
            match = result.fetchone()
            
            print(f"\n{new_name}:")
            if match:
                print(f"  ✓ Encontrado: {match[0]} ({match[1]}) - {match[2]} partidos")
            else:
                print(f"  ✗ No encontrado")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(find_teams())
