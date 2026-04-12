"""
Migration DDL: crear tablas de identidad canónica de equipos.

Crea las tablas:
  - canonical_teams
  - team_source_mappings
  - team_aliases

Idempotente: usa IF NOT EXISTS guards.
Safe to run multiple times.

Uso:
    py scripts/migrate_canonical_teams.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text


DDL_STATEMENTS = [
    # ── canonical_teams ────────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS canonical_teams (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        slug VARCHAR(150) NOT NULL UNIQUE,
        display_name VARCHAR(255) NOT NULL,
        country VARCHAR(100) NOT NULL,
        is_active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_canonical_teams_slug
        ON canonical_teams(slug)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_canonical_teams_country
        ON canonical_teams(country)
    """,

    # ── team_source_mappings ───────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS team_source_mappings (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        canonical_team_id UUID NOT NULL REFERENCES canonical_teams(id),
        source VARCHAR(50) NOT NULL,
        external_id VARCHAR(50) NOT NULL,
        season INT NOT NULL,
        provider_team_name VARCHAR(255) NOT NULL,
        provider_team_name_normalized VARCHAR(255) NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
        UNIQUE(source, external_id, season)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_tsm_canonical
        ON team_source_mappings(canonical_team_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_tsm_source_ext
        ON team_source_mappings(source, external_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_tsm_normalized
        ON team_source_mappings(provider_team_name_normalized)
    """,

    # ── team_aliases ───────────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS team_aliases (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        canonical_team_id UUID NOT NULL REFERENCES canonical_teams(id),
        alias_name VARCHAR(255) NOT NULL,
        alias_name_normalized VARCHAR(255) NOT NULL UNIQUE,
        source VARCHAR(50) NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_team_aliases_canonical
        ON team_aliases(canonical_team_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_team_aliases_normalized
        ON team_aliases(alias_name_normalized)
    """,
]


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1,
        max_pool_size=3,
    ))
    await db.initialize()

    print("=== Migration: Canonical Team Identity (DDL) ===\n")

    async with db._get_session() as session:
        for stmt in DDL_STATEMENTS:
            label = stmt.strip().split("(")[0].strip()
            try:
                await session.execute(text(stmt))
                print(f"  [OK] {label}")
            except Exception as e:
                print(f"  [!] {label}: {e}")

        await session.commit()

    print("\n[OK] DDL migration completada")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
