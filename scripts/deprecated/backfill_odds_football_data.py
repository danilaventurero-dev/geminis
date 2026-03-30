"""
Backfill historical Over/Under 2.5 odds from Football-Data.co.uk CSVs.

Football-Data.co.uk provides free historical odds for European leagues.
This script downloads CSVs and matches them to our DB by:
  1. Liga (API-Football external_id → Football-Data division code)
  2. Fecha (date matching with ±1 day tolerance for timezone differences)
  3. Resultado (home_goals, away_goals must match exactly)
  4. Fuzzy name matching as tiebreaker when multiple matches share date+result

IMPORTANT: This script does NOT create entities. It only updates odds on
existing matches created by API-Football (respecting data-sync-rules).

Usage:
    py scripts/backfill_odds_football_data.py [--dry-run] [--season 2425]
    py scripts/backfill_odds_football_data.py --league 39 --season 2425
"""

import asyncio
import csv
import io
import os
import sys
import argparse
import logging
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

import aiohttp
from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Mapping: API-Football league external_id → Football-Data.co.uk division code
LEAGUE_MAP = {
    39:  {"code": "E0",  "name": "Premier League"},
    140: {"code": "SP1", "name": "La Liga"},
    135: {"code": "I1",  "name": "Serie A"},
    78:  {"code": "D1",  "name": "Bundesliga"},
    61:  {"code": "F1",  "name": "Ligue 1"},
}

# Football-Data.co.uk URL pattern: mmz4281/{season_code}/{div_code}.csv
# season_code for 2024/25 = "2425", for 2023/24 = "2324"
BASE_URL = "https://www.football-data.co.uk/mmz4281/{season_code}/{div_code}.csv"


def api_football_season_to_fd_code(season: int) -> str:
    """Convert API-Football season year to Football-Data season code.
    
    API-Football: season=2025 for European leagues means the season that
    STARTS in 2025 (i.e. 2025/26, starting August 2025).
    Football-Data: "2526" for 2025/26 season.
    """
    start_year = season       # 2025 → starts 2025
    end_year = season + 1     # ends 2026
    return f"{start_year % 100:02d}{end_year % 100:02d}"


def fuzzy_team_match(name_a: str, name_b: str) -> float:
    """Calculate similarity ratio between two team names.
    
    Handles common abbreviation patterns:
    - "Man United" vs "Manchester United"
    - "Nott'm Forest" vs "Nottingham Forest"
    - "M'gladbach" vs "Borussia Monchengladbach"
    """
    # Normalize: lowercase, strip whitespace
    a = name_a.lower().strip()
    b = name_b.lower().strip()
    
    # Direct match
    if a == b:
        return 1.0
    
    # Check if one contains the other
    if a in b or b in a:
        return 0.85
    
    # SequenceMatcher for fuzzy comparison
    return SequenceMatcher(None, a, b).ratio()


def parse_fd_date(date_str: str) -> datetime:
    """Parse Football-Data date format (dd/mm/yyyy or dd/mm/yy)."""
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    raise ValueError(f"Cannot parse date: {date_str}")


async def download_csv(session: aiohttp.ClientSession, url: str) -> list[dict]:
    """Download and parse a Football-Data CSV file."""
    logger.info(f"Downloading {url}")
    async with session.get(url) as resp:
        if resp.status != 200:
            logger.warning(f"HTTP {resp.status} for {url}")
            return []
        content = await resp.text(encoding='utf-8', errors='replace')
    
    # Parse CSV
    reader = csv.DictReader(io.StringIO(content))
    rows = []
    for row in reader:
        # Skip empty rows (Football-Data sometimes has trailing empty lines)
        if not row.get('Date') or not row.get('HomeTeam'):
            continue
        rows.append(row)
    
    logger.info(f"  Parsed {len(rows)} matches from CSV")
    return rows


def extract_odds_from_row(row: dict) -> dict | None:
    """Extract Over/Under 2.5 closing odds from a CSV row.
    
    Priority: closing Bet365 > closing average > opening Bet365 > opening average.
    Returns dict with 'over', 'under' or None if no odds available.
    """
    # Try closing odds first (more representative of true market price)
    odds_pairs = [
        ('B365C>2.5', 'B365C<2.5'),   # Closing Bet365
        ('AvgC>2.5',  'AvgC<2.5'),    # Closing market average
        ('B365>2.5',  'B365<2.5'),     # Opening Bet365
        ('Avg>2.5',   'Avg<2.5'),      # Opening market average
        ('P>2.5',     'P<2.5'),        # Pinnacle
    ]
    
    for over_col, under_col in odds_pairs:
        over_str = row.get(over_col, '').strip()
        under_str = row.get(under_col, '').strip()
        if over_str and under_str:
            try:
                over = float(over_str)
                under = float(under_str)
                if over > 1.0 and under > 1.0:  # Sanity check
                    return {'over': over, 'under': under}
            except ValueError:
                continue
    
    return None


class FootballDataBackfillService:
    """Backfill odds from Football-Data.co.uk CSVs into existing matches."""

    def __init__(self, db: DatabaseManager, dry_run: bool = False):
        self.db = db
        self.dry_run = dry_run
        self.stats = {
            'total_csv_rows': 0,
            'matched': 0,
            'already_has_odds': 0,
            'no_match': 0,
            'no_odds_in_csv': 0,
            'ambiguous': 0,
        }

    async def load_db_matches(self, league_ext_id: int, season: int) -> list[dict]:
        """Load FT matches from DB for a league+season.
        
        Only loads matches that have API-Football mapping (our source of truth).
        Returns list of dicts with match info for matching.
        """
        async with self.db._get_session() as session:
            rows = await session.execute(text("""
                SELECT m.id, m.fecha, m.home_team, m.away_team,
                       m.home_goals, m.away_goals,
                       m.odds_over_25, m.odds_under_25
                FROM matches m
                INNER JOIN match_external_mappings mem
                    ON mem.internal_match_id = m.id AND mem.source = 'api_football'
                INNER JOIN leagues l ON l.id = m.league_id
                WHERE m.status = 'FT'
                  AND l.external_id = :league_ext_id
                  AND l.season = :season
                  AND m.home_goals IS NOT NULL
                ORDER BY m.fecha ASC
            """), {'league_ext_id': league_ext_id, 'season': season})
            
            matches = []
            for r in rows.fetchall():
                matches.append({
                    'id': r[0],
                    'fecha': r[1],
                    'home_team': r[2],
                    'away_team': r[3],
                    'home_goals': r[4],
                    'away_goals': r[5],
                    'has_odds': r[6] is not None,
                })
            return matches

    def match_csv_to_db(self, csv_rows: list[dict], db_matches: list[dict]) -> list[tuple]:
        """Match CSV rows to DB matches using date + result + fuzzy names.
        
        Strategy:
        1. Group DB matches by (date, home_goals, away_goals)
        2. For each CSV row, find candidates with same date±1day and same result
        3. If exactly 1 candidate → match
        4. If multiple candidates → use fuzzy name matching to pick best
        5. If 0 candidates → no match
        
        Returns list of (db_match, csv_row) tuples.
        """
        # Build index: (date_str, home_goals, away_goals) → [db_matches]
        # Use date as YYYY-MM-DD string for grouping
        db_index = {}
        for m in db_matches:
            fecha = m['fecha']
            # DB stores in UTC; Football-Data uses local time
            # Try the exact date and ±1 day to handle timezone differences
            for delta in [0, -1, 1]:
                d = (fecha + timedelta(days=delta)).strftime('%Y-%m-%d')
                key = (d, m['home_goals'], m['away_goals'])
                db_index.setdefault(key, []).append(m)
        
        matched_pairs = []
        matched_db_ids = set()  # Prevent double-matching
        
        for csv_row in csv_rows:
            try:
                csv_date = parse_fd_date(csv_row['Date'])
                csv_home_goals = int(csv_row.get('FTHG', -1))
                csv_away_goals = int(csv_row.get('FTAG', -1))
            except (ValueError, KeyError):
                continue
            
            date_str = csv_date.strftime('%Y-%m-%d')
            key = (date_str, csv_home_goals, csv_away_goals)
            
            candidates = [
                m for m in db_index.get(key, [])
                if m['id'] not in matched_db_ids
            ]
            
            if not candidates:
                self.stats['no_match'] += 1
                continue
            
            if len(candidates) == 1:
                best = candidates[0]
            else:
                # Multiple candidates with same date+result → fuzzy match
                csv_home = csv_row.get('HomeTeam', '')
                csv_away = csv_row.get('AwayTeam', '')
                
                scored = []
                for c in candidates:
                    home_sim = fuzzy_team_match(csv_home, c['home_team'])
                    away_sim = fuzzy_team_match(csv_away, c['away_team'])
                    scored.append((home_sim + away_sim, c))
                
                scored.sort(key=lambda x: x[0], reverse=True)
                best_score = scored[0][0]
                
                if best_score < 0.4:
                    # Too low similarity, skip
                    self.stats['ambiguous'] += 1
                    continue
                
                best = scored[0][1]
            
            matched_pairs.append((best, csv_row))
            matched_db_ids.add(best['id'])
        
        return matched_pairs

    async def update_match_odds(self, match_id, odds_over: float, odds_under: float):
        """Update odds columns in matches table."""
        if self.dry_run:
            return
        async with self.db._get_session() as session:
            await session.execute(text("""
                UPDATE matches
                SET odds_over_25 = :ov, odds_under_25 = :un,
                    goal_line = 2.5, odds_timestamp = :ts
                WHERE id = :mid
            """), {
                'mid': match_id, 'ov': odds_over, 'un': odds_under,
                'ts': datetime.now(timezone.utc),
            })
            await session.commit()

    async def backfill_league(
        self,
        http_session: aiohttp.ClientSession,
        league_ext_id: int,
        league_info: dict,
        season_code: str,
        api_season: int,
    ):
        """Backfill odds for one league from Football-Data CSV."""
        div_code = league_info['code']
        league_name = league_info['name']
        
        logger.info(f"\n{'='*60}")
        logger.info(f"  {league_name} (API-Football id={league_ext_id}, FD code={div_code})")
        logger.info(f"{'='*60}")
        
        # 1. Download CSV
        url = BASE_URL.format(season_code=season_code, div_code=div_code)
        csv_rows = await download_csv(http_session, url)
        if not csv_rows:
            logger.info("  No CSV data available")
            return
        
        self.stats['total_csv_rows'] += len(csv_rows)
        
        # 2. Load DB matches
        db_matches = await self.load_db_matches(league_ext_id, api_season)
        logger.info(f"  {len(db_matches)} FT matches in DB, {len(csv_rows)} rows in CSV")
        
        if not db_matches:
            logger.info("  No matches in DB for this league/season")
            return
        
        # 3. Match CSV → DB
        pairs = self.match_csv_to_db(csv_rows, db_matches)
        logger.info(f"  {len(pairs)} matches paired")
        
        # 4. Update odds
        updated = 0
        skipped_has_odds = 0
        skipped_no_csv_odds = 0
        
        for db_match, csv_row in pairs:
            # Extract odds from CSV
            odds = extract_odds_from_row(csv_row)
            if not odds:
                skipped_no_csv_odds += 1
                self.stats['no_odds_in_csv'] += 1
                continue
            
            # Skip if already has odds (don't overwrite API-Football odds)
            if db_match['has_odds']:
                skipped_has_odds += 1
                self.stats['already_has_odds'] += 1
                continue
            
            await self.update_match_odds(db_match['id'], odds['over'], odds['under'])
            updated += 1
            self.stats['matched'] += 1
            
            if updated <= 3:
                csv_home = csv_row.get('HomeTeam', '?')
                csv_away = csv_row.get('AwayTeam', '?')
                logger.info(
                    f"    ✅ {db_match['home_team']} vs {db_match['away_team']} "
                    f"← FD: {csv_home} vs {csv_away} "
                    f"| O/U 2.5: {odds['over']}/{odds['under']}"
                )
        
        prefix = "[DRY RUN] " if self.dry_run else ""
        logger.info(
            f"  {prefix}Updated: {updated}, "
            f"Already had odds: {skipped_has_odds}, "
            f"No odds in CSV: {skipped_no_csv_odds}"
        )


async def main():
    parser = argparse.ArgumentParser(
        description="Backfill Over/Under 2.5 odds from Football-Data.co.uk"
    )
    parser.add_argument("--dry-run", action="store_true", help="No actualizar DB")
    parser.add_argument(
        "--season", type=str, default=None,
        help="Football-Data season code (e.g. '2425' for 2024/25). "
             "If not provided, auto-calculated from --api-season"
    )
    parser.add_argument(
        "--api-season", type=int, default=2025,
        help="API-Football season year (default: 2025 = 2024/25 European)"
    )
    parser.add_argument(
        "--league", type=int, default=None,
        help="Single league API-Football external_id (e.g. 39 for Premier League)"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Overwrite existing odds (by default, skips matches that already have odds)"
    )
    args = parser.parse_args()
    
    # Determine season code
    if args.season:
        season_code = args.season
    else:
        season_code = api_football_season_to_fd_code(args.api_season)
    
    logger.info(f"Season code: {season_code} (API-Football season: {args.api_season})")
    
    # Init DB
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()
    
    try:
        service = FootballDataBackfillService(db, dry_run=args.dry_run)
        
        # If --force, don't skip matches with existing odds
        if args.force:
            # Monkey-patch: make has_odds always False
            original_load = service.load_db_matches
            async def load_force(league_ext_id, season):
                matches = await original_load(league_ext_id, season)
                for m in matches:
                    m['has_odds'] = False
                return matches
            service.load_db_matches = load_force
        
        async with aiohttp.ClientSession() as http_session:
            if args.league:
                if args.league not in LEAGUE_MAP:
                    logger.error(
                        f"League {args.league} not available in Football-Data.co.uk. "
                        f"Available: {list(LEAGUE_MAP.keys())}"
                    )
                    return
                await service.backfill_league(
                    http_session, args.league, LEAGUE_MAP[args.league],
                    season_code, args.api_season,
                )
            else:
                for lid, info in LEAGUE_MAP.items():
                    await service.backfill_league(
                        http_session, lid, info, season_code, args.api_season,
                    )
        
        prefix = "[DRY RUN] " if args.dry_run else ""
        logger.info(
            f"\n{'='*60}\n"
            f"{prefix}RESUMEN FINAL\n"
            f"  CSV rows procesados: {service.stats['total_csv_rows']}\n"
            f"  Odds actualizados:   {service.stats['matched']}\n"
            f"  Ya tenían odds:      {service.stats['already_has_odds']}\n"
            f"  Sin match en DB:     {service.stats['no_match']}\n"
            f"  Sin odds en CSV:     {service.stats['no_odds_in_csv']}\n"
            f"  Ambiguos (skip):     {service.stats['ambiguous']}\n"
            f"{'='*60}"
        )
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
