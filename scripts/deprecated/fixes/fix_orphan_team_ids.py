"""
Script para corregir team_ids huérfanos.

Encuentra team_ids en matches que no existen en team_external_mappings
y crea los mappings faltantes.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.name_normalizer import normalize_name
import structlog

logger = structlog.get_logger()

load_dotenv()


async def fix_orphans():
    """Corregir team_ids huérfanos."""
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
    
    try:
        async with db._get_session() as session:
            # Encontrar team_ids huérfanos con sus nombres
            query = text("""
                SELECT DISTINCT 
                    m.home_team_id AS team_id,
                    m.home_team AS team_name
                FROM matches m
                WHERE m.home_team_id NOT IN (
                    SELECT internal_team_id FROM team_external_mappings
                )
                UNION
                SELECT DISTINCT 
                    m.away_team_id AS team_id,
                    m.away_team AS team_name
                FROM matches m
                WHERE m.away_team_id NOT IN (
                    SELECT internal_team_id FROM team_external_mappings
                )
            """)
            
            result = await session.execute(query)
            orphans = result.fetchall()
            
            logger.info(f"Found {len(orphans)} orphan team_ids")
            
            # Crear mappings para cada huérfano
            for team_id, team_name in orphans:
                normalized_name = normalize_name(team_name)
                
                logger.info(f"Creating mapping for: {team_name} ({team_id})")
                
                # Verificar si ya existe un mapping con este normalized_name
                check_query = text("""
                    SELECT internal_team_id 
                    FROM team_external_mappings
                    WHERE source = 'legacy' 
                    AND external_id = :external_id 
                    AND season = :season
                """)
                
                check_result = await session.execute(check_query, {
                    'external_id': normalized_name,
                    'season': 2024
                })
                existing = check_result.fetchone()
                
                if existing:
                    logger.info(f"  Mapping already exists for {normalized_name}, skipping")
                    continue
                
                insert_query = text("""
                    INSERT INTO team_external_mappings 
                    (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                    VALUES (:internal_team_id, :source, :external_id, :team_name, :team_name_normalized, :season)
                """)
                
                await session.execute(insert_query, {
                    'internal_team_id': str(team_id),
                    'source': 'legacy',
                    'external_id': normalized_name,
                    'team_name': team_name,
                    'team_name_normalized': normalized_name,
                    'season': 2024
                })
            
            await session.commit()
            logger.info(f"✓ Fixed {len(orphans)} orphan team_ids")
            
    except Exception as e:
        logger.error(f"Failed to fix orphans: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(fix_orphans())
