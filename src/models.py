"""
Domain models for the sports betting API integration system.

This module defines the internal data structures used throughout the application.
These are simple dataclasses that represent the core entities: League and Match.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass
class League:
    """
    Represents a sports league.
    
    Attributes:
        id: Internal unique identifier (UUID)
        external_id: ID from the external API
        name: League name (e.g., "Premier League")
        country: Country where the league is based
        season: Season year (e.g., 2023)
        created_at: Timestamp when the record was created
        updated_at: Timestamp when the record was last updated
    
    Requirements: 4.1, 4.2, 4.5
    """
    id: UUID
    external_id: int
    name: str
    country: str
    season: int
    created_at: datetime
    updated_at: datetime


@dataclass
class Match:
    """
    Represents a sports match with essential data for predictions.
    
    This simplified model contains only the essential fields needed for
    calculating expected goals and making predictions. It stores team names
    directly rather than using foreign keys to a separate teams table.
    
    Attributes:
        id: Internal unique identifier (UUID)
        external_id: Match ID from the external API
        league_id: Reference to the league this match belongs to
        league_name: Name of the league (denormalized for convenience)
        fecha: Match date and time
        home_team: Home team name
        away_team: Away team name
        status: Match status ("NS", "LIVE", "FT", "CANC", "POSTP")
        round: Matchday/Round number (jornada)
        home_goals: Goals scored by home team (None if not started)
        away_goals: Goals scored by away team (None if not started)
        home_xg: Expected goals for home team (if available from API)
        away_xg: Expected goals for away team (if available from API)
        odds_over_25: Betting odds for Over 2.5 goals
        odds_under_25: Betting odds for Under 2.5 goals
        odds_timestamp: When the odds were captured
        created_at: Timestamp when the record was created
        updated_at: Timestamp when the record was last updated
    
    Requirements: 4.1, 4.2, 4.5
    """
    id: UUID
    external_id: int
    league_id: UUID
    league_name: str
    fecha: datetime
    home_team: str
    away_team: str
    status: str
    round: Optional[int]
    home_goals: Optional[int]
    away_goals: Optional[int]
    home_xg: Optional[float]
    away_xg: Optional[float]
    odds_over_25: Optional[float]
    odds_under_25: Optional[float]
    odds_timestamp: Optional[datetime]
    created_at: datetime
    updated_at: datetime
