"""
Betsson website scraper for odds fetching.

Scrapes Over/Under odds from Betsson.com for football matches.
"""

import logging
from typing import List, Optional
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from src.workflow.odds_scraper import OddsScraper
from src.workflow.models import OddsData


logger = logging.getLogger(__name__)


class BetssonScraper(OddsScraper):
    """
    Scraper for Betsson website.
    
    Extracts Over/Under odds for football matches from Betsson.com.
    Uses Selenium for JavaScript-rendered content.
    """
    
    BASE_URL = "https://www.betsson.com"
    
    def __init__(self, logger_instance: logging.Logger, config: dict = None):
        """
        Initialize Betsson scraper.
        
        Args:
            logger_instance: Logger for this scraper
            config: Configuration dict with scraper settings
        """
        super().__init__(logger_instance, config)
        self.driver = None
    
    def _init_driver(self):
        """Initialize Selenium WebDriver with headless Chrome."""
        if self.driver is None:
            options = webdriver.ChromeOptions()
            options.add_argument('--headless')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument(f'user-agent={self.get_random_user_agent()}')
            
            self.driver = webdriver.Chrome(options=options)
            self.driver.set_page_load_timeout(self.timeout)
    
    def _close_driver(self):
        """Close Selenium WebDriver."""
        if self.driver:
            self.driver.quit()
            self.driver = None
    
    def scrape_odds(self, match_id: str, home_team: str, away_team: str,
                   match_date: datetime, competition: str) -> List[OddsData]:
        """
        Scrape odds for a specific match from Betsson.
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name
        
        Returns:
            List of OddsData objects, one per goal line
        """
        try:
            self._init_driver()
            
            # Find match on website
            match_url = self._find_match_on_page(home_team, away_team, competition)
            
            if not match_url:
                self.logger.warning(
                    f"Match not found on Betsson: {home_team} vs {away_team} ({competition})"
                )
                return []
            
            # Extract goal lines and odds
            goal_lines_data = self._extract_goal_lines(match_url)
            
            if not goal_lines_data:
                self.logger.warning(
                    f"No Over/Under odds found for match: {home_team} vs {away_team}"
                )
                return []
            
            # Convert to OddsData objects
            odds_data_list = []
            for gl_data in goal_lines_data:
                odds_data = OddsData(
                    match_id=match_id,
                    goal_line=gl_data['goal_line'],
                    over_odds=gl_data['over_odds'],
                    under_odds=gl_data['under_odds'],
                    bookmaker='Betsson',
                    odds_type='opening',  # Will be set to 'closing' when fetching closing odds
                    fetched_at=datetime.utcnow()
                )
                odds_data_list.append(odds_data)
            
            self.logger.info(
                f"Scraped {len(odds_data_list)} goal lines for {home_team} vs {away_team}"
            )
            
            self.add_delay()  # Rate limiting
            
            return odds_data_list
            
        except Exception as e:
            self.logger.error(f"Error scraping Betsson for match {match_id}: {e}", exc_info=True)
            return []
        finally:
            self._close_driver()
    
    def _find_match_on_page(self, home_team: str, away_team: str,
                           competition: str) -> Optional[str]:
        """
        Locate match on Betsson website.
        
        Strategy:
        1. Navigate to football section
        2. Find competition section
        3. Search for match by team names using fuzzy matching
        
        Args:
            home_team: Home team name
            away_team: Away team name
            competition: League/competition name
        
        Returns:
            Match URL if found, None otherwise
        """
        try:
            # Navigate to football section
            football_url = f"{self.BASE_URL}/en/sportsbook/football"
            self.driver.get(football_url)
            
            # Wait for page to load
            WebDriverWait(self.driver, self.timeout).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Find all match elements (this is a placeholder - actual selectors depend on Betsson's HTML structure)
            # In real implementation, you would inspect Betsson's HTML and use appropriate selectors
            match_elements = self.driver.find_elements(By.CLASS_NAME, "match-item")  # Placeholder selector
            
            # Search for match by team names
            for match_elem in match_elements:
                try:
                    match_text = match_elem.text.lower()
                    
                    # Check if both teams are in the match text using fuzzy matching
                    if (self.fuzzy_match_team(home_team, match_text) and 
                        self.fuzzy_match_team(away_team, match_text)):
                        
                        # Get match URL or identifier
                        match_link = match_elem.find_element(By.TAG_NAME, "a")
                        match_url = match_link.get_attribute("href")
                        
                        self.logger.info(f"Found match: {home_team} vs {away_team} at {match_url}")
                        return match_url
                        
                except NoSuchElementException:
                    continue
            
            return None
            
        except TimeoutException:
            self.logger.error(f"Timeout loading Betsson page for {competition}")
            return None
        except Exception as e:
            self.logger.error(f"Error finding match on Betsson: {e}", exc_info=True)
            return None
    
    def _extract_goal_lines(self, match_url: str) -> List[dict]:
        """
        Extract all available goal lines and odds from match page.
        
        Args:
            match_url: URL for match page
        
        Returns:
            List of dicts with goal_line, over_odds, under_odds
        """
        try:
            # Navigate to match page
            self.driver.get(match_url)
            
            # Wait for odds to load
            WebDriverWait(self.driver, self.timeout).until(
                EC.presence_of_element_located((By.CLASS_NAME, "odds-container"))  # Placeholder selector
            )
            
            goal_lines_data = []
            
            # Find Over/Under section (this is a placeholder - actual selectors depend on Betsson's HTML)
            over_under_section = self.driver.find_element(By.XPATH, "//div[contains(text(), 'Over/Under')]")
            
            # Find all goal line options
            goal_line_elements = over_under_section.find_elements(By.CLASS_NAME, "goal-line-option")  # Placeholder
            
            for gl_elem in goal_line_elements:
                try:
                    # Extract goal line value (e.g., "2.5", "3.5")
                    goal_line_text = gl_elem.find_element(By.CLASS_NAME, "goal-line-value").text
                    goal_line = float(goal_line_text)
                    
                    # Extract over odds
                    over_odds_text = gl_elem.find_element(By.CLASS_NAME, "over-odds").text
                    over_odds = float(over_odds_text)
                    
                    # Extract under odds
                    under_odds_text = gl_elem.find_element(By.CLASS_NAME, "under-odds").text
                    under_odds = float(under_odds_text)
                    
                    goal_lines_data.append({
                        'goal_line': goal_line,
                        'over_odds': over_odds,
                        'under_odds': under_odds
                    })
                    
                except (NoSuchElementException, ValueError) as e:
                    self.logger.warning(f"Error extracting goal line data: {e}")
                    continue
            
            return goal_lines_data
            
        except TimeoutException:
            self.logger.error(f"Timeout loading match page: {match_url}")
            return []
        except NoSuchElementException:
            self.logger.warning(f"Over/Under section not found on match page: {match_url}")
            return []
        except Exception as e:
            self.logger.error(f"Error extracting goal lines: {e}", exc_info=True)
            return []


# NOTE: This is a template implementation. The actual CSS selectors and HTML structure
# will need to be updated based on Betsson's current website structure.
# You should inspect Betsson's website and update the selectors accordingly.
