"""
Prediction Engine wrapper for xG model.

Wraps ExpectedGoalsEngine to generate predictions for multiple goal lines.
Stores predictions in database.
"""

import logging
import math
from typing import List
from datetime import datetime
from uuid import UUID, uuid4

from src.workflow.models import Prediction
from src.expected_goals_engine import ExpectedGoalsEngine
from src.prediction_models import MatchPredictionRequest
from src.database_manager import DatabaseManager
from sqlalchemy import text


logger = logging.getLogger(__name__)


class PredictionEngine:
    """
    Prediction engine for generating match predictions.
    
    Wraps ExpectedGoalsEngine and calculates probabilities for multiple goal lines.
    """
    
    def __init__(self, db_manager: DatabaseManager, xg_engine: ExpectedGoalsEngine):
        """
        Initialize prediction engine.
        
        Args:
            db_manager: Database manager instance
            xg_engine: Expected goals engine instance
        """
        self.db = db_manager
        self.xg_engine = xg_engine
    
    async def generate_prediction(self, match_id: UUID, home_team: str, away_team: str,
                                  league_id: UUID, goal_line: float,
                                  home_team_id: UUID = None, away_team_id: UUID = None,
                                  season: int = None) -> Prediction:
        """
        Generate probability prediction for a specific goal line.
        
        Args:
            match_id: Unique match identifier
            home_team: Home team name (for display)
            away_team: Away team name (for display)
            league_id: League identifier
            goal_line: Goal threshold (e.g., 2.5, 3.5)
            home_team_id: Home team UUID (optional, for efficient queries)
            away_team_id: Away team UUID (optional, for efficient queries)
            season: Season year (optional, will be looked up if not provided)
        
        Returns:
            Prediction object with model_prob for over/under
        
        Raises:
            Exception: If prediction generation fails
        """
        # Create prediction request
        request = MatchPredictionRequest(
            match_id=match_id,
            home_team=home_team,
            away_team=away_team,
            league_id=league_id,
            reference_date=datetime.utcnow(),
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            season=season
        )
        
        # Calculate expected goals
        xg_result = await self.xg_engine.calculate_expected_goals(request)
        
        if xg_result.error_message:
            raise Exception(f"xG calculation failed: {xg_result.error_message}")
        
        # Calculate total expected goals
        lambda_total = xg_result.expected_home_goals + xg_result.expected_away_goals
        
        # Calculate probabilities using Poisson distribution
        prob_over, prob_under = self._calculate_poisson_over_under(lambda_total, goal_line)
        
        # Create prediction
        prediction = Prediction(
            match_id=str(match_id),
            goal_line=goal_line,
            model_prob_over=prob_over,
            model_prob_under=prob_under,
            created_at=datetime.utcnow(),
            expected_home_goals=xg_result.expected_home_goals,
            expected_away_goals=xg_result.expected_away_goals,
        )
        
        # Store in database
        await self._store_prediction(prediction, xg_result.expected_home_goals, 
                                     xg_result.expected_away_goals, home_team, away_team, league_id)
        
        logger.info(
            f"Generated prediction for {home_team} vs {away_team}, "
            f"goal_line={goal_line}: over={prob_over:.4f}, under={prob_under:.4f}"
        )
        
        return prediction
    
    async def generate_predictions_all_lines(self, match_id: UUID, home_team: str, 
                                            away_team: str, league_id: UUID,
                                            goal_lines: List[float],
                                            home_team_id: UUID = None, away_team_id: UUID = None,
                                            season: int = None) -> List[Prediction]:
        """
        Generate predictions for all available goal lines.
        
        Args:
            match_id: Unique match identifier
            home_team: Home team name (for display)
            away_team: Away team name (for display)
            league_id: League identifier
            goal_lines: List of goal thresholds
            home_team_id: Home team UUID (optional, for efficient queries)
            away_team_id: Away team UUID (optional, for efficient queries)
            season: Season year (optional, will be looked up if not provided)
        
        Returns:
            List of Prediction objects
        """
        predictions = []
        
        for goal_line in goal_lines:
            try:
                prediction = await self.generate_prediction(
                    match_id, home_team, away_team, league_id, goal_line,
                    home_team_id, away_team_id, season
                )
                predictions.append(prediction)
            except Exception as e:
                logger.error(
                    f"Failed to generate prediction for goal_line={goal_line}: {e}",
                    exc_info=True
                )
                continue
        
        return predictions
    
    def _calculate_poisson_over_under(self, lambda_total: float, 
                                     goal_line: float) -> tuple:
        """
        Calculate P(over) and P(under) using Poisson distribution.
        
        P(under) = sum of P(k) for k = 0 to floor(goal_line)
        P(over) = 1 - P(under)
        
        Args:
            lambda_total: Expected total goals (lambda parameter)
            goal_line: Goal threshold
        
        Returns:
            Tuple of (prob_over, prob_under)
        """
        exp_neg_lambda = math.exp(-lambda_total)
        prob_under = 0.0
        
        # Sum probabilities for 0 to floor(goal_line) goals
        for k in range(int(goal_line) + 1):
            pk = (lambda_total ** k / math.factorial(k)) * exp_neg_lambda
            prob_under += pk
        
        prob_over = 1.0 - prob_under
        
        # Verify probabilities sum to 1.0
        prob_sum = prob_over + prob_under
        if abs(prob_sum - 1.0) > 1e-9:
            logger.warning(
                f"Probabilities don't sum to 1.0: {prob_sum:.10f} "
                f"(over={prob_over:.10f}, under={prob_under:.10f})"
            )
        
        return prob_over, prob_under
    
    async def _store_prediction(self, prediction: Prediction, expected_home_goals: float,
                                expected_away_goals: float, home_team: str, away_team: str,
                                league_id: UUID):
        """
        Store prediction in database.
        
        Args:
            prediction: Prediction object
            expected_home_goals: Expected home goals
            expected_away_goals: Expected away goals
            home_team: Home team name
            away_team: Away team name
            league_id: League identifier
        """
        try:
            async with self.db._get_session() as session:
                # Get league name
                league_query = text("SELECT name FROM leagues WHERE id = :league_id")
                league_result = await session.execute(league_query, {'league_id': str(league_id)})
                league_row = league_result.fetchone()
                league_name = league_row[0] if league_row else "Unknown"
                
                # Get match date
                match_query = text("SELECT fecha FROM matches WHERE id = :match_id")
                match_result = await session.execute(match_query, {'match_id': prediction.match_id})
                match_row = match_result.fetchone()
                match_date = match_row[0] if match_row else datetime.utcnow()
                
                # Insert prediction (will be updated with odds later)
                query = text("""
                    INSERT INTO match_predictions 
                    (id, match_id, home_team, away_team, league_name, match_date,
                     expected_home_goals, expected_away_goals, 
                     model_prob_over_25, model_prob_under_25, goal_line,
                     market_odds_over_25, market_odds_under_25,
                     implied_prob_over_25, implied_prob_under_25,
                     bookmaker, edge_over, edge_under, odds_timestamp, predicted_at)
                    VALUES 
                    (:id, :match_id, :home_team, :away_team, :league_name, :match_date,
                     :expected_home_goals, :expected_away_goals,
                     :model_prob_over, :model_prob_under, :goal_line,
                     0, 0, 0, 0, 'Pending', 0, 0, :predicted_at, :predicted_at)
                    ON CONFLICT (match_id, goal_line) DO UPDATE SET
                        model_prob_over_25 = EXCLUDED.model_prob_over_25,
                        model_prob_under_25 = EXCLUDED.model_prob_under_25,
                        expected_home_goals = EXCLUDED.expected_home_goals,
                        expected_away_goals = EXCLUDED.expected_away_goals,
                        predicted_at = EXCLUDED.predicted_at
                """)
                
                await session.execute(query, {
                    'id': uuid4(),
                    'match_id': prediction.match_id,
                    'home_team': home_team,
                    'away_team': away_team,
                    'league_name': league_name,
                    'match_date': match_date,
                    'expected_home_goals': float(expected_home_goals),
                    'expected_away_goals': float(expected_away_goals),
                    'model_prob_over': float(prediction.model_prob_over),
                    'model_prob_under': float(prediction.model_prob_under),
                    'goal_line': float(prediction.goal_line),
                    'predicted_at': prediction.created_at
                })
                
                await session.commit()
                
            logger.debug(f"Stored prediction for match {prediction.match_id}, goal_line={prediction.goal_line}")
            
        except Exception as e:
            logger.error(f"Error storing prediction: {e}", exc_info=True)
            raise
