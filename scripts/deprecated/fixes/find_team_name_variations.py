"""
Buscar todas las variaciones de nombres de equipos en la base de datos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    teams_to_find = ['Sassuolo', 'Werder Bremen', 'Mainz', 'Lazio']
    
    print("=" * 80)
    print("BUSCANDO VARIACIONES DE NOMBRES EN LA BASE DE DATOS")
    print("=" * 80 + "\n")
    
    async with db._get_session() as session:
        for team_search in teams_to_find:
            print(f"Buscando '{team_search}'...\n")
            
            # Buscar en team_external_mappings
            query = text("""
                SELECT DISTINCT 
                    tem.team_name,
                    tem.internal_team_id,
                    COUNT(DISTINCT m.id) as match_count
                FROM team_external_mappings tem
                LEFT JOIN matches m ON (
                    m.home_team_id = tem.internal_team_id 
                    OR m.away_team_id = tem.internal_team_id
                )
                AND m.status = 'FT'
                AND m.home_goals IS NOT NULL
                WHERE tem.team_name ILIKE :pattern
                AND tem.source = 'api_football'
                GROUP BY tem.team_name, tem.internal_team_id
                ORDER BY match_count DESC
            """)
            
            result = await session.execute(query, {'pattern': f'%{team_search}%'})
            mappings = result.fetchall()
            
            if mappings:
                print(f"  Encontrado en team_external_mappings:")
                for team_name, team_id, match_count in mappings:
                    print(f"    • '{team_name}' ({team_id}): {match_count} partidos")
            else:
                print(f"  ❌ No encontrado en team_external_mappings")
            
            # Buscar directamente en matches
            query = text("""
                SELECT DISTINCT home_team, COUNT(*) as cnt
                FROM matches
                WHERE home_team ILIKE :pattern
                AND status = 'FT'
                AND home_goals IS NOT NULL
                GROUP BY home_team
                UNION
                SELECT DISTINCT away_team, COUNT(*) as cnt
                FROM matches
                WHERE away_team ILIKE :pattern
                AND status = 'FT'
                AND home_goals IS NOT NULL
                GROUP BY away_team
                ORDER BY cnt DESC
            """)
            
            result = await session.execute(query, {'pattern': f'%{team_search}%'})
            matches = result.fetchall()
            
            if matches:
                print(f"\n  Encontrado en matches (por nombre):")
                for team_name, cnt in matches:
                    print(f"    • '{team_name}': {cnt} partidos")
            else:
                print(f"\n  ❌ No encontrado en matches")
            
            print("\n" + "-" * 80 + "\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
