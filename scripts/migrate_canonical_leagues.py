"""
Migration DDL: crear tablas de identidad canónica de ligas.

Crea las tablas:
  - canonical_leagues
  - league_source_mappings
  - league_aliases

Y agrega columna canonical_league_id (nullable FK) a matches.

Idempotente: usa IF NOT EXISTS / IF NOT EXISTS guards.
Safe to run multiple times.

Uso:
    py scripts/migrate_canonical_leagues.py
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
    # ── canonical_leagues ──────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS canonical_leagues (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        slug VARCHAR(100) NOT NULL UNIQUE,
        display_name VARCHAR(255) NOT NULL,
        country VARCHAR(100) NOT NULL,
        season_type VARCHAR(20) NOT NULL CHECK (season_type IN ('calendar', 'cross_year')),
        current_season INT NOT NULL,
        provider_current_season INT,
        season_last_checked_at TIMESTAMP,
        competition_type VARCHAR(30),
        team_type VARCHAR(20),
        importance VARCHAR(10),
        is_active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_canonical_leagues_slug
        ON canonical_leagues(slug)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_canonical_leagues_active
        ON canonical_leagues(is_active)
    """,

    # ── league_source_mappings ─────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS league_source_mappings (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
        source VARCHAR(50) NOT NULL,
        external_id INT NOT NULL,
        season INT NOT NULL,
        provider_league_name VARCHAR(255) NOT NULL,
        last_reconciled_at TIMESTAMP,
        created_at TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
        UNIQUE(source, external_id, season)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_lsm_canonical
        ON league_source_mappings(canonical_league_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_lsm_source_ext
        ON league_source_mappings(source, external_id)
    """,

    # ── league_aliases ─────────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS league_aliases (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
        alias_name VARCHAR(255) NOT NULL UNIQUE,
        source VARCHAR(50) NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_league_aliases_canonical
        ON league_aliases(canonical_league_id)
    """,
]


async def _add_canonical_league_id_to_matches(session):
    """Add canonical_league_id nullable FK column to matches if not present."""
    check = await session.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'matches' AND column_name = 'canonical_league_id'"
    ))
    if check.fetchone():
        print("  [OK] matches.canonical_league_id ya existe")
    else:
        await session.execute(text(
            "ALTER TABLE matches "
            "ADD COLUMN canonical_league_id UUID REFERENCES canonical_leagues(id)"
        ))
        print("  [+] matches.canonical_league_id agregada (UUID, nullable FK)")

    # Index on the new column
    idx_check = await session.execute(text(
        "SELECT indexname FROM pg_indexes "
        "WHERE tablename = 'matches' AND indexname = 'idx_matches_canonical_league'"
    ))
    if idx_check.fetchone():
        print("  [OK] idx_matches_canonical_league ya existe")
    else:
        await session.execute(text(
            "CREATE INDEX idx_matches_canonical_league "
            "ON matches(canonical_league_id)"
        ))
        print("  [+] idx_matches_canonical_league creado")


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

    print("=== Migration: Canonical League Identity (DDL) ===\n")

    async with db._get_session() as session:
        # 1. Create tables and indexes
        for stmt in DDL_STATEMENTS:
            label = stmt.strip().split("(")[0].strip()
            try:
                await session.execute(text(stmt))
                print(f"  [OK] {label}")
            except Exception as e:
                # IF NOT EXISTS should prevent errors, but log just in case
                print(f"  [!] {label}: {e}")

        # 2. Add canonical_league_id to matches
        await _add_canonical_league_id_to_matches(session)

        await session.commit()

    print("\n[OK] DDL migration completada")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
