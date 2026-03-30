"""
Script para ejecutar la migración de schema de team_external_mappings.

Este script crea la tabla team_external_mappings y agrega las columnas
home_team_id y away_team_id a la tabla matches.
"""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
import structlog

logger = structlog.get_logger()

load_dotenv()


async def run_migration():
    """Ejecutar migración de schema."""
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
            logger.info("Starting schema migration...")
            
            # Leer archivo SQL
            with open('migrations/create_team_external_mappings.sql', 'r', encoding='utf-8') as f:
                sql_content = f.read()
            
            # Limpiar comentarios y dividir en statements
            lines = []
            for line in sql_content.split('\n'):
                # Ignorar líneas de comentarios
                if line.strip().startswith('--'):
                    continue
                # Ignorar comentarios inline
                if '--' in line:
                    line = line[:line.index('--')]
                lines.append(line)
            
            clean_sql = '\n'.join(lines)
            
            # Dividir en statements individuales (separados por ;)
            statements = [s.strip() for s in clean_sql.split(';') if s.strip()]
            
            # Ejecutar cada statement
            for i, statement in enumerate(statements, 1):
                if statement:
                    logger.info(f"Executing statement {i}/{len(statements)}")
                    try:
                        await session.execute(text(statement))
                    except Exception as e:
                        logger.error(f"Failed to execute statement {i}: {e}")
                        logger.error(f"Statement: {statement[:200]}...")
                        raise
            
            await session.commit()
            logger.info("✓ Schema migration completed successfully")
            
            # Verificar que las tablas e índices se crearon
            logger.info("Verifying schema changes...")
            
            # Verificar tabla team_external_mappings
            result = await session.execute(text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'team_external_mappings'
                )
            """))
            table_exists = result.scalar()
            
            if table_exists:
                logger.info("✓ Table team_external_mappings created")
            else:
                logger.error("✗ Table team_external_mappings NOT created")
                return False
            
            # Verificar columnas en matches
            result = await session.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'matches' 
                AND column_name IN ('home_team_id', 'away_team_id')
            """))
            columns = [row[0] for row in result.fetchall()]
            
            if 'home_team_id' in columns and 'away_team_id' in columns:
                logger.info("✓ Columns home_team_id and away_team_id added to matches")
            else:
                logger.error(f"✗ Columns not added. Found: {columns}")
                return False
            
            # Verificar índices
            result = await session.execute(text("""
                SELECT indexname 
                FROM pg_indexes 
                WHERE tablename = 'team_external_mappings'
            """))
            indexes = [row[0] for row in result.fetchall()]
            
            logger.info(f"✓ Created {len(indexes)} indexes on team_external_mappings")
            
            result = await session.execute(text("""
                SELECT indexname 
                FROM pg_indexes 
                WHERE tablename = 'matches' 
                AND indexname LIKE '%team_id%'
            """))
            match_indexes = [row[0] for row in result.fetchall()]
            
            logger.info(f"✓ Created {len(match_indexes)} indexes on matches for team_ids")
            
            return True
            
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(run_migration())
