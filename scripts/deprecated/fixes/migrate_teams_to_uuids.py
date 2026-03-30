"""
Script de migración de equipos a UUIDs.

Fases:
1. Extraer equipos únicos de matches
2. Crear mappings legacy en team_external_mappings
3. Actualizar matches con home_team_id y away_team_id
4. Reportar estadísticas

Uso:
    py migrate_teams_to_uuids.py              # Ejecutar migración
    py migrate_teams_to_uuids.py --dry-run    # Solo simular, no commitear
"""

import asyncio
import os
import sys
from uuid import uuid4
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.name_normalizer import normalize_name
import structlog

logger = structlog.get_logger()

load_dotenv()


async def extract_unique_teams(session) -> list:
    """
    Extraer todos los nombres únicos de equipos de matches.
    
    Returns:
        Lista de nombres únicos de equipos
    """
    query = text("""
        SELECT DISTINCT team_name FROM (
            SELECT home_team AS team_name FROM matches
            UNION
            SELECT away_team AS team_name FROM matches
        ) AS all_teams
        ORDER BY team_name
    """)
    
    result = await session.execute(query)
    teams = [row[0] for row in result.fetchall()]
    
    return teams



async def create_team_mappings(session, unique_teams: list, season: int = 2024) -> dict:
    """
    Crear mappings legacy para cada equipo único.
    
    Args:
        session: Sesión de base de datos
        unique_teams: Lista de nombres únicos de equipos
        season: Temporada a usar (default: 2024)
    
    Returns:
        Diccionario {nombre_normalizado: internal_team_id}
    """
    team_id_map = {}
    mappings_created = 0
    errors = []
    
    for team_name in unique_teams:
        try:
            # Generar UUID y normalizar nombre
            internal_team_id = uuid4()
            normalized_name = normalize_name(team_name)
            
            # Insertar mapping
            insert_query = text("""
                INSERT INTO team_external_mappings 
                (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                VALUES (:internal_team_id, :source, :external_id, :team_name, :team_name_normalized, :season)
                ON CONFLICT (source, external_id, season) DO NOTHING
            """)
            
            await session.execute(insert_query, {
                'internal_team_id': str(internal_team_id),
                'source': 'legacy',
                'external_id': normalized_name,
                'team_name': team_name,
                'team_name_normalized': normalized_name,
                'season': season
            })
            
            team_id_map[normalized_name] = internal_team_id
            mappings_created += 1
            
        except Exception as e:
            logger.error(f"Failed to create mapping for team '{team_name}': {e}")
            errors.append({
                'team_name': team_name,
                'error': str(e)
            })
            continue
    
    logger.info(f"Created {mappings_created} team mappings")
    if errors:
        logger.warning(f"Failed to create {len(errors)} mappings")
    
    return team_id_map


async def update_matches_with_team_ids(session, team_id_map: dict) -> tuple:
    """
    Actualizar matches con home_team_id y away_team_id.
    
    Args:
        session: Sesión de base de datos
        team_id_map: Diccionario {nombre_normalizado: internal_team_id}
    
    Returns:
        Tupla (matches_updated, matches_failed)
    """
    # Obtener total de matches
    count_query = text("SELECT COUNT(*) FROM matches")
    result = await session.execute(count_query)
    total_matches = result.scalar()
    
    logger.info(f"Updating {total_matches} matches...")
    
    matches_updated = 0
    matches_failed = 0
    batch_size = 1000
    
    for offset in range(0, total_matches, batch_size):
        # Fetch batch
        fetch_query = text("""
            SELECT id, home_team, away_team
            FROM matches
            ORDER BY id
            LIMIT :limit OFFSET :offset
        """)
        
        result = await session.execute(fetch_query, {
            'limit': batch_size,
            'offset': offset
        })
        matches = result.fetchall()
        
        for match in matches:
            match_id, home_team, away_team = match
            
            # Lookup team IDs
            home_normalized = normalize_name(home_team)
            away_normalized = normalize_name(away_team)
            
            home_team_id = team_id_map.get(home_normalized)
            away_team_id = team_id_map.get(away_normalized)
            
            if home_team_id and away_team_id:
                # Update match
                update_query = text("""
                    UPDATE matches
                    SET home_team_id = :home_team_id,
                        away_team_id = :away_team_id
                    WHERE id = :match_id
                """)
                
                await session.execute(update_query, {
                    'home_team_id': str(home_team_id),
                    'away_team_id': str(away_team_id),
                    'match_id': str(match_id)
                })
                
                matches_updated += 1
            else:
                logger.error(f"Cannot map match {match_id}: {home_team} vs {away_team}")
                matches_failed += 1
        
        # Log progress
        logger.info(f"Processed {offset + len(matches)}/{total_matches} matches")
    
    return matches_updated, matches_failed


async def main(dry_run: bool = False):
    """
    Ejecutar migración completa.
    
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
            logger.info("TEAM ID MIGRATION")
            logger.info("=" * 60)
            
            if dry_run:
                logger.info("DRY RUN MODE - No changes will be committed")
            
            # Fase 1: Extraer equipos únicos
            logger.info("\nPhase 1: Extracting unique teams...")
            unique_teams = await extract_unique_teams(session)
            logger.info(f"✓ Found {len(unique_teams)} unique teams")
            
            # Fase 2: Crear mappings
            logger.info("\nPhase 2: Creating team mappings...")
            team_id_map = await create_team_mappings(session, unique_teams)
            logger.info(f"✓ Created {len(team_id_map)} team mappings")
            
            # Fase 3: Actualizar matches
            logger.info("\nPhase 3: Updating matches with team_ids...")
            matches_updated, matches_failed = await update_matches_with_team_ids(session, team_id_map)
            logger.info(f"✓ Updated {matches_updated} matches")
            
            if matches_failed > 0:
                logger.warning(f"⚠ Failed to update {matches_failed} matches")
            
            # Commit o rollback
            if dry_run:
                await session.rollback()
                logger.info("\n✓ DRY RUN COMPLETE - Changes rolled back")
            else:
                await session.commit()
                logger.info("\n✓ MIGRATION COMPLETE - Changes committed")
            
            # Reporte final
            logger.info("\n" + "=" * 60)
            logger.info("MIGRATION SUMMARY")
            logger.info("=" * 60)
            logger.info(f"Unique teams found:     {len(unique_teams)}")
            logger.info(f"Mappings created:       {len(team_id_map)}")
            logger.info(f"Matches updated:        {matches_updated}")
            logger.info(f"Matches failed:         {matches_failed}")
            logger.info("=" * 60)
            
            return matches_failed == 0
            
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        raise


if __name__ == "__main__":
    dry_run = '--dry-run' in sys.argv
    success = asyncio.run(main(dry_run=dry_run))
    sys.exit(0 if success else 1)
