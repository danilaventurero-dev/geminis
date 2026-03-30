"""Quick check of odds data in DB."""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def check():
    config = ConfigurationManager.load()._config
    db = DatabaseManager(config.database)
    await db.initialize()
    try:
        async with db._get_session() as session:
            # 1. odds_data counts
            r = await session.execute(text(
                "SELECT COUNT(*) as total, "
                "COUNT(CASE WHEN odds_type = 'opening' THEN 1 END) as opening, "
                "COUNT(CASE WHEN odds_type = 'closing' THEN 1 END) as closing "
                "FROM odds_data"
            ))
            row = r.fetchone()
            print(f"odds_data: total={row[0]}, opening={row[1]}, closing={row[2]}")

            # 2. matches with odds columns
            r2 = await session.execute(text(
                "SELECT COUNT(*) as total, "
                "COUNT(CASE WHEN odds_over_25 IS NOT NULL THEN 1 END) as with_odds, "
                "COUNT(CASE WHEN odds_timestamp IS NOT NULL THEN 1 END) as with_ts "
                "FROM matches"
            ))
            row2 = r2.fetchone()
            print(f"matches: total={row2[0]}, with_odds_25={row2[1]}, with_odds_timestamp={row2[2]}")

            # 3. Sample odds_data
            r3 = await session.execute(text(
                "SELECT od.odds_type, od.goal_line, od.over_odds, od.under_odds, "
                "od.bookmaker, od.fetched_at, m.home_team, m.away_team, m.fecha "
                "FROM odds_data od JOIN matches m ON od.match_id = m.id "
                "ORDER BY od.fetched_at DESC LIMIT 5"
            ))
            rows = r3.fetchall()
            print(f"\nUltimas 5 odds_data:")
            for r in rows:
                print(f"  {r[6]} vs {r[7]} | {r[0]} GL{r[1]} | Over:{r[2]} Under:{r[3]} | {r[4]} | fetched:{r[5]}")

            # 4. value_bets count
            r4 = await session.execute(text("SELECT COUNT(*) FROM value_bets"))
            print(f"\nvalue_bets total: {r4.scalar()}")

            # 5. value_bets columns
            r5c = await session.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'value_bets' ORDER BY ordinal_position"
            ))
            cols = [row[0] for row in r5c.fetchall()]
            print(f"\nvalue_bets columns: {cols}")

            # 6. Recent picks
            r5 = await session.execute(text(
                "SELECT m.home_team, m.away_team, m.fecha, "
                "vb.goal_line, vb.bet_type, vb.market_odds, vb.model_probability, vb.edge, "
                "vb.actual_result, vb.closing_odds, vb.closing_line_value "
                "FROM value_bets vb "
                "JOIN matches m ON vb.match_id = m.id "
                "ORDER BY m.fecha DESC LIMIT 15"
            ))
            rows5 = r5.fetchall()
            print(f"\nUltimos 15 picks:")
            for r in rows5:
                result = r[8] or "pending"
                closing = f"closing:{r[9]}" if r[9] else "no_closing"
                clv = f"CLV:{r[10]:.3f}" if r[10] else "no_clv"
                print(f"  {r[0]} vs {r[1]} | {r[2]} | GL{r[3]} {r[4]} @{r[5]} | prob:{r[6]:.3f} edge:{r[7]:.3f} | {result} | {closing} {clv}")

            # 7. Get fixture IDs for picks
            r6 = await session.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'match_external_mappings' ORDER BY ordinal_position"
            ))
            print(f"\nmatch_external_mappings columns: {[row[0] for row in r6.fetchall()]}")

            # 6. Check if we have api_football fixture IDs for picks
            r6 = await session.execute(text(
                "SELECT COUNT(*) FROM value_bets vb "
                "JOIN match_external_mappings mem ON vb.match_id = mem.internal_id "
                "WHERE mem.source = 'api_football'"
            ))
            print(f"\nPicks con mapping API-Football: {r6.scalar()}")

    finally:
        await db.close()

asyncio.run(check())
