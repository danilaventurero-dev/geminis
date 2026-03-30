"""
Script mejorado para corregir team_ids huérfanos.

Problema: Múltiples variantes de nombres (ej: "PALMEIRAS" vs "Palmeiras") 
normalizan al mismo valor, causando conflictos en UNIQUE constraint.

Solución: Consolidar team_ids duplicados, eligiendo uno canónico y 
actualizando todas las referencias en matches.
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


async def analyze_orphans(session):
    """
    Analizar team_ids huérfanos y sus nombres.
    
    Returns:
        Lista de tuplas (team_id, team_name, normalized_name)
    """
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
        ORDER BY team_name
    """)
    
    result = await session.execute(query)
    orphans = result.fetchall()
    
    # Agregar normalized_name
    orphans_with_normalized = [
        (team_id, team_name, normalize_name(team_name))
        for team_id, team_name in orphans
    ]
    
    return orphans_with_normalized


async def find_canonical_team_id(session, normalized_name: str, season: int = 2024):
    """
    Buscar el team_id canónico para un nombre normalizado.
    
    Args:
        session: Sesión de base de datos
        normalized_name: Nombre normalizado del equipo
        season: Temporada
    
    Returns:
        UUID del team_id canónico o None
    """
    query = text("""
        SELECT internal_team_id
        FROM team_external_mappings
        WHERE team_name_normalized = :normalized_name
        AND season = :season
        LIMIT 1
    """)
    
    result = await session.execute(query, {
        'normalized_name': normalized_name,
        'season': season
    })
    
    row = result.fetchone()
    return row[0] if row else None


async def consolidate_team_ids(session, orphan_id: str, canonical_id: str):
    """
    Consolidar un team_id huérfano con su team_id canónico.
    
    Actualiza todas las referencias en matches para usar el canonical_id.
    
    Args:
        session: Sesión de base de datos
        orphan_id: UUID huérfano a reemplazar
        canonical_id: UUID canónico a usar
    """
    # Actualizar home_team_id
    update_home = text("""
        UPDATE matches
        SET home_team_id = :canonical_id
        WHERE home_team_id = :orphan_id
    """)
    
    result_home = await session.execute(update_home, {
        'canonical_id': str(canonical_id),
        'orphan_id': str(orphan_id)
    })
    
    # Actualizar away_team_id
    update_away = text("""
        UPDATE matches
        SET away_team_id = :canonical_id
        WHERE away_team_id = :orphan_id
    """)
    
    result_away = await session.execute(update_away, {
        'canonical_id': str(canonical_id),
        'orphan_id': str(orphan_id)
    })
    
    total_updated = result_home.rowcount + result_away.rowcount
    return total_updated


async def create_missing_mapping(session, team_id: str, team_name: str, 
                                 normalized_name: str, season: int = 2024):
    """
    Crear mapping faltante para un team_id huérfano.
    
    Args:
        session: Sesión de base de datos
        team_id: UUID del equipo
        team_name: Nombre original del equipo
        normalized_name: Nombre normalizado
        season: Temporada
    """
    insert_query = text("""
        INSERT INTO team_external_mappings 
        (internal_team_id, source, external_id, team_name, team_name_normalized, season)
        VALUES (:internal_team_id, :source, :external_id, :team_name, :team_name_normalized, :season)
        ON CONFLICT (source, external_id, season) DO NOTHING
    """)
    
    await session.execute(insert_query, {
        'internal_team_id': str(team_id),
        'source': 'legacy',
        'external_id': normalized_name,
        'team_name': team_name,
        'team_name_normalized': normalized_name,
        'season': season
    })


async def fix_orphans(dry_run: bool = False):
    """
    Corregir team_ids huérfanos.
    
    Estrategia:
    1. Analizar huérfanos y agrupar por nombre normalizado
    2. Para cada grupo:
       - Si existe mapping canónico: consolidar huérfanos con canónico
       - Si no existe mapping: crear mapping para el primer huérfano
    
    Args:
        dry_run: Si True, no commitear cambios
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
    
    try:
        async with db._get_session() as session:
            logger.info("=" * 60)
            logger.info("FIX ORPHAN TEAM IDS")
            logger.info("=" * 60)
            
            if dry_run:
                logger.info("DRY RUN MODE - No changes will be committed\n")
            
            # Fase 1: Analizar huérfanos
            logger.info("Phase 1: Analyzing orphan team_ids...")
            orphans = await analyze_orphans(session)
            logger.info(f"Found {len(orphans)} orphan team_ids\n")
            
            if not orphans:
                logger.info("✓ No orphans to fix")
                return
            
            # Agrupar por nombre normalizado
            orphans_by_normalized = {}
            for team_id, team_name, normalized_name in orphans:
                if normalized_name not in orphans_by_normalized:
                    orphans_by_normalized[normalized_name] = []
                orphans_by_normalized[normalized_name].append((team_id, team_name))
            
            logger.info(f"Grouped into {len(orphans_by_normalized)} unique normalized names\n")
            
            # Fase 2: Procesar cada grupo
            logger.info("Phase 2: Processing orphan groups...")
            
            stats = {
                'consolidated': 0,
                'mappings_created': 0,
                'matches_updated': 0
            }
            
            for normalized_name, group in orphans_by_normalized.items():
                logger.info(f"\nProcessing: {normalized_name}")
                logger.info(f"  Orphan variants: {[name for _, name in group]}")
                
                # Buscar mapping canónico existente
                canonical_id = await find_canonical_team_id(session, normalized_name)
                
                if canonical_id:
                    # Consolidar todos los huérfanos con el canónico
                    logger.info(f"  Found canonical mapping: {canonical_id}")
                    
                    for orphan_id, orphan_name in group:
                        logger.info(f"  Consolidating {orphan_name} ({orphan_id}) -> {canonical_id}")
                        updated = await consolidate_team_ids(session, orphan_id, canonical_id)
                        stats['consolidated'] += 1
                        stats['matches_updated'] += updated
                        logger.info(f"    Updated {updated} matches")
                else:
                    # No existe mapping canónico, crear uno para el primer huérfano
                    first_id, first_name = group[0]
                    logger.info(f"  No canonical mapping found, creating for: {first_name} ({first_id})")
                    
                    await create_missing_mapping(session, first_id, first_name, normalized_name)
                    stats['mappings_created'] += 1
                    logger.info(f"  ✓ Created mapping")
                    
                    # Consolidar el resto con el primero
                    if len(group) > 1:
                        for orphan_id, orphan_name in group[1:]:
                            logger.info(f"  Consolidating {orphan_name} ({orphan_id}) -> {first_id}")
                            updated = await consolidate_team_ids(session, orphan_id, first_id)
                            stats['consolidated'] += 1
                            stats['matches_updated'] += updated
                            logger.info(f"    Updated {updated} matches")
            
            # Commit o rollback
            if dry_run:
                await session.rollback()
                logger.info("\n✓ DRY RUN COMPLETE - Changes rolled back")
            else:
                await session.commit()
                logger.info("\n✓ FIX COMPLETE - Changes committed")
            
            # Reporte final
            logger.info("\n" + "=" * 60)
            logger.info("FIX SUMMARY")
            logger.info("=" * 60)
            logger.info(f"Orphans found:          {len(orphans)}")
            logger.info(f"Unique normalized:      {len(orphans_by_normalized)}")
            logger.info(f"Team IDs consolidated:  {stats['consolidated']}")
            logger.info(f"Mappings created:       {stats['mappings_created']}")
            logger.info(f"Matches updated:        {stats['matches_updated']}")
            logger.info("=" * 60)
            
    except Exception as e:
        logger.error(f"Fix failed: {e}")
        raise


if __name__ == "__main__":
    import sys
    dry_run = '--dry-run' in sys.argv
    asyncio.run(fix_orphans(dry_run=dry_run))
