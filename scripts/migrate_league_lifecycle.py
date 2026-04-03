"""
Migration: League Lifecycle Management.

1. Create league_state enum type
2. Add league_state column to canonical_leagues (default 'active')
3. Create league_health_evaluations table
4. Data migration: map existing is_active/is_sandbox → league_state

Idempotent: uses IF NOT EXISTS guards. Safe to run multiple times.

Usage:
    py scripts/migrate_league_lifecycle.py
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


async def _create_enum(session):
    """Create league_state enum type if not exists."""
    check = await session.execute(text(
        "SELECT 1 FROM pg_type WHERE typname = 'league_state'"
    ))
    if check.fetchone():
        print("  [OK] league_state enum ya existe")
    else:
        await session.execute(text(
            "CREATE TYPE league_state AS ENUM "
            "('active', 'watchlist', 'sandbox', 'disabled')"
        ))
        print("  [+] league_state enum creado")


async def _add_league_state_column(session):
    """Add league_state column to canonical_leagues if not present."""
    check = await session.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'canonical_leagues' AND column_name = 'league_state'"
    ))
    if check.fetchone():
        print("  [OK] canonical_leagues.league_state ya existe")
    else:
        await session.execute(text(
            "ALTER TABLE canonical_leagues "
            "ADD COLUMN league_state league_state NOT NULL DEFAULT 'active'"
        ))
        print("  [+] canonical_leagues.league_state agregada")

    # Index
    idx_check = await session.execute(text(
        "SELECT indexname FROM pg_indexes "
        "WHERE tablename = 'canonical_leagues' AND indexname = 'idx_cl_league_state'"
    ))
    if idx_check.fetchone():
        print("  [OK] idx_cl_league_state ya existe")
    else:
        await session.execute(text(
            "CREATE INDEX idx_cl_league_state ON canonical_leagues(league_state)"
        ))
        print("  [+] idx_cl_league_state creado")


async def _create_evaluations_table(session):
    """Create league_health_evaluations table."""
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS league_health_evaluations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
            state_before league_state NOT NULL,
            state_after league_state NOT NULL,
            transition_reason VARCHAR(500),
            resolved_picks INT NOT NULL,
            total_matches INT NOT NULL,
            roi NUMERIC(8,4),
            brier_score NUMERIC(6,4),
            hit_rate NUMERIC(6,4),
            odds_coverage NUMERIC(6,4),
            days_inactive INT NOT NULL,
            data_integrity_score NUMERIC(6,4),
            evaluation_type VARCHAR(20) NOT NULL,
            evaluated_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """))
    print("  [OK] league_health_evaluations table")

    await session.execute(text(
        "CREATE INDEX IF NOT EXISTS idx_lhe_league "
        "ON league_health_evaluations(canonical_league_id)"
    ))
    await session.execute(text(
        "CREATE INDEX IF NOT EXISTS idx_lhe_date "
        "ON league_health_evaluations(evaluated_at)"
    ))
    print("  [OK] league_health_evaluations indexes")


async def _migrate_data(session):
    """Map existing is_active/is_sandbox to league_state.

    Logic:
    - Friendlies (slug contains 'friendlies') → disabled
    - All other leagues → active (inverted philosophy: start active, degrade by data)
    """
    # Friendlies → disabled
    r1 = await session.execute(text("""
        UPDATE canonical_leagues
        SET league_state = 'disabled'
        WHERE slug LIKE '%friendlies%'
          AND league_state != 'disabled'
    """))
    friendlies = r1.rowcount

    # Production leagues (not friendlies) → active
    # This includes former sandbox leagues — they all start active now
    r2 = await session.execute(text("""
        UPDATE canonical_leagues
        SET league_state = 'active'
        WHERE slug NOT LIKE '%friendlies%'
          AND league_state != 'active'
    """))
    activated = r2.rowcount

    print(f"  [DATA] {friendlies} friendlies → disabled")
    print(f"  [DATA] {activated} leagues → active (inverted philosophy)")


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

    print("=== Migration: League Lifecycle Management ===\n")

    async with db._get_session() as session:
        # DDL
        await _create_enum(session)
        await _add_league_state_column(session)
        await _create_evaluations_table(session)

        # Data migration
        print("\n--- Data Migration ---")
        await _migrate_data(session)

        await session.commit()

    print("\n[OK] League lifecycle migration completada")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
