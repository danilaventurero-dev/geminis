"""
Script de validación de migración de equipos.

Validaciones:
1. Todos los matches tienen team_ids no nulos
2. Todos los team_ids existen en team_external_mappings
3. No hay mappings duplicados
4. Conteos coinciden (equipos únicos en nombres vs UUIDs)

Uso:
    py validate_team_migration.py              # Validación normal
    py validate_team_migration.py --verbose    # Validación con detalles
"""

import asyncio
import os
import sys
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
import structlog

logger = structlog.get_logger()

load_dotenv()


async def check_null_team_ids(session) -> int:
    """
    Verificar matches sin team_ids.
    
    Returns:
        Número de matches con team_ids nulos
    """
    query = text("""
        SELECT COUNT(*)
        FROM matches
        WHERE home_team_id IS NULL OR away_team_id IS NULL
    """)
    
    result = await session.execute(query)
    count = result.scalar()
    
    return count


async def check_orphan_team_ids(session) -> list:
    """
    Verificar team_ids huérfanos (no existen en mappings).
    
    Returns:
        Lista de UUIDs huérfanos
    """
    query = text("""
        SELECT DISTINCT team_id
        FROM (
            SELECT home_team_id AS team_id FROM matches WHERE home_team_id IS NOT NULL
            UNION
            SELECT away_team_id AS team_id FROM matches WHERE away_team_id IS NOT NULL
        ) AS all_team_ids
        WHERE team_id NOT IN (
            SELECT internal_team_id FROM team_external_mappings
        )
    """)
    
    result = await session.execute(query)
    orphans = [row[0] for row in result.fetchall()]
    
    return orphans


async def check_duplicate_mappings(session) -> list:
    """
    Verificar mappings duplicados.
    
    Returns:
        Lista de combinaciones duplicadas
    """
    query = text("""
        SELECT source, external_id, season, COUNT(*) as count
        FROM team_external_mappings
        GROUP BY source, external_id, season
        HAVING COUNT(*) > 1
    """)
    
    result = await session.execute(query)
    duplicates = [
        {
            'source': row[0],
            'external_id': row[1],
            'season': row[2],
            'count': row[3]
        }
        for row in result.fetchall()
    ]
    
    return duplicates


async def check_count_consistency(session) -> dict:
    """
    Verificar consistencia de conteos.
    
    Returns:
        Diccionario con conteos
    """
    # Contar equipos únicos en nombres
    name_query = text("""
        SELECT COUNT(DISTINCT team_name) FROM (
            SELECT home_team AS team_name FROM matches
            UNION
            SELECT away_team AS team_name FROM matches
        ) AS all_teams
    """)
    
    result = await session.execute(name_query)
    name_count = result.scalar()
    
    # Contar UUIDs únicos en mappings
    uuid_query = text("""
        SELECT COUNT(DISTINCT internal_team_id)
        FROM team_external_mappings
    """)
    
    result = await session.execute(uuid_query)
    uuid_count = result.scalar()
    
    return {
        'unique_names': name_count,
        'unique_uuids': uuid_count,
        'difference': abs(name_count - uuid_count)
    }


async def main(verbose: bool = False):
    """
    Ejecutar todas las validaciones.
    
    Args:
        verbose: Si True, mostrar detalles adicionales
    """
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
    
    errors = []
    
    try:
        async with db._get_session() as session:
            logger.info("=" * 60)
            logger.info("TEAM MIGRATION VALIDATION")
            logger.info("=" * 60)
            
            # Validación 1: Matches sin team_ids
            logger.info("\n1. Checking for NULL team_ids...")
            null_count = await check_null_team_ids(session)
            
            if null_count > 0:
                logger.error(f"✗ Found {null_count} matches without team_ids")
                errors.append(f"{null_count} matches without team_ids")
            else:
                logger.info("✓ All matches have team_ids")
            
            # Validación 2: Team_ids huérfanos
            logger.info("\n2. Checking for orphan team_ids...")
            orphans = await check_orphan_team_ids(session)
            
            if orphans:
                logger.error(f"✗ Found {len(orphans)} orphan team_ids")
                if verbose:
                    for orphan_id in orphans[:10]:  # Mostrar primeros 10
                        logger.error(f"  - {orphan_id}")
                    if len(orphans) > 10:
                        logger.error(f"  ... and {len(orphans) - 10} more")
                errors.append(f"{len(orphans)} orphan team_ids")
            else:
                logger.info("✓ No orphan team_ids found")
            
            # Validación 3: Mappings duplicados
            logger.info("\n3. Checking for duplicate mappings...")
            duplicates = await check_duplicate_mappings(session)
            
            if duplicates:
                logger.error(f"✗ Found {len(duplicates)} duplicate mappings")
                if verbose:
                    for dup in duplicates[:10]:
                        logger.error(f"  - {dup}")
                    if len(duplicates) > 10:
                        logger.error(f"  ... and {len(duplicates) - 10} more")
                errors.append(f"{len(duplicates)} duplicate mappings")
            else:
                logger.info("✓ No duplicate mappings found")
            
            # Validación 4: Consistencia de conteos
            logger.info("\n4. Checking count consistency...")
            counts = await check_count_consistency(session)
            
            logger.info(f"  Unique team names:  {counts['unique_names']}")
            logger.info(f"  Unique team UUIDs:  {counts['unique_uuids']}")
            logger.info(f"  Difference:         {counts['difference']}")
            
            if counts['difference'] > 0:
                logger.warning(f"⚠ Count mismatch: {counts['difference']} difference")
                # No es un error crítico, puede haber nombres normalizados iguales
            else:
                logger.info("✓ Counts match perfectly")
            
            # Resumen final
            logger.info("\n" + "=" * 60)
            logger.info("VALIDATION SUMMARY")
            logger.info("=" * 60)
            
            if errors:
                logger.error(f"✗ VALIDATION FAILED with {len(errors)} errors:")
                for error in errors:
                    logger.error(f"  - {error}")
                logger.info("=" * 60)
                return False
            else:
                logger.info("✓ ALL VALIDATIONS PASSED")
                logger.info("=" * 60)
                return True
            
    except Exception as e:
        logger.error(f"Validation failed: {e}")
        raise


if __name__ == "__main__":
    verbose = '--verbose' in sys.argv
    success = asyncio.run(main(verbose=verbose))
    sys.exit(0 if success else 1)
