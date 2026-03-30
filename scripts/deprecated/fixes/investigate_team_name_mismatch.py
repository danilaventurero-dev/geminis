"""
Investigar si los equipos con 0 partidos tienen datos con nombres diferentes.

Buscar variaciones de nombres en la base de datos.
"""

import asyncio
import os
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository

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
    
    repository = ExternalIdMappingRepository(db)
    mapper = ExternalIdMapper(repository)
    
    # Calcular domingo
    today_chile = get_chile_today()
    sunday_chile = today_chile + timedelta(days=2)
    start_utc, end_utc = get_chile_day_range_utc(sunday_chile)
    
    print("=" * 80)
    print("INVESTIGACIÓN DE NOMBRES DE EQUIPOS")
    print("=" * 80)
    
    # Equipos problemáticos conocidos
    problem_teams = [
        "Hellas Verona", "Genoa", "Pisa", "Cagliari", "Sassuolo", 
        "Fulham", "Leeds", "Como", "Union Berlin", "Werder Bremen",
        "Crystal Palace", "Nottingham Forest", "SC Freiburg", "Remo"
    ]
    
    async with db._get_session() as session:
        for team_name in problem_teams:
            print(f"\n{'='*80}")
            print(f"Equipo: {team_name}")
            print(f"{'='*80}")
            
            # Buscar team_id del equipo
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
                print(f"❌ No tiene mapping en team_external_mappings")
                
                # Buscar nombres similares
                query = text("""
                    SELECT team_name, COUNT(*) as count
                    FROM team_external_mappings
                    WHERE team_name ILIKE :pattern
                    GROUP BY team_name
                    ORDER BY count DESC
                    LIMIT 5
                """)
                result = await session.execute(query, {"pattern": f"%{team_name.split()[0]}%"})
                similar = result.fetchall()
                
                if similar:
                    print(f"Nombres similares en mappings:")
                    for name, count in similar:
                        print(f"  - {name} ({count} mappings)")
                
                continue
            
            team_id, mapped_name, external_id = mapping
            print(f"✅ Mapping encontrado: {mapped_name} (external_id={external_id})")
            
            # Contar partidos por team_id
            query = text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """)
            result = await session.execute(query, {"tid": team_id})
            by_id = result.scalar()
            print(f"Partidos por team_id: {by_id}")
            
            # Buscar todos los nombres asociados a este team_id
            query = text("""
                SELECT DISTINCT team_name
                FROM team_external_mappings
                WHERE internal_team_id = :tid
            """)
            result = await session.execute(query, {"tid": team_id})
            all_names = [row[0] for row in result.fetchall()]
            print(f"Nombres en mappings: {all_names}")
            
            # Buscar partidos por cada nombre
            for name in all_names:
                query = text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team = :name OR away_team = :name)
                    AND status = 'FT' AND home_goals IS NOT NULL
                """)
                result = await session.execute(query, {"name": name})
                count = result.scalar()
                if count > 0:
                    print(f"  - '{name}': {count} partidos")
            
            # Buscar variaciones comunes del nombre
            variations = [
                team_name,
                f"{team_name} FC",
                f"FC {team_name}",
                f"{team_name.split()[0]}",  # Primera palabra
            ]
            
            print(f"\nBuscando variaciones del nombre en matches:")
            for var in variations:
                query = text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team ILIKE :name OR away_team ILIKE :name)
                    AND status = 'FT' AND home_goals IS NOT NULL
                """)
                result = await session.execute(query, {"name": var})
                count = result.scalar()
                if count > 0:
                    print(f"  - '{var}': {count} partidos")
    
    await db.close()
    
    print("\n" + "=" * 80)
    print("ANÁLISIS COMPLETADO")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
