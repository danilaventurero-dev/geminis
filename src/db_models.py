"""
SQLAlchemy ORM models for the sports betting API integration system.

This module defines the database schema using SQLAlchemy 2.0 declarative mapping.
The schema is simplified with only 2 tables: leagues and matches.
"""

from datetime import datetime
from uuid import uuid4
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    DateTime,
    Numeric,
    ForeignKey,
    Index,
    UniqueConstraint,
    CheckConstraint,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import func


Base = declarative_base()


class LeagueORM(Base):
    """
    SQLAlchemy ORM model for the leagues table.
    
    This table stores information about sports leagues.
    
    Requirements: 4.1, 4.2, 4.6
    """
    __tablename__ = "leagues"
    
    # Primary key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # League data
    external_id = Column(Integer, nullable=False)
    name = Column(String(255), nullable=False)
    country = Column(String(100), nullable=False)
    season = Column(Integer, nullable=False)
    
    # Competitive context
    league_type = Column(String(10), nullable=True)       # "League" or "Cup" from API-Football
    team_type = Column(String(20), nullable=True)          # "club" or "national_team"
    competition_type = Column(String(30), nullable=True)   # "league", "cup_domestic", etc.
    importance = Column(String(10), nullable=True)         # "high", "medium", "low"
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('external_id', 'season', name='uq_league_external_season'),
        Index('idx_leagues_external_id', 'external_id'),
        Index('idx_leagues_country', 'country'),
        Index('idx_leagues_season', 'season'),
    )


class MatchORM(Base):
    """
    SQLAlchemy ORM model for the matches table.
    
    This simplified table stores essential match data including teams, scores,
    expected goals, and betting odds. Team names are stored directly rather
    than using foreign keys to a separate teams table.
    
    Requirements: 4.1, 4.2, 4.6
    """
    __tablename__ = "matches"
    
    # Primary key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Match identification
    external_id = Column(Integer, unique=True, nullable=False)
    
    # League reference
    league_id = Column(UUID(as_uuid=True), ForeignKey('leagues.id', ondelete='CASCADE'), nullable=False)
    league_name = Column(String(255), nullable=False)
    
    # Match details
    fecha = Column(DateTime(timezone=True), nullable=False)
    home_team = Column(String(255), nullable=False)
    away_team = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False)  # NS, LIVE, FT, CANC, POSTP
    round = Column(Integer, nullable=True)  # Matchday/Round number (jornada)
    
    # Match results
    home_goals = Column(Integer, nullable=True)
    away_goals = Column(Integer, nullable=True)
    
    # Expected goals (xG)
    home_xg = Column(Numeric(4, 2), nullable=True)
    away_xg = Column(Numeric(4, 2), nullable=True)
    
    # Lambda predictions (model output)
    home_lambda = Column(Float, nullable=True)
    away_lambda = Column(Float, nullable=True)
    lambda_model_version = Column(String(20), nullable=True)
    lambda_season_weight = Column(Float, nullable=True)
    lambda_recent_weight = Column(Float, nullable=True)
    
    # Betting odds
    odds_over_25 = Column(Numeric(6, 2), nullable=True)  # Over 2.5 goals
    odds_under_25 = Column(Numeric(6, 2), nullable=True)  # Under 2.5 goals
    odds_timestamp = Column(DateTime(timezone=True), nullable=True)
    goal_line = Column(Numeric(3, 1), nullable=True, default=2.5)  # Goal line used (2.5, 3.5, etc.)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    
    # Indexes for common queries
    __table_args__ = (
        Index('idx_matches_external_id', 'external_id'),
        Index('idx_matches_league_id', 'league_id'),
        Index('idx_matches_fecha', 'fecha'),
        Index('idx_matches_status', 'status'),
        Index('idx_matches_home_team', 'home_team'),
        Index('idx_matches_away_team', 'away_team'),
        Index('idx_matches_round', 'round'),
    )


class MatchSimulationORM(Base):
    """
    SQLAlchemy ORM model for the match_simulations table.
    
    This table stores simulation results including market probabilities
    and score matrix for each match.
    
    Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6
    """
    __tablename__ = "match_simulations"
    
    # Primary key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Match reference
    match_id = Column(UUID(as_uuid=True), ForeignKey('matches.id', ondelete='CASCADE'), nullable=False, unique=True)
    
    # Expected goals inputs
    expected_home_goals = Column(Numeric(4, 2), nullable=False)
    expected_away_goals = Column(Numeric(4, 2), nullable=False)
    
    # 1X2 Market probabilities
    prob_home_win = Column(Numeric(6, 4), nullable=False)
    prob_draw = Column(Numeric(6, 4), nullable=False)
    prob_away_win = Column(Numeric(6, 4), nullable=False)
    
    # Over/Under Market probabilities
    prob_over_25 = Column(Numeric(6, 4), nullable=False)
    prob_under_25 = Column(Numeric(6, 4), nullable=False)
    
    # BTTS Market probabilities
    prob_btts_yes = Column(Numeric(6, 4), nullable=False)
    prob_btts_no = Column(Numeric(6, 4), nullable=False)
    
    # Score matrix (JSON)
    score_matrix_json = Column(JSONB, nullable=False)
    
    # Metadata
    simulation_timestamp = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    
    # Constraints for probability consistency
    __table_args__ = (
        CheckConstraint(
            'ABS((prob_home_win + prob_draw + prob_away_win) - 1.0) < 0.01',
            name='ck_1x2_probs_sum'
        ),
        CheckConstraint(
            'ABS((prob_over_25 + prob_under_25) - 1.0) < 0.01',
            name='ck_ou_probs_sum'
        ),
        CheckConstraint(
            'ABS((prob_btts_yes + prob_btts_no) - 1.0) < 0.01',
            name='ck_btts_probs_sum'
        ),
        Index('idx_match_simulations_match_id', 'match_id'),
        Index('idx_match_simulations_timestamp', 'simulation_timestamp'),
    )


class MatchPredictionORM(Base):
    """
    SQLAlchemy ORM model for the match_predictions table.
    
    This table stores ALL predictions with market odds for performance tracking.
    Used to calculate Closing Line Value (CLV) and model ROI.
    """
    __tablename__ = "match_predictions"
    
    # Primary key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Match reference
    match_id = Column(UUID(as_uuid=True), ForeignKey('matches.id', ondelete='CASCADE'), nullable=False)
    
    # Match info (denormalized)
    home_team = Column(String(255), nullable=False)
    away_team = Column(String(255), nullable=False)
    league_name = Column(String(255), nullable=False)
    match_date = Column(DateTime(timezone=True), nullable=False)
    
    # Model prediction
    expected_home_goals = Column(Numeric(4, 2), nullable=False)
    expected_away_goals = Column(Numeric(4, 2), nullable=False)
    model_prob_over_25 = Column(Numeric(6, 4), nullable=False)
    model_prob_under_25 = Column(Numeric(6, 4), nullable=False)
    goal_line = Column(Numeric(3, 1), nullable=False)  # Goal line used (2.5, 3.5, etc.)
    
    # Market odds (opening)
    market_odds_over_25 = Column(Numeric(6, 2), nullable=False)
    market_odds_under_25 = Column(Numeric(6, 2), nullable=False)
    implied_prob_over_25 = Column(Numeric(6, 4), nullable=False)
    implied_prob_under_25 = Column(Numeric(6, 4), nullable=False)
    bookmaker = Column(String(100), nullable=False)
    
    # Edge calculation
    edge_over = Column(Numeric(6, 4), nullable=False)  # model_prob - implied_prob
    edge_under = Column(Numeric(6, 4), nullable=False)
    
    # Closing odds (for CLV)
    closing_odds_over_25 = Column(Numeric(6, 2), nullable=True)
    closing_odds_under_25 = Column(Numeric(6, 2), nullable=True)
    clv_over = Column(Numeric(6, 4), nullable=True)  # closing - opening
    clv_under = Column(Numeric(6, 4), nullable=True)
    
    # Actual result
    actual_home_goals = Column(Integer, nullable=True)
    actual_away_goals = Column(Integer, nullable=True)
    actual_total_goals = Column(Integer, nullable=True)
    actual_over_25 = Column(String(10), nullable=True)  # 'OVER', 'UNDER'
    
    # Timestamps
    predicted_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    odds_timestamp = Column(DateTime(timezone=True), nullable=False)
    result_updated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    
    # Indexes
    __table_args__ = (
        Index('idx_match_predictions_match_id', 'match_id'),
        Index('idx_match_predictions_match_date', 'match_date'),
        Index('idx_match_predictions_predicted_at', 'predicted_at'),
        Index('idx_match_predictions_edge_over', 'edge_over'),
        Index('idx_match_predictions_edge_under', 'edge_under'),
    )


class ValueBetORM(Base):
    """
    SQLAlchemy ORM model for the value_bets table.
    
    This table stores detected value bets with model predictions,
    market odds, edge calculations, and actual results for tracking.
    
    Requirements: Step 5 - Market Comparison & Value Detection
    """
    __tablename__ = "value_bets"
    
    # Primary key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Match reference
    match_id = Column(UUID(as_uuid=True), ForeignKey('matches.id', ondelete='CASCADE'), nullable=False)
    
    # Match info (denormalized for easy querying)
    home_team = Column(String(255), nullable=False)
    away_team = Column(String(255), nullable=False)
    match_date = Column(DateTime(timezone=True), nullable=False)
    
    # Market type
    market_type = Column(String(50), nullable=False)  # 'over_under_25', 'over_under_35', '1x2', 'btts'
    bet_type = Column(String(20), nullable=False)  # 'OVER', 'UNDER', 'HOME', 'DRAW', 'AWAY', 'YES', 'NO'
    goal_line = Column(Numeric(3, 1), nullable=True)  # Goal line used (2.5, 3.5, etc.) for over/under bets
    
    # Expected goals
    expected_home_goals = Column(Numeric(4, 2), nullable=False)
    expected_away_goals = Column(Numeric(4, 2), nullable=False)
    
    # Model prediction
    model_probability = Column(Numeric(6, 4), nullable=False)
    confidence = Column(Numeric(6, 4), nullable=False)  # abs(prob_over - prob_under)
    
    # Market odds
    market_odds = Column(Numeric(6, 2), nullable=False)
    implied_probability = Column(Numeric(6, 4), nullable=False)
    bookmaker = Column(String(100), nullable=False)
    
    # Value calculation
    edge = Column(Numeric(6, 4), nullable=False)  # model_prob - implied_prob
    expected_value = Column(Numeric(8, 4), nullable=False)  # EV calculation
    
    # Stake recommendation
    recommended_stake = Column(Integer, nullable=False)  # 0-3 units
    
    # Result tracking
    actual_result = Column(String(20), nullable=True)  # 'WON', 'LOST', 'VOID', 'PENDING'
    actual_home_goals = Column(Integer, nullable=True)
    actual_away_goals = Column(Integer, nullable=True)
    profit_loss = Column(Numeric(8, 2), nullable=True)  # In units
    
    # Closing line value (CLV)
    closing_odds = Column(Numeric(6, 2), nullable=True)
    closing_line_value = Column(Numeric(6, 4), nullable=True)  # closing_odds - market_odds
    
    # Timestamps
    detected_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    odds_timestamp = Column(DateTime(timezone=True), nullable=False)
    result_updated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    
    # Indexes
    __table_args__ = (
        Index('idx_value_bets_match_id', 'match_id'),
        Index('idx_value_bets_match_date', 'match_date'),
        Index('idx_value_bets_market_type', 'market_type'),
        Index('idx_value_bets_edge', 'edge'),
        Index('idx_value_bets_result', 'actual_result'),
        Index('idx_value_bets_detected_at', 'detected_at'),
        CheckConstraint('edge >= 0', name='ck_edge_positive'),
        CheckConstraint('recommended_stake >= 0 AND recommended_stake <= 3', name='ck_stake_range'),
    )
