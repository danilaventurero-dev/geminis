"""Find all Tottenham team IDs and their match counts."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def diag():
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
        # Find all Tottenham entries in team_external_mappings
        r = await session.execute(text("""
            SELECT internal_team_id, external_id, team_name, team_name_normalized, season, source
            FROM team_external_mappings
            WHERE team_name ILIKE '%tottenham%' OR team_name_normalized ILIKE '%tottenham%'
            ORDER BY season, source
        """))
        mappings = r.fetchall()
        print(f"Tottenham in team_external_mappings: {len(mappings)}")
        for m in mappings:
            print(f"  id={m.internal_team_id} ext={m.external_id} name='{m.team_name}' norm='{m.team_name_normalized}' season={m.season} src={m.source}")
        print()

        # Find all distinct team_ids used for Tottenham in matches
        r2 = await session.execute(text("""
            SELECT DISTINCT home_team_id as tid, home_team as name, 'home' as role
            FROM matches WHERE home_team ILIKE '%tottenham%'
            UNION
            SELECT DISTINCT away_team_id as tid, away_team as name, 'away' as role
            FROM matches WHERE away_team ILIKE '%tottenham%'
        """))
        match_tids = r2.fetchall()
        print(f"Tottenham team_ids in matches:")
        for m in match_tids:
            # Count FT matches for this team_id
            r3 = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': m.tid})
            cnt = r3.scalar()
            
            r4 = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND league_name = 'Premier League'
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': m.tid})
            cnt_pl = r4.scalar()
            
            print(f"  tid={m.tid} name='{m.name}' role={m.role} FT_total={cnt} FT_PL={cnt_pl}")
        print()

        # Check the specific match
        r5 = await session.execute(text("""
            SELECT id, home_team, away_team, home_team_id, away_team_id, league_name
            FROM matches
            WHERE home_team ILIKE '%liverpool%' AND away_team ILIKE '%tottenham%'
            AND status = 'NS'
        """))
        ns = r5.fetchone()
        if ns:
            print(f"NS match: {ns.home_team} vs {ns.away_team}")
            print(f"  home_team_id: {ns.home_team_id}")
            print(f"  away_team_id: {ns.away_team_id}")

        # Also check Liverpool
        r6 = await session.execute(text("""
            SELECT DISTINCT home_team_id as tid, home_team as name FROM matches 
            WHERE home_team ILIKE '%liverpool%'
            UNION
            SELECT DISTINCT away_team_id, away_team FROM matches 
            WHERE away_team ILIKE '%liverpool%'
        """))
        liv_tids = r6.fetchall()
        print(f"\nLiverpool team_ids in matches:")
        for m in liv_tids:
            r7 = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND league_name = 'Premier League'
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': m.tid})
            cnt_pl = r7.scalar()
            print(f"  tid={m.tid} name='{m.name}' FT_PL={cnt_pl}")

    await db.close()

asyncio.run(diag())
