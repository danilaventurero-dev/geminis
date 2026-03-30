"""
Fix team_ids for today's NS matches by looking up the correct UUID
from historical FT matches in the same league using normalized names.
"""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from src.name_normalizer import normalize_name
from sqlalchemy import text

async def fix():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()

    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)

    async with db._get_session() as session:
        # Get today's NS matches
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.league_id,
                   m.home_team_id, m.away_team_id
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id
                AND mem.source = 'api_football'
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        matches = r.fetchall()

        fixed = 0
        for m in matches:
            needs_fix = False

            # Check home team
            home_ok = False
            if m.home_team_id:
                r2 = await session.execute(text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                """), {'tid': m.home_team_id, 'lid': m.league_id})
                if r2.scalar() > 0:
                    home_ok = True

            # Check away team
            away_ok = False
            if m.away_team_id:
                r3 = await session.execute(text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                """), {'tid': m.away_team_id, 'lid': m.league_id})
                if r3.scalar() > 0:
                    away_ok = True

            if home_ok and away_ok:
                continue

            # Need to fix - find correct team_id from historical matches
            home_norm = normalize_name(m.home_team)
            away_norm = normalize_name(m.away_team)

            new_home_tid = m.home_team_id
            new_away_tid = m.away_team_id

            if not home_ok:
                # Search by normalized name in historical FT matches of same league
                r4 = await session.execute(text("""
                    SELECT DISTINCT home_team_id as tid, home_team as name FROM matches
                    WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                    AND home_team_normalized = :norm AND home_team_id IS NOT NULL
                    UNION
                    SELECT DISTINCT away_team_id, away_team FROM matches
                    WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                    AND away_team_normalized = :norm AND away_team_id IS NOT NULL
                """), {'lid': m.league_id, 'norm': home_norm})
                candidates = r4.fetchall()
                
                if not candidates:
                    # Try partial match
                    # Extract key part of name (first word usually)
                    parts = home_norm.split()
                    for part in parts:
                        if len(part) >= 4:
                            r4b = await session.execute(text("""
                                SELECT DISTINCT home_team_id as tid, home_team as name, 
                                       COUNT(*) as cnt
                                FROM matches
                                WHERE league_id = :lid AND status = 'FT' 
                                AND home_goals IS NOT NULL
                                AND home_team_normalized LIKE :pattern
                                AND home_team_id IS NOT NULL
                                GROUP BY home_team_id, home_team
                                ORDER BY cnt DESC LIMIT 1
                            """), {'lid': m.league_id, 'pattern': f'%{part}%'})
                            cand = r4b.fetchone()
                            if cand:
                                candidates = [cand]
                                break

                if candidates:
                    # Pick the one with most FT matches
                    best = None
                    best_cnt = 0
                    for c in candidates:
                        r5 = await session.execute(text("""
                            SELECT COUNT(*) FROM matches
                            WHERE (home_team_id = :tid OR away_team_id = :tid)
                            AND league_id = :lid AND status = 'FT'
                        """), {'tid': c.tid, 'lid': m.league_id})
                        cnt = r5.scalar()
                        if cnt > best_cnt:
                            best = c
                            best_cnt = cnt
                    if best:
                        new_home_tid = best.tid
                        print(f"  HOME fix: '{m.home_team}' -> tid={best.tid} ('{best.name}', {best_cnt} FT)")
                else:
                    print(f"  HOME UNFIXABLE: '{m.home_team}' (norm='{home_norm}') - no candidates in league")

            if not away_ok:
                r6 = await session.execute(text("""
                    SELECT DISTINCT home_team_id as tid, home_team as name FROM matches
                    WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                    AND home_team_normalized = :norm AND home_team_id IS NOT NULL
                    UNION
                    SELECT DISTINCT away_team_id, away_team FROM matches
                    WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                    AND away_team_normalized = :norm AND away_team_id IS NOT NULL
                """), {'lid': m.league_id, 'norm': away_norm})
                candidates = r6.fetchall()

                if not candidates:
                    parts = away_norm.split()
                    for part in parts:
                        if len(part) >= 4:
                            r6b = await session.execute(text("""
                                SELECT DISTINCT away_team_id as tid, away_team as name,
                                       COUNT(*) as cnt
                                FROM matches
                                WHERE league_id = :lid AND status = 'FT'
                                AND home_goals IS NOT NULL
                                AND away_team_normalized LIKE :pattern
                                AND away_team_id IS NOT NULL
                                GROUP BY away_team_id, away_team
                                ORDER BY cnt DESC LIMIT 1
                            """), {'lid': m.league_id, 'pattern': f'%{part}%'})
                            cand = r6b.fetchone()
                            if cand:
                                candidates = [cand]
                                break

                if candidates:
                    best = None
                    best_cnt = 0
                    for c in candidates:
                        r7 = await session.execute(text("""
                            SELECT COUNT(*) FROM matches
                            WHERE (home_team_id = :tid OR away_team_id = :tid)
                            AND league_id = :lid AND status = 'FT'
                        """), {'tid': c.tid, 'lid': m.league_id})
                        cnt = r7.scalar()
                        if cnt > best_cnt:
                            best = c
                            best_cnt = cnt
                    if best:
                        new_away_tid = best.tid
                        print(f"  AWAY fix: '{m.away_team}' -> tid={best.tid} ('{best.name}', {best_cnt} FT)")
                else:
                    print(f"  AWAY UNFIXABLE: '{m.away_team}' (norm='{away_norm}') - no candidates in league")

            # Apply fix
            if new_home_tid != m.home_team_id or new_away_tid != m.away_team_id:
                print(f"  Fixing: {m.home_team} vs {m.away_team} ({m.league_name})")
                await session.execute(text("""
                    UPDATE matches SET home_team_id = :htid, away_team_id = :atid
                    WHERE id = :mid
                """), {'htid': new_home_tid, 'atid': new_away_tid, 'mid': m.id})
                fixed += 1

        await session.commit()
        print(f"\nFixed {fixed} matches")

    await db.close()

asyncio.run(fix())
