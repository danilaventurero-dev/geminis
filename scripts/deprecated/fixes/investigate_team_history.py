"""
Investigar por qué equipos tienen pocos partidos históricos.

Comparar búsqueda por team_id vs por nombre.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

TEAMS_TO_CHECK = [
    "Bournemouth", "West Ham", "Sunderland", "Everton", "Brighton",
    "Lecce", "Burnley", "Udinese", "Manchester City", "Inter",
    "Atalanta", "Bayer Leverkusen", "Napoli", "Juventus", "Arsenal",
    "Bayern München", "Newcastle", "1899 Hoffenheim", "1. FC Heidenheim"
]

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
    
    print("=" * 80)
    print("INVESTIGACIÓN DE DATOS HISTÓRICOS POR EQUIPO")
    print("=" * 80)
    
    async with db._get_session() as session:
        for team_name in TEAMS_TO_CHECK:
            # Buscar team_id
            query = text("""
                SELECT internal_team_id, team_name, external_id
                FROM team_external_mappings
                WHERE team_name = :name
                AND source = 'api_football'
                LIMIT 1
            """)
            result = await session.execute(query, {"name": team_name})
            mapping = result.fetchone()
            
            if not mapping:
                print(f"\n❌ {team_name}: No tiene mapping")
                continue
            
            team_id = mapping[0]
            
            # Contar por team_id
            query = text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """)
            result = await session.execute(query, {"tid": team_id})
            by_id = result.scalar()
            
            # Contar por nombre
            query = text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team = :name OR away_team = :name)
                AND status = 'FT' AND home_goals IS NOT NULL
            """)
            result = await session.execute(query, {"name": team_name})
            by_name = result.scalar()
            
            # Buscar nombres alternativos en mappings
            query = text("""
                SELECT team_name FROM team_external_mappings
                WHERE internal_team_id = :tid
            """)
            result = await session.execute(query, {"tid": team_id})
            alt_names = [row[0] for row in result.fetchall()]
            
            # Contar por todos los nombres alternativos
            total_by_alt = 0
            for alt in alt_names:
                query = text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team = :name OR away_team = :name)
                    AND status = 'FT' AND home_goals IS NOT NULL
                """)
                result = await session.execute(query, {"name": alt})
                total_by_alt += result.scalar()
            
            status = "✅" if by_id >= 20 else "❌"
            print(f"\n{status} {team_name}:")
            print(f"   Por team_id: {by_id} partidos")
            print(f"   Por nombre '{team_name}': {by_name} partidos")
            if len(alt_names) > 1:
                print(f"   Nombres alternativos: {alt_names}")
                print(f"   Total por todos los nombres: {total_by_alt} partidos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
