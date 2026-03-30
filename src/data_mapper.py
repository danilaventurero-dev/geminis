"""
Data Mapper for transforming API responses to internal domain models.

This module provides the DataMapper class which transforms data from the external
API-Football format to the internal domain models (League, Match).

Requirements: 5.1, 5.2, 5.3, 5.4, 5.5
"""

import re
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from uuid import uuid4

from src.models import League, Match
from src.logging_config import get_logger


logger = get_logger(__name__)


class DataMapperError(Exception):
    """Exception raised when data mapping fails."""
    pass


class DataMapper:
    """
    Transforms API responses to internal domain models.
    
    This class handles the transformation of data from API-Football's JSON format
    to the internal League and Match models, including normalization, validation,
    and format conversion.
    
    Requirements: 5.1, 5.2, 5.3, 5.4, 5.5
    """
    
    def map_league(self, api_league: Dict[str, Any]) -> League:
        """
        Transform API league data to internal League model.
        
        Args:
            api_league: League data from API-Football response
        
        Returns:
            League domain object
        
        Raises:
            DataMapperError: If required fields are missing or invalid
        
        Requirements: 5.1, 5.4
        
        Example API format:
        {
            "league": {
                "id": 39,
                "name": "Premier League",
                "country": "England",
                "season": 2023
            }
        }
        """
        try:
            # Extract league data (may be nested under "league" key)
            league_data = api_league.get('league', api_league)
            
            # Validate required fields
            required_fields = ['id', 'name', 'country', 'season']
            missing_fields = [f for f in required_fields if f not in league_data]
            if missing_fields:
                raise DataMapperError(f"Missing required fields: {missing_fields}")
            
            # Extract and normalize data
            external_id = int(league_data['id'])
            name = self._normalize_name(league_data['name'])
            country = self._normalize_name(league_data['country'])
            season = int(league_data['season'])
            
            # Create League object with timestamps
            now = datetime.now(timezone.utc)
            league = League(
                id=uuid4(),
                external_id=external_id,
                name=name,
                country=country,
                season=season,
                created_at=now,
                updated_at=now,
            )
            
            logger.debug(
                "League mapped",
                external_id=external_id,
                name=name,
                country=country,
                season=season,
            )
            
            return league
            
        except (KeyError, ValueError, TypeError) as e:
            logger.error(
                "Failed to map league data",
                error=str(e),
                api_data=api_league,
            )
            raise DataMapperError(f"Failed to map league: {e}") from e
    
    def map_match(self, api_fixture: Dict[str, Any]) -> Match:
        """
        Transform API fixture data to internal Match model.
        
        Args:
            api_fixture: Fixture data from API-Football response
        
        Returns:
            Match domain object
        
        Raises:
            DataMapperError: If required fields are missing or invalid
        
        Requirements: 5.1, 5.2, 5.3, 5.4
        
        Example API format:
        {
            "fixture": {
                "id": 867946,
                "date": "2023-08-11T19:00:00+00:00",
                "status": {"short": "FT"}
            },
            "league": {
                "id": 39,
                "name": "Premier League"
            },
            "teams": {
                "home": {"id": 33, "name": "Manchester United"},
                "away": {"id": 34, "name": "Newcastle"}
            },
            "goals": {
                "home": 1,
                "away": 0
            },
            "score": {
                "xg": {
                    "home": "1.5",
                    "away": "0.8"
                }
            }
        }
        """
        try:
            # Validate required top-level keys
            required_keys = ['fixture', 'league', 'teams']
            missing_keys = [k for k in required_keys if k not in api_fixture]
            if missing_keys:
                raise DataMapperError(f"Missing required keys: {missing_keys}")
            
            fixture_data = api_fixture['fixture']
            league_data = api_fixture['league']
            teams_data = api_fixture['teams']
            goals_data = api_fixture.get('goals', {})
            score_data = api_fixture.get('score', {})
            
            # Extract required fields
            external_id = int(fixture_data['id'])
            fecha = self._parse_iso8601_date(fixture_data['date'])
            status = fixture_data.get('status', {}).get('short', 'NS')
            
            # Extract league info
            league_id = uuid4()  # Will be replaced with actual league_id from DB
            league_name = self._normalize_name(league_data['name'])
            league_round = league_data.get('round')  # e.g., "Regular Season - 1"
            
            # Parse round number from string like "Regular Season - 1" or "Round 1"
            round_number = self._parse_round_number(league_round) if league_round else None
            
            # Extract and normalize team names
            home_team = self._normalize_name(teams_data['home']['name'])
            away_team = self._normalize_name(teams_data['away']['name'])
            
            # Extract optional fields
            home_goals = goals_data.get('home')
            away_goals = goals_data.get('away')
            
            # Extract xG if available
            xg_data = score_data.get('xg', {})
            home_xg = self._parse_float(xg_data.get('home'))
            away_xg = self._parse_float(xg_data.get('away'))
            
            # Create Match object
            now = datetime.now(timezone.utc)
            match = Match(
                id=uuid4(),
                external_id=external_id,
                league_id=league_id,
                league_name=league_name,
                fecha=fecha,
                home_team=home_team,
                away_team=away_team,
                status=status,
                round=round_number,
                home_goals=home_goals,
                away_goals=away_goals,
                home_xg=home_xg,
                away_xg=away_xg,
                odds_over_25=None,
                odds_under_25=None,
                odds_timestamp=None,
                created_at=now,
                updated_at=now,
            )
            
            logger.debug(
                "Match mapped",
                external_id=external_id,
                home_team=home_team,
                away_team=away_team,
                fecha=fecha.isoformat(),
                status=status,
                round=round_number,
            )
            
            return match
            
        except (KeyError, ValueError, TypeError) as e:
            logger.error(
                "Failed to map match data",
                error=str(e),
                api_data=api_fixture,
            )
            raise DataMapperError(f"Failed to map match: {e}") from e
    
    def map_odds(self, api_odds: Dict[str, Any], match_id: Optional[int] = None) -> Dict[str, Any]:
        """
        Extract and transform odds data from API response.
        
        This method extracts Over/Under 2.5 goals odds from the API response.
        Returns a dict with odds data that can be used to update a Match object.
        
        Args:
            api_odds: Odds data from API-Football response
            match_id: Optional match external ID for validation
        
        Returns:
            Dict with keys: odds_over_25, odds_under_25, odds_timestamp
        
        Raises:
            DataMapperError: If odds data is invalid or missing
        
        Requirements: 5.1, 5.4
        
        Example API format:
        {
            "fixture": {"id": 867946},
            "bookmakers": [
                {
                    "name": "Bet365",
                    "bets": [
                        {
                            "name": "Goals Over/Under",
                            "values": [
                                {"value": "Over 2.5", "odd": "1.85"},
                                {"value": "Under 2.5", "odd": "2.00"}
                            ]
                        }
                    ]
                }
            ]
        }
        """
        try:
            # Validate fixture ID if provided
            if match_id is not None:
                fixture_id = api_odds.get('fixture', {}).get('id')
                if fixture_id != match_id:
                    logger.warning(
                        "Fixture ID mismatch",
                        expected=match_id,
                        actual=fixture_id,
                    )
            
            # Extract bookmakers data
            bookmakers = api_odds.get('bookmakers', [])
            if not bookmakers:
                raise DataMapperError("No bookmakers data found")
            
            # Find Over/Under 2.5 odds (use first bookmaker)
            bookmaker = bookmakers[0]
            bets = bookmaker.get('bets', [])
            
            odds_over = None
            odds_under = None
            
            for bet in bets:
                if bet.get('name') == 'Goals Over/Under':
                    values = bet.get('values', [])
                    for value in values:
                        if value.get('value') == 'Over 2.5':
                            odds_over = self._parse_float(value.get('odd'))
                        elif value.get('value') == 'Under 2.5':
                            odds_under = self._parse_float(value.get('odd'))
            
            if odds_over is None or odds_under is None:
                raise DataMapperError("Over/Under 2.5 odds not found")
            
            odds_timestamp = datetime.now(timezone.utc)
            
            logger.debug(
                "Odds mapped",
                odds_over=odds_over,
                odds_under=odds_under,
                bookmaker=bookmaker.get('name'),
            )
            
            return {
                'odds_over_25': odds_over,
                'odds_under_25': odds_under,
                'odds_timestamp': odds_timestamp,
            }
            
        except (KeyError, ValueError, TypeError) as e:
            logger.error(
                "Failed to map odds data",
                error=str(e),
                api_data=api_odds,
            )
            raise DataMapperError(f"Failed to map odds: {e}") from e
    
    def _normalize_name(self, name: str) -> str:
        """
        Normalize team, league, or country names.
        
        Removes extra whitespace and applies consistent capitalization.
        
        Args:
            name: Raw name string
        
        Returns:
            Normalized name
        
        Requirements: 5.2
        """
        if not name:
            return ""
        
        # Remove extra whitespace (multiple spaces, tabs, newlines)
        normalized = re.sub(r'\s+', ' ', name.strip())
        
        # Apply title case for consistency
        # This capitalizes the first letter of each word
        normalized = normalized.title()
        
        return normalized
    
    def _parse_iso8601_date(self, date_str: str) -> datetime:
        """
        Parse ISO 8601 date string to datetime object.
        
        Converts various date formats to UTC datetime.
        
        Args:
            date_str: Date string in ISO 8601 format
        
        Returns:
            datetime object in UTC
        
        Raises:
            ValueError: If date string is invalid
        
        Requirements: 5.3
        """
        if not date_str:
            raise ValueError("Date string is empty")
        
        try:
            # Try parsing with timezone info
            dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            
            # Ensure timezone is UTC
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            else:
                dt = dt.astimezone(timezone.utc)
            
            return dt
            
        except (ValueError, AttributeError) as e:
            raise ValueError(f"Invalid ISO 8601 date format: {date_str}") from e
    
    def _parse_float(self, value: Any) -> Optional[float]:
        """
        Parse a value to float, handling None and string inputs.
        
        Args:
            value: Value to parse (can be None, str, int, or float)
        
        Returns:
            Float value or None
        """
        if value is None:
            return None
        
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    
    def _parse_round_number(self, round_str: str) -> Optional[int]:
        """
        Parse round number from API round string.
        
        Extracts numeric round/matchday from strings like:
        - "Regular Season - 1"
        - "Round 15"
        - "Matchday 10"
        - "1"
        
        Args:
            round_str: Round string from API
        
        Returns:
            Round number as integer, or None if not found
        
        Requirements: 5.3
        """
        if not round_str:
            return None
        
        try:
            # Try to extract number from various formats
            # Pattern matches: "Regular Season - 1", "Round 15", "Matchday 10", "1"
            match = re.search(r'(\d+)', round_str)
            if match:
                return int(match.group(1))
            return None
        except (ValueError, AttributeError):
            logger.warning(
                "Failed to parse round number",
                round_str=round_str
            )
            return None
