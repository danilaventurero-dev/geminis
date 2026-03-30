"""
Base class for odds scrapers with common utilities.

Provides abstract interface and shared functionality for scraping odds
from bookmaker websites.
"""

import time
import random
import logging
from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime
from difflib import SequenceMatcher

from src.workflow.models import OddsData


logger = logging.getLogger(__name__)


class OddsScraper(ABC):
    """
    Abstract base class for bookmaker odds scrapers.
    
    Provides common utilities:
    - Team name normalization and fuzzy matching
    - Rate limiting with delays
    - Retry logic with exponential backoff
    - User agent rotation
    """
    
    def __init__(self, logger_instance: logging.Logger, config: dict = None):
        """
        Initialize scraper with configuration.
        
        Args:
            logger_instance: Logger for this scraper
            config: Configuration dict with scraper settings
        """
        self.logger = logger_instance
        self.config = config or {}
        
        # Scraper settings
        self.delay = self.config.get('delay_between_requests', 3)
        self.max_retries = self.config.get('max_retries', 3)
        self.timeout = self.config.get('timeout', 30)
        self.user_agents = self.config.get('user_agents', [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
        ])
    
    @abstractmethod
    def scrape_odds(self, match_id: str, home_team: str, away_team: str,
                   match_date: datetime, competition: str) -> List[OddsData]:
        """
        Scrape odds for a specific match.
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name
        
        Returns:
            List of OddsData objects, one per goal line
        """
        pass
    
    @abstractmethod
    def _find_match_on_page(self, home_team: str, away_team: str,
                           competition: str) -> Optional[str]:
        """
        Locate match on bookmaker website.
        
        Args:
            home_team: Home team name
            away_team: Away team name
            competition: League/competition name
        
        Returns:
            Match URL or identifier if found, None otherwise
        """
        pass
    
    @abstractmethod
    def _extract_goal_lines(self, match_url: str) -> List[dict]:
        """
        Extract all available goal lines and odds from match page.
        
        Args:
            match_url: URL or identifier for match page
        
        Returns:
            List of dicts with goal_line, over_odds, under_odds
        """
        pass
    
    def normalize_team_name(self, team_name: str) -> str:
        """
        Normalize team name for matching.
        
        Removes accents, converts to lowercase, removes common suffixes.
        
        Args:
            team_name: Original team name
        
        Returns:
            Normalized team name
        """
        # Convert to lowercase
        normalized = team_name.lower()
        
        # Remove common suffixes
        suffixes = [' fc', ' cf', ' sc', ' united', ' city', ' town', ' athletic']
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
        
        # Remove accents (basic implementation)
        accent_map = {
            'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u',
            'à': 'a', 'è': 'e', 'ì': 'i', 'ò': 'o', 'ù': 'u',
            'ä': 'a', 'ë': 'e', 'ï': 'i', 'ö': 'o', 'ü': 'u',
            'â': 'a', 'ê': 'e', 'î': 'i', 'ô': 'o', 'û': 'u',
            'ã': 'a', 'õ': 'o', 'ñ': 'n', 'ç': 'c'
        }
        for accented, plain in accent_map.items():
            normalized = normalized.replace(accented, plain)
        
        # Remove extra whitespace
        normalized = ' '.join(normalized.split())
        
        return normalized.strip()
    
    def fuzzy_match_team(self, team1: str, team2: str, threshold: float = 0.8) -> bool:
        """
        Check if two team names match using fuzzy string matching.
        
        Args:
            team1: First team name
            team2: Second team name
            threshold: Similarity threshold (0.0 to 1.0)
        
        Returns:
            True if teams match above threshold
        """
        norm1 = self.normalize_team_name(team1)
        norm2 = self.normalize_team_name(team2)
        
        # Exact match after normalization
        if norm1 == norm2:
            return True
        
        # Fuzzy match using SequenceMatcher
        similarity = SequenceMatcher(None, norm1, norm2).ratio()
        
        return similarity >= threshold
    
    def add_delay(self):
        """Add random delay between requests to avoid rate limiting."""
        delay_time = self.delay + random.uniform(0, 1)
        self.logger.debug(f"Waiting {delay_time:.2f}s before next request")
        time.sleep(delay_time)
    
    def get_random_user_agent(self) -> str:
        """Get random user agent from configured list."""
        return random.choice(self.user_agents)
    
    def retry_with_backoff(self, func, *args, **kwargs):
        """
        Execute function with exponential backoff retry logic.
        
        Args:
            func: Function to execute
            *args: Positional arguments for function
            **kwargs: Keyword arguments for function
        
        Returns:
            Function result if successful
        
        Raises:
            Last exception if all retries fail
        """
        last_exception = None
        
        for attempt in range(self.max_retries):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                if attempt < self.max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff
                    self.logger.warning(
                        f"Attempt {attempt + 1}/{self.max_retries} failed: {e}. "
                        f"Retrying in {wait_time}s..."
                    )
                    time.sleep(wait_time)
                else:
                    self.logger.error(
                        f"All {self.max_retries} attempts failed: {e}"
                    )
        
        raise last_exception
