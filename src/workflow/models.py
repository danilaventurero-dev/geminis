"""
Data Transfer Objects for Workflow System.

This module defines the data models used throughout the workflow pipeline.
"""

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional


@dataclass
class OddsData:
    """Odds data from external source (API or scraper)."""
    match_id: str
    goal_line: float
    over_odds: float
    under_odds: float
    bookmaker: str
    odds_type: str  # 'opening' or 'closing'
    fetched_at: datetime


@dataclass
class Prediction:
    """Model prediction for a specific goal line."""
    match_id: str
    goal_line: float
    model_prob_over: float
    model_prob_under: float
    created_at: datetime
    expected_home_goals: float = 0.0
    expected_away_goals: float = 0.0


@dataclass
class ValueBet:
    """Identified value betting opportunity."""
    match_id: str
    goal_line: float
    bet_type: str  # 'over' or 'under'
    model_prob: float
    market_odds: float
    implied_prob: float
    edge: float
    stake: float


@dataclass
class MatchResult:
    """Final match result."""
    match_id: str
    home_score: int
    away_score: int
    total_goals: int


@dataclass
class WorkflowSummary:
    """Summary of workflow execution."""
    workflow_date: date
    matches_retrieved: int = 0
    matches_processed: int = 0
    odds_fetched: int = 0
    predictions_generated: int = 0
    value_bets_identified: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class MetricsReport:
    """Performance metrics report."""
    report_date: date
    total_bets: int
    completed_bets: int
    total_stake: float
    total_profit: float
    roi: float
    yield_: float
    avg_clv: Optional[float] = None
    calibration_score: Optional[float] = None
