"""
Data models for value detection and market comparison.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass
class MarketOdds:
    """Market odds for a match."""
    match_id: UUID
    market_type: str  # "over_under_25"
    odds_over: Optional[float]
    odds_under: Optional[float]
    bookmaker: str
    timestamp: datetime


@dataclass
class ValueBet:
    """Identified value bet with all relevant information."""
    match_id: UUID
    home_team: str
    away_team: str
    match_date: datetime
    
    # Model predictions
    expected_home_goals: float
    expected_away_goals: float
    expected_total_goals: float
    model_prob_over: float
    model_prob_under: float
    confidence: float  # abs(prob_over - prob_under)
    
    # Market data
    market_odds_over: float
    market_odds_under: float
    implied_prob_over: float
    implied_prob_under: float
    
    # Value calculation
    edge_over: float
    edge_under: float
    recommended_market: str  # "OVER" or "UNDER"
    recommended_odds: float
    recommended_stake: int  # units
    expected_value: float  # EV percentage
    
    # Metadata
    created_at: datetime


@dataclass
class BetRecord:
    """Record of a placed bet for CLV tracking."""
    id: UUID
    match_id: UUID
    market: str
    selection: str  # "OVER" or "UNDER"
    opening_odds: float
    closing_odds: Optional[float]
    stake: float
    result: Optional[str]  # "WON", "LOST", "VOID"
    profit: Optional[float]
    clv: Optional[float]
    placed_at: datetime
    settled_at: Optional[datetime]
