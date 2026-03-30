"""
Odds Fetcher with multi-source strategy.

Orchestrates odds fetching from multiple sources (scrapers) with fallback logic.
Stores fetched odds in database.
"""

import logging
from typing import List, Tuple, Optional
from datetime import datetime
from statistics import median

from src.workflow.models import OddsData
from src.workflow.betsson_scraper import BetssonScraper
from src.database_manager import DatabaseManager
from src.db_models import Base
from sqlalchemy import text


logger = logging.getLogger(__name__)


class OddsFetcher:
    """
    Odds fetcher with multi-source scraping strategy.
    
    Fetches odds from multiple scrapers with fallback logic.
    Stores odds in odds_data table.
    """
    
    def __init__(self, db_manager: DatabaseManager, logger_instance: logging.Logger, 
                 config: dict):
        """
        Initialize odds fetcher.
        
        Args:
            db_manager: Database manager instance
            logger_instance: Logger for this fetcher
            config: Configuration dict with scraper settings
        """
        self.db = db_manager
        self.logger = logger_instance
        self.config = config
        
        # Initialize scrapers
        scraper_config = config.get('scraper', {})
        self.scrapers = {
            'betsson': BetssonScraper(logger_instance, scraper_config)
            # Future: 'bet365': Bet365Scraper(logger_instance, scraper_config),
        }
        
        self.primary_scraper = scraper_config.get('primary', 'betsson')
    
    async def fetch_opening_odds(self, match_id: str, home_team: str, 
                                 away_team: str, match_date: datetime,
                                 competition: str) -> List[OddsData]:
        """
        Fetch opening odds using scraping strategy.
        
        Strategy:
        1. Try primary scraper (e.g., Betsson)
        2. If fails, try fallback scrapers (if configured)
        3. If all fail, return empty list and log for manual input
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name
        
        Returns:
            List of OddsData objects, one per goal line
        """
        # Try primary scraper
        try:
            scraper = self.scrapers[self.primary_scraper]
            odds_data = scraper.scrape_odds(match_id, home_team, away_team, 
                                           match_date, competition)
            if odds_data:
                self.logger.info(
                    f"Fetched odds from {self.primary_scraper} for match {match_id} "
                    f"({home_team} vs {away_team})"
                )
                # Store in database
                await self._store_odds(odds_data)
                return odds_data
        except Exception as e:
            self.logger.warning(
                f"Primary scraper {self.primary_scraper} failed for match {match_id}: {e}"
            )
        
        # Try fallback scrapers
        for scraper_name, scraper in self.scrapers.items():
            if scraper_name == self.primary_scraper:
                continue  # Already tried
            
            try:
                odds_data = scraper.scrape_odds(match_id, home_team, away_team,
                                               match_date, competition)
                if odds_data:
                    self.logger.info(
                        f"Fetched odds from fallback {scraper_name} for match {match_id}"
                    )
                    # Store in database
                    await self._store_odds(odds_data)
                    return odds_data
            except Exception as e:
                self.logger.warning(
                    f"Fallback scraper {scraper_name} failed for match {match_id}: {e}"
                )
        
        # All scrapers failed
        self.logger.error(
            f"No odds available for match {match_id} ({home_team} vs {away_team}) - "
            f"manual input required"
        )
        return []
    
    async def fetch_closing_odds(self, match_id: str, home_team: str,
                                 away_team: str, match_date: datetime,
                                 competition: str) -> List[OddsData]:
        """
        Fetch closing odds within 15 minutes of kickoff.
        
        Uses same scraping strategy as opening odds but marks as 'closing'.
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name
        
        Returns:
            List of OddsData objects, one per goal line
        """
        odds_data = await self.fetch_opening_odds(match_id, home_team, away_team,
                                                  match_date, competition)
        
        # Mark as closing odds
        for odds in odds_data:
            odds.odds_type = 'closing'
        
        # Store closing odds
        if odds_data:
            await self._store_odds(odds_data)
        
        return odds_data
    
    async def fetch_consensus_odds(self, match_id: str, home_team: str,
                                   away_team: str, match_date: datetime,
                                   competition: str) -> List[OddsData]:
        """
        Fetch odds from multiple scrapers and calculate consensus (median).
        
        Optional enhancement for Phase 2.
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name
        
        Returns:
            List of OddsData objects with consensus odds
        """
        all_odds = []
        
        for scraper_name, scraper in self.scrapers.items():
            try:
                odds_data = scraper.scrape_odds(match_id, home_team, away_team,
                                               match_date, competition)
                if odds_data:
                    all_odds.append((scraper_name, odds_data))
                    self.logger.info(f"Fetched odds from {scraper_name} for consensus")
            except Exception as e:
                self.logger.warning(f"Scraper {scraper_name} failed for consensus: {e}")
        
        if not all_odds:
            self.logger.error(f"No odds available from any scraper for match {match_id}")
            return []
        
        # Calculate consensus (median odds per goal line)
        consensus_odds = self._calculate_consensus(all_odds, match_id)
        
        # Store consensus odds
        if consensus_odds:
            await self._store_odds(consensus_odds)
        
        return consensus_odds
    
    def _calculate_consensus(self, all_odds: List[Tuple[str, List[OddsData]]], 
                            match_id: str) -> List[OddsData]:
        """
        Calculate median odds from multiple sources.
        
        Groups odds by goal line and calculates median for over/under odds.
        
        Args:
            all_odds: List of (scraper_name, odds_data_list) tuples
            match_id: Match identifier
        
        Returns:
            List of OddsData with consensus odds
        """
        # Group by goal line
        goal_line_groups = {}
        
        for scraper_name, odds_list in all_odds:
            for odds in odds_list:
                gl = odds.goal_line
                if gl not in goal_line_groups:
                    goal_line_groups[gl] = {
                        'over_odds': [],
                        'under_odds': [],
                        'bookmakers': []
                    }
                goal_line_groups[gl]['over_odds'].append(odds.over_odds)
                goal_line_groups[gl]['under_odds'].append(odds.under_odds)
                goal_line_groups[gl]['bookmakers'].append(scraper_name)
        
        # Calculate median for each goal line
        consensus_odds = []
        for goal_line, data in goal_line_groups.items():
            median_over = median(data['over_odds'])
            median_under = median(data['under_odds'])
            bookmakers = ', '.join(set(data['bookmakers']))
            
            odds_data = OddsData(
                match_id=match_id,
                goal_line=goal_line,
                over_odds=median_over,
                under_odds=median_under,
                bookmaker=f'Consensus ({bookmakers})',
                odds_type='opening',
                fetched_at=datetime.utcnow()
            )
            consensus_odds.append(odds_data)
        
        return consensus_odds
    
    async def _store_odds(self, odds_data_list: List[OddsData]):
        """
        Store odds in database.
        
        Args:
            odds_data_list: List of OddsData to store
        """
        try:
            async with self.db._get_session() as session:
                for odds in odds_data_list:
                    # Insert or update odds
                    query = text("""
                        INSERT INTO odds_data 
                        (match_id, goal_line, odds_type, over_odds, under_odds, 
                         bookmaker, fetched_at)
                        VALUES 
                        (:match_id, :goal_line, :odds_type, :over_odds, :under_odds,
                         :bookmaker, :fetched_at)
                        ON CONFLICT (match_id, goal_line, odds_type)
                        DO UPDATE SET
                            over_odds = EXCLUDED.over_odds,
                            under_odds = EXCLUDED.under_odds,
                            bookmaker = EXCLUDED.bookmaker,
                            fetched_at = EXCLUDED.fetched_at
                    """)
                    
                    await session.execute(query, {
                        'match_id': odds.match_id,
                        'goal_line': float(odds.goal_line),
                        'odds_type': odds.odds_type,
                        'over_odds': float(odds.over_odds),
                        'under_odds': float(odds.under_odds),
                        'bookmaker': odds.bookmaker,
                        'fetched_at': odds.fetched_at
                    })
                
                await session.commit()
                
            self.logger.info(f"Stored {len(odds_data_list)} odds records in database")
            
        except Exception as e:
            self.logger.error(f"Error storing odds in database: {e}", exc_info=True)
            raise
