"""
Migración: Agregar columnas de lambda al modelo matches.

Agrega home_lambda, away_lambda, lambda_model_version,
lambda_season_weight, lambda_recent_weight a la tabla matches.

Uso:
    py scripts/migrate_add_lambda_columns.py
"""

import asyncio
import os
import sys

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

load_dotenv()


MIGRATION_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'matches' AND column_name = 'home_lambda'
    ) THEN
        ALTER TABLE matches ADD COLUMN home_lambda FLOAT;
        ALTER TABLE matches ADD COLUMN away_lambda FLOAT;
        ALTER TABLE matches ADD COLUMN lambda_model_version VARCHAR(20);
        ALTER TABLE matches ADD COLUMN lambda_season_weight FLOAT;
        ALTER TABLE matches ADD COLUMN lambda_recent_weight FLOAT;
        RAISE NOTICE 'Columnas lambda agregadas exitosamente.';
    ELSE
        RAISE NOTICE 'Columnas lambda ya existen, saltando migración.';
    END IF;
END $$;
"""


async def run_migration():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        # Build from individual env vars
        host = os.getenv("DB_HOST", "localhost")
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "sports_betting")
        user = os.getenv("DB_USER", "postgres")
        pwd = os.getenv("DB_PASSWORD", "root")
        database_url = f"postgresql+asyncpg://{user}:{pwd}@{host}:{port}/{name}"

    # Convertir a async URL si es necesario
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(database_url)

    async with engine.begin() as conn:
        await conn.execute(text(MIGRATION_SQL))

    await engine.dispose()
    print("Migración completada.")


if __name__ == "__main__":
    asyncio.run(run_migration())
