"""
Fix remaining legacy mappings WITHOUT API calls.

Strategy: For each legacy mapping, find a match the team played,
look at the match's external_id (fixture_id), and check if we already
have a numeric mapping for the same team from that fixture.

No API calls needed — all data is already in DB.
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig
from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=5))
    await db.initialize()

    async with db._get_session() as s:
        # Get all legacy mappings
        r = await s.execute(text("""
            SELECT tem.internal_team_id, tem.external_id, tem.team_name
            FROM team_external_mappings tem
            WHERE tem.external_id !~ '^[0-9]+$'
        """))
        legacy = r.fetchall()
        print(f"Legacy mappings: {len(legacy)}")

        fixed = 0
        orphan = 0

        for tid, old_ext, name in legacy:
            # Find if this team_id has matches
            r_match = await s.execute(text("""
                SELECT m.id, m.home_team_id, m.away_team_id
                FROM matches m
                WHERE m.home_team_id = :tid OR m.away_team_id = :tid
                LIMIT 1
            """), {"tid": str(tid)})
            match_row = r_match.fetchone()

            if not match_row:
                # Team has no matches — it's an orphan mapping, safe to delete
                await s.execute(text(
                    "DELETE FROM team_external_mappings WHERE internal_team_id = :tid AND external_id = :eid"
                ), {"tid": tid, "eid": old_ext})
                orphan += 1
                continue

            # Check if there's already a numeric mapping for this same team
            # by looking at other mappings with the same internal_team_id
            r_num = await s.execute(text(
                "SELECT external_id FROM team_external_mappings "
                "WHERE internal_team_id = :tid AND external_id ~ '^[0-9]+$' LIMIT 1"
            ), {"tid": str(tid)})
            num_row = r_num.fetchone()

            if num_row:
                # Already has a numeric mapping — delete the legacy one
                await s.execute(text(
                    "DELETE FROM team_external_mappings WHERE internal_team_id = :tid AND external_id = :eid"
                ), {"tid": tid, "eid": old_ext})
                fixed += 1
            # else: team has matches but no numeric mapping — needs API call (skip for now)

        await s.commit()

    # Final count
    async with db._get_session() as s:
        r = await s.execute(text(
            "SELECT COUNT(*) FROM team_external_mappings WHERE external_id !~ '^[0-9]+$'"
        ))
        remaining = r.scalar()

    print(f"Fixed (had numeric already): {fixed}")
    print(f"Orphans deleted: {orphan}")
    print(f"Remaining legacy: {remaining}")

    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
