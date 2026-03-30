"""
Global cleanup: Delete ALL ghost matches with old-season fixture IDs (< 1000000)
and ALL orphan matches without API-Football mapping.
Only affects NS (not started) matches to preserve historical data.
"""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def cleanup():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()

    async with db._get_session() as session:
        # Step 1: Delete NS matches with old fixture IDs (< 1M) that have a duplicate
        # with a new fixture ID for the same game
        print("=" * 60)
        print("STEP 1: Delete ghost NS matches with old fixture IDs")
        print("=" * 60)

        # Get all NS matches with old fixture IDs
        r = await session.execute(text("""
            SELECT m.id, mem.external_id, m.home_team, m.away_team, m.league_name, m.fecha
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id 
                AND mem.source = 'api_football'
            WHERE m.status = 'NS' AND m.fecha > NOW()
            AND mem.external_id < 1000000
            ORDER BY m.fecha
        """))
        old_matches = r.fetchall()
        print(f"Found {len(old_matches)} NS matches with old fixture IDs\n")

        deleted_old = 0
        for m in old_matches:
            # Delete related data first (CASCADE handles mappings but not odds/picks)
            await session.execute(text(
                "DELETE FROM value_picks WHERE match_id = :mid"
            ), {'mid': str(m.id)})
            await session.execute(text(
                "DELETE FROM odds_data WHERE match_id = :mid"
            ), {'mid': str(m.id)})
            await session.execute(text(
                "DELETE FROM match_external_mappings WHERE internal_match_id = :mid"
            ), {'mid': m.id})
            await session.execute(text(
                "DELETE FROM matches WHERE id = :mid"
            ), {'mid': m.id})
            deleted_old += 1

        print(f"Deleted {deleted_old} ghost matches with old fixture IDs\n")

        # Step 2: Delete orphan NS matches (no mapping at all)
        print("=" * 60)
        print("STEP 2: Delete orphan NS matches (no mapping)")
        print("=" * 60)

        r2 = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.fecha
            FROM matches m
            WHERE m.status = 'NS' AND m.fecha > NOW()
            AND NOT EXISTS (
                SELECT 1 FROM match_external_mappings mem
                WHERE mem.internal_match_id = m.id AND mem.source = 'api_football'
            )
            ORDER BY m.fecha
        """))
        orphans = r2.fetchall()
        print(f"Found {len(orphans)} orphan NS matches\n")

        deleted_orphans = 0
        for o in orphans:
            await session.execute(text(
                "DELETE FROM value_picks WHERE match_id = :mid"
            ), {'mid': str(o.id)})
            await session.execute(text(
                "DELETE FROM odds_data WHERE match_id = :mid"
            ), {'mid': str(o.id)})
            await session.execute(text(
                "DELETE FROM matches WHERE id = :mid"
            ), {'mid': o.id})
            deleted_orphans += 1

        print(f"Deleted {deleted_orphans} orphan matches\n")

        await session.commit()

    # Verify
    async with db._get_session() as session:
        r3 = await session.execute(text("""
            SELECT COUNT(*) FROM matches WHERE status = 'NS' AND fecha > NOW()
        """))
        remaining = r3.scalar()

        r4 = await session.execute(text("""
            SELECT COUNT(*) FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id 
                AND mem.source = 'api_football'
            WHERE m.status = 'NS' AND m.fecha > NOW()
            AND mem.external_id < 1000000
        """))
        remaining_old = r4.scalar()

        r5 = await session.execute(text("""
            SELECT COUNT(*) FROM matches m
            WHERE m.status = 'NS' AND m.fecha > NOW()
            AND NOT EXISTS (
                SELECT 1 FROM match_external_mappings mem
                WHERE mem.internal_match_id = m.id AND mem.source = 'api_football'
            )
        """))
        remaining_orphans = r5.scalar()

        print("=" * 60)
        print("VERIFICATION")
        print("=" * 60)
        print(f"Remaining future NS matches: {remaining}")
        print(f"Remaining old fixture IDs: {remaining_old}")
        print(f"Remaining orphans: {remaining_orphans}")

    await db.close()

asyncio.run(cleanup())
