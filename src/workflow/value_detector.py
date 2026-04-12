"""
Value Detector for identifying betting opportunities.

Wraps ValueBetDetector to identify bets with positive edge.
Stores value bets in database.
"""

import logging
from typing import Optional
from datetime import datetime
from uuid import UUID, uuid4

from src.workflow.models import ValueBet
from src.database_manager import DatabaseManager
from sqlalchemy import text


logger = logging.getLogger(__name__)


class ValueDetector:
    """
    Value detector for identifying positive edge betting opportunities.
    
    Calculates edge and identifies value bets based on threshold.
    """
    
    def __init__(self, db_manager: DatabaseManager, edge_threshold: float = 0.05):
        """
        Initialize value detector.
        
        Args:
            db_manager: Database manager instance
            edge_threshold: Minimum edge to consider a value bet (default 5%)
        """
        self.db = db_manager
        self.edge_threshold = edge_threshold
    
    async def detect_value(self, match_id: UUID, home_team: str, away_team: str,
                          match_date: datetime, goal_line: float,
                          model_prob_over: float, model_prob_under: float,
                          implied_prob_over: float, implied_prob_under: float,
                          market_odds_over: float, market_odds_under: float,
                          expected_home_goals: float, expected_away_goals: float) -> Optional[ValueBet]:
        """
        Identify value betting opportunities.
        
        Args:
            match_id: Unique match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match date
            goal_line: Goal threshold
            model_prob_over: Model's probability for over
            model_prob_under: Model's probability for under
            implied_prob_over: Market implied probability for over (margin-adjusted)
            implied_prob_under: Market implied probability for under (margin-adjusted)
            market_odds_over: Market odds for over
            market_odds_under: Market odds for under
            expected_home_goals: Expected home goals
            expected_away_goals: Expected away goals
        
        Returns:
            ValueBet object if edge >= threshold, None otherwise
        """
        # Calculate edges
        edge_over = self.calculate_edge(model_prob_over, implied_prob_over)
        edge_under = self.calculate_edge(model_prob_under, implied_prob_under)
        
        # Determine if there's value
        if edge_over >= self.edge_threshold and edge_over > edge_under:
            bet_type = 'over'
            edge = edge_over
            model_prob = model_prob_over
            market_odds = market_odds_over
            implied_prob = implied_prob_over
        elif edge_under >= self.edge_threshold and edge_under > edge_over:
            bet_type = 'under'
            edge = edge_under
            model_prob = model_prob_under
            market_odds = market_odds_under
            implied_prob = implied_prob_under
        else:
            logger.debug(
                f"No value found for match {match_id}, goal_line={goal_line}: "
                f"edge_over={edge_over:.4f}, edge_under={edge_under:.4f}"
            )
            return None
        
        # Calculate stake
        stake = self.calculate_stake(edge, market_odds, bankroll=100)  # Default bankroll
        
        # Create value bet
        value_bet = ValueBet(
            match_id=str(match_id),
            goal_line=goal_line,
            bet_type=bet_type,
            model_prob=model_prob,
            market_odds=market_odds,
            implied_prob=implied_prob,
            edge=edge,
            stake=stake
        )
        
        # Store in database
        await self._store_value_bet(value_bet, home_team, away_team, match_date,
                                    expected_home_goals, expected_away_goals)
        
        logger.info(
            f"Value bet found: {home_team} vs {away_team}, "
            f"{bet_type.upper()} {goal_line} @ {market_odds:.2f}, "
            f"edge={edge:.2%}, stake={stake:.1f}u"
        )
        
        return value_bet
    
    def calculate_edge(self, model_prob: float, implied_prob: float) -> float:
        """
        Calculate edge as difference between probabilities.
        
        Edge = model_prob - implied_prob
        
        Args:
            model_prob: Model's probability estimate
            implied_prob: Market implied probability (margin-adjusted)
        
        Returns:
            Edge as decimal (e.g., 0.05 for 5% edge)
        """
        return model_prob - implied_prob
    
    def calculate_stake(self, edge: float, odds: float, bankroll: float) -> float:
        """
        Calculate stake using Kelly Criterion or fixed percentage.
        
        For simplicity, using tiered fixed stakes based on edge:
        - edge < 5%: 0 units
        - edge 5-8%: 1 unit
        - edge 8-12%: 2 units
        - edge >= 12%: 3 units
        
        Args:
            edge: Edge as decimal
            odds: Market odds
            bankroll: Total bankroll
        
        Returns:
            Stake in units
        """
        if edge < 0.05:
            return 0
        elif edge < 0.08:
            return 1
        elif edge < 0.12:
            return 2
        else:
            return 3
    
    async def _store_value_bet(self, value_bet: ValueBet, home_team: str, away_team: str,
                               match_date: datetime, expected_home_goals: float,
                               expected_away_goals: float):
        """
        Store value bet in database.
        
        Args:
            value_bet: ValueBet object
            home_team: Home team name
            away_team: Away team name
            match_date: Match date
            expected_home_goals: Expected home goals
            expected_away_goals: Expected away goals
        """
        try:
            async with self.db._get_session() as session:
                # Calculate EV
                ev = (value_bet.model_prob * (value_bet.market_odds - 1)) - (1 - value_bet.model_prob)
                confidence = abs(value_bet.model_prob - (1 - value_bet.model_prob))
                
                query = text("""
                    INSERT INTO value_bets 
                    (id, match_id, home_team, away_team, match_date,
                     market_type, bet_type, goal_line,
                     expected_home_goals, expected_away_goals,
                     model_probability, confidence,
                     market_odds, implied_probability, bookmaker,
                     edge, expected_value, recommended_stake,
                     odds_timestamp, detected_at)
                    VALUES 
                    (:id, :match_id, :home_team, :away_team, :match_date,
                     'over_under', :bet_type, :goal_line,
                     :expected_home_goals, :expected_away_goals,
                     :model_prob, :confidence,
                     :market_odds, :implied_prob, 'Betsson',
                     :edge, :ev, :stake,
                     :detected_at, :detected_at)
                """)
                
                await session.execute(query, {
                    'id': uuid4(),
                    'match_id': value_bet.match_id,
                    'home_team': home_team,
                    'away_team': away_team,
                    'match_date': match_date,
                    'bet_type': value_bet.bet_type.upper(),
                    'goal_line': float(value_bet.goal_line),
                    'expected_home_goals': float(expected_home_goals),
                    'expected_away_goals': float(expected_away_goals),
                    'model_prob': float(value_bet.model_prob),
                    'confidence': float(confidence),
                    'market_odds': float(value_bet.market_odds),
                    'implied_prob': float(value_bet.implied_prob),
                    'edge': float(value_bet.edge),
                    'ev': float(ev),
                    'stake': int(value_bet.stake),
                    'detected_at': datetime.utcnow()
                })
                
                await session.commit()
                
            logger.debug(f"Stored value bet for match {value_bet.match_id}, goal_line={value_bet.goal_line}")
            
        except Exception as e:
            logger.error(f"Error storing value bet: {e}", exc_info=True)
            raise
