"""
Clean up ALL ghost/duplicate fixtures across the entire DB.
A ghost is a match that has the same fecha+league+teams as another match
but with a different (older) fixture_id.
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

    async with db._get_session() as session:
        # Find duplicates: same fecha + league_name, different match IDs
        # The one with the higher fixture_id (newer) is the real one
        r = await session.execute(text("""
            WITH match_with_fid AS (
                SELECT m.id, m.home_team, m.away_team, m.fecha, m.league_name, m.status,
                       COALESCE(mem.external_id, m.external_id) as fixture_id,
                       m.home_team_normalized, m.away_team_normalized
                FROM matches m
                LEFT JOIN match_external_mappings mem ON mem.internal_match_id::text = m.id::text
                    AND mem.source = 'api_football'
            ),
            dupes AS (
                SELECT a.id as ghost_id, a.fixture_id as ghost_fid,
                       a.home_team as ghost_home, a.away_team as ghost_away,
                       b.id as real_id, b.fixture_id as real_fid,
                       b.home_team as real_home, b.away_team as real_away,
                       a.league_name
                FROM match_with_fid a
                JOIN match_with_fid b ON a.fecha = b.fecha
                    AND a.league_name = b.league_name
                    AND a.id != b.id
                    AND a.fixture_id < b.fixture_id
                    AND (
                        a.home_team_normalized = b.home_team_normalized
                        OR a.home_team = b.home_team
                    )
            )
            SELECT DISTINCT ghost_id, ghost_fid, ghost_home, ghost_away, 
                            real_fid, real_home, real_away, league_name
            FROM dupes
            ORDER BY league_name
        """))
        ghosts = r.fetchall()
        
        if not ghosts:
            print("No ghost fixtures found!")
            await db.close()
            return
        
        print(f"Found {len(ghosts)} ghost fixtures to delete:\n")
        
        deleted = 0
        for g in ghosts:
            print(f"  GHOST fid={g.ghost_fid}: {g.ghost_home} vs {g.ghost_away}")
            print(f"  REAL  fid={g.real_fid}: {g.real_home} vs {g.real_away} ({g.league_name})")
            
            gid = g.ghost_id
            await session.execute(text("DELETE FROM odds_data WHERE match_id = :mid"), {'mid': str(gid)})
            await session.execute(text("DELETE FROM value_picks WHERE match_id = :mid"), {'mid': str(gid)})
            await session.execute(text("DELETE FROM match_external_mappings WHERE internal_match_id::text = :mid"), {'mid': str(gid)})
            await session.execute(text("DELETE FROM matches WHERE id = :mid"), {'mid': gid})
            deleted += 1
            print()
        
        await session.commit()
        print(f"✅ Deleted {deleted} ghost fixtures")
    
    await db.close()

asyncio.run(cleanup())
