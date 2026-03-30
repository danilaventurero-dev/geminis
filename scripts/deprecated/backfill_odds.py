"""
Backfill historical Over/Under odds from API-Football.

Strategy: Fetch odds by LEAGUE+SEASON (paginated) instead of per-fixture.
One request returns ~10 fixtures with odds → ~27 requests total vs ~6000.

Usage:
    py scripts/backfill_odds.py [--dry-run] [--season 2025]
    py scripts/backfill_odds.py --league 39 --season 2025

Rate limit: 0.6s between requests (~100 req/min).
"""

import asyncio
import os
import sys
import time
import argparse
import logging
from datetime import datetime, timezone

from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.api_client import APIClient
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# All tracked leagues
ALL_LEAGUES = {
    39: "Premier League",
    140: "La Liga",
    135: "Serie A",
    78: "Bundesliga",
    61: "Ligue 1",
    2: "Champions League",
    3: "Europa League",
    848: "Conference League",
    71: "Brasileirao",
    128: "Argentina",
    265: "Chile",
    239: "Colombia",
    13: "Libertadores",
    11: "Sudamericana",
}


def parse_goal_lines_from_bookmakers(bookmakers: list) -> list:
    """Extract Over/Under goal lines from API-Football bookmakers array.

    Returns list of dicts: {'line': 2.5, 'over': 1.85, 'under': 1.95, 'bookmaker': '...'}
    Uses first bookmaker that has Goals Over/Under data.
    """
    for bookmaker in bookmakers:
        bookmaker_name = bookmaker.get('name', 'Unknown')
        for bet in bookmaker.get('bets', []):
            bet_name = bet.get('name', '')
            if 'over' not in bet_name.lower() or 'under' not in bet_name.lower():
                continue

            overs, unders = {}, {}
            for v in bet.get('values', []):
                val = v.get('value', '')
                odd = v.get('odd')
                if not odd:
                    continue
                try:
                    if val.startswith('Over '):
                        overs[float(val[5:])] = float(odd)
                    elif val.startswith('Under '):
                        unders[float(val[6:])] = float(odd)
                except ValueError:
                    pass

            goal_lines = []
            for line in sorted(overs.keys()):
                if line in unders:
                    goal_lines.append({
                        'line': line, 'over': overs[line],
                        'under': unders[line], 'bookmaker': bookmaker_name,
                    })
            if goal_lines:
                return goal_lines
    return []


class OddsBackfillService:
    """Backfill odds using league+season bulk endpoint."""

    def __init__(self, db: DatabaseManager, api: APIClient, dry_run: bool = False):
        self.db = db
        self.api = api
        self.dry_run = dry_run
        self.api_calls = 0
        self.updated = 0
        self.no_match = 0
        self.no_ou = 0

    async def load_fixture_to_match_map(self, league_ext_id: int, season: int) -> dict:
        """Load mapping: API-Football fixture_id → match internal id (UUID).
        Includes ALL FT matches with xG (even those with existing odds, to update)."""
        async with self.db._get_session() as session:
            rows = await session.execute(text("""
                SELECT mem.external_id::int as fixture_id, m.id
                FROM matches m
                INNER JOIN match_external_mappings mem
                    ON mem.internal_match_id = m.id AND mem.source = 'api_football'
                INNER JOIN leagues l ON l.id = m.league_id
                WHERE m.status = 'FT'
                  AND m.home_xg IS NOT NULL
                  AND l.external_id = :league_ext_id
                  AND l.season = :season
            """), {'league_ext_id': league_ext_id, 'season': season})
            return {r[0]: r[1] for r in rows.fetchall()}

    async def update_match_odds(self, match_id, odds_over, odds_under, goal_line):
        """Update odds columns in matches table."""
        if self.dry_run:
            return
        async with self.db._get_session() as session:
            await session.execute(text("""
                UPDATE matches
                SET odds_over_25 = :ov, odds_under_25 = :un,
                    goal_line = :gl, odds_timestamp = :ts
                WHERE id = :mid
            """), {
                'mid': match_id, 'ov': odds_over, 'un': odds_under,
                'gl': goal_line, 'ts': datetime.now(timezone.utc),
            })
            await session.commit()

    async def fetch_all_pages(self, league_id: int, season: int) -> list:
        """Fetch all pages of /odds for a league+season. Returns list of fixture data."""
        all_fixtures = []
        page = 1
        total_pages = 1

        while page <= total_pages:
            self.api_calls += 1
            resp = await self.api._make_request("GET", "/odds", params={
                "league": league_id, "season": season, "page": page
            })
            data = resp.data or {}
            paging = data.get('paging', {})
            total_pages = paging.get('total', 1)
            items = data.get('response', [])
            all_fixtures.extend(items)

            logger.info(f"  Page {page}/{total_pages}: {len(items)} fixtures")
            page += 1
            await asyncio.sleep(0.6)

        return all_fixtures

    async def backfill_league(self, league_id: int, league_name: str, season: int):
        """Backfill odds for one league+season."""
        logger.info(f"\n{'='*60}")
        logger.info(f"  {league_name} (id={league_id}, season={season})")
        logger.info(f"{'='*60}")

        # 1. Load fixture→match mapping for matches needing odds
        fixture_map = await self.load_fixture_to_match_map(league_id, season)
        if not fixture_map:
            logger.info(f"  No pending matches for this league/season")
            return

        logger.info(f"  {len(fixture_map)} matches pending odds")

        # 2. Fetch all odds pages
        fixtures_data = await self.fetch_all_pages(league_id, season)
        if not fixtures_data:
            logger.info(f"  No odds available from API")
            return

        logger.info(f"  {len(fixtures_data)} fixtures with odds from API")

        # 3. Match and update
        matched = 0
        for fixture_data in fixtures_data:
            fixture_id = fixture_data.get('fixture', {}).get('id')
            if not fixture_id or fixture_id not in fixture_map:
                self.no_match += 1
                continue

            bookmakers = fixture_data.get('bookmakers', [])
            goal_lines = parse_goal_lines_from_bookmakers(bookmakers)
            if not goal_lines:
                self.no_ou += 1
                continue

            # Prefer 2.5 line, fallback to first
            line_25 = next((gl for gl in goal_lines if gl['line'] == 2.5), None)
            chosen = line_25 or goal_lines[0]

            match_id = fixture_map[fixture_id]
            await self.update_match_odds(match_id, chosen['over'], chosen['under'], chosen['line'])
            self.updated += 1
            matched += 1

            # Remove from map so we don't double-process
            del fixture_map[fixture_id]

        prefix = "[DRY RUN] " if self.dry_run else ""
        logger.info(f"  {prefix}Matched & updated: {matched}")


async def main():
    parser = argparse.ArgumentParser(description="Backfill odds from API-Football (by league)")
    parser.add_argument("--dry-run", action="store_true", help="No actualizar DB")
    parser.add_argument("--season", type=int, default=2025, help="Season (default: 2025)")
    parser.add_argument("--league", type=int, default=None, help="Single league external_id")
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()
    api = APIClient(config.api)

    try:
        service = OddsBackfillService(db, api, dry_run=args.dry_run)

        if args.league:
            name = ALL_LEAGUES.get(args.league, f"League {args.league}")
            await service.backfill_league(args.league, name, args.season)
        else:
            for lid, name in ALL_LEAGUES.items():
                await service.backfill_league(lid, name, args.season)

        prefix = "[DRY RUN] " if args.dry_run else ""
        logger.info(
            f"\n{'='*60}\n"
            f"{prefix}RESUMEN FINAL\n"
            f"  Actualizados: {service.updated}\n"
            f"  Sin match en DB: {service.no_match}\n"
            f"  Sin Over/Under: {service.no_ou}\n"
            f"  API calls: {service.api_calls}\n"
            f"{'='*60}"
        )
    finally:
        await api.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
