"""
Market Probability Aggregator for calculating betting market probabilities.

This module provides the MarketProbabilityAggregator class which aggregates
scoreline probabilities into betting market probabilities (1X2, Over/Under, BTTS).

Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 5.1, 5.2, 5.3, 5.4, 5.5
"""

from typing import Tuple

from src.simulation_models import ScoreMatrix, MarketProbabilities
from src.logging_config import get_logger


logger = get_logger(__name__)


class MarketProbabilityAggregator:
    """
    Agrega probabilidades de scorelines por mercado de apuestas.
    
    Calcula probabilidades para:
    - 1X2: Home win, Draw, Away win
    - Over/Under 2.5: Over, Under
    - BTTS: Both teams to score (Yes/No)
    
    Requirements: 3.1, 4.1, 5.1
    """
    
    TOLERANCE = 0.001
    DECIMAL_PLACES = 4
    
    def aggregate_1x2_market(
        self,
        score_matrix: ScoreMatrix
    ) -> Tuple[float, float, float]:
        """
        Calcula probabilidades de resultado (1X2).
        
        - prob_home_win = sum(P(i-j) for all i > j)
        - prob_draw = sum(P(i-j) for all i = j)
        - prob_away_win = sum(P(i-j) for all i < j)
        
        Verifica: sum ≈ 1.0
        
        Args:
            score_matrix: Matriz de probabilidades de marcadores
        
        Returns:
            Tuple of (prob_home_win, prob_draw, prob_away_win)
        
        Requirements: 3.1, 3.2, 3.3, 3.4
        """
        prob_home_win = 0.0
        prob_draw = 0.0
        prob_away_win = 0.0
        
        for scoreline, prob in score_matrix.probabilities.items():
            home_goals, away_goals = map(int, scoreline.split('-'))
            
            if home_goals > away_goals:
                prob_home_win += prob
            elif home_goals == away_goals:
                prob_draw += prob
            else:  # home_goals < away_goals
                prob_away_win += prob
        
        # Verify consistency
        total = prob_home_win + prob_draw + prob_away_win
        if abs(total - 1.0) > self.TOLERANCE:
            logger.warning(
                "1X2 market probabilities sum out of tolerance",
                total=total,
                tolerance=self.TOLERANCE
            )
        
        # Round to 4 decimal places
        prob_home_win = round(prob_home_win, self.DECIMAL_PLACES)
        prob_draw = round(prob_draw, self.DECIMAL_PLACES)
        prob_away_win = round(prob_away_win, self.DECIMAL_PLACES)
        
        logger.debug(
            "1X2 market calculated",
            prob_home_win=prob_home_win,
            prob_draw=prob_draw,
            prob_away_win=prob_away_win,
            total=total
        )
        
        return prob_home_win, prob_draw, prob_away_win
    
    def aggregate_over_under_market(
        self,
        score_matrix: ScoreMatrix,
        goal_line: float = 2.5
    ) -> Tuple[float, float]:
        """
        Calcula probabilidades de over/under para cualquier línea de goles.
        
        - prob_over = sum(P(i-j) for all i + j > goal_line)
        - prob_under = sum(P(i-j) for all i + j <= goal_line)
        
        Verifica: sum ≈ 1.0
        
        Args:
            score_matrix: Matriz de probabilidades de marcadores
            goal_line: Línea de goles (2.5, 3.5, etc.)
        
        Returns:
            Tuple of (prob_over, prob_under)
        
        Requirements: 4.1, 4.2, 4.3
        """
        prob_over = 0.0
        prob_under = 0.0
        
        for scoreline, prob in score_matrix.probabilities.items():
            home_goals, away_goals = map(int, scoreline.split('-'))
            total_goals = home_goals + away_goals
            
            if total_goals > goal_line:
                prob_over += prob
            else:  # total_goals <= goal_line
                prob_under += prob
        
        # Verify consistency
        total = prob_over + prob_under
        if abs(total - 1.0) > self.TOLERANCE:
            logger.warning(
                "Over/Under market probabilities sum out of tolerance",
                total=total,
                tolerance=self.TOLERANCE,
                goal_line=goal_line
            )
        
        # Round to 4 decimal places
        prob_over = round(prob_over, self.DECIMAL_PLACES)
        prob_under = round(prob_under, self.DECIMAL_PLACES)
        
        logger.debug(
            "Over/Under market calculated",
            goal_line=goal_line,
            prob_over=prob_over,
            prob_under=prob_under,
            total=total
        )
        
        return prob_over, prob_under
    
    def aggregate_btts_market(
        self,
        score_matrix: ScoreMatrix
    ) -> Tuple[float, float]:
        """
        Calcula probabilidades de both teams to score.
        
        - prob_btts_yes = sum(P(i-j) for all i > 0 AND j > 0)
        - prob_btts_no = sum(P(i-j) for all i = 0 OR j = 0)
        
        Verifica: sum ≈ 1.0
        
        Args:
            score_matrix: Matriz de probabilidades de marcadores
        
        Returns:
            Tuple of (prob_btts_yes, prob_btts_no)
        
        Requirements: 5.1, 5.2, 5.3
        """
        prob_btts_yes = 0.0
        prob_btts_no = 0.0
        
        for scoreline, prob in score_matrix.probabilities.items():
            home_goals, away_goals = map(int, scoreline.split('-'))
            
            if home_goals > 0 and away_goals > 0:
                prob_btts_yes += prob
            else:  # home_goals = 0 OR away_goals = 0
                prob_btts_no += prob
        
        # Verify consistency
        total = prob_btts_yes + prob_btts_no
        if abs(total - 1.0) > self.TOLERANCE:
            logger.warning(
                "BTTS market probabilities sum out of tolerance",
                total=total,
                tolerance=self.TOLERANCE
            )
        
        # Round to 4 decimal places
        prob_btts_yes = round(prob_btts_yes, self.DECIMAL_PLACES)
        prob_btts_no = round(prob_btts_no, self.DECIMAL_PLACES)
        
        logger.debug(
            "BTTS market calculated",
            prob_btts_yes=prob_btts_yes,
            prob_btts_no=prob_btts_no,
            total=total
        )
        
        return prob_btts_yes, prob_btts_no
    
    def aggregate_all_markets(
        self,
        score_matrix: ScoreMatrix,
        goal_line: float = 2.5
    ) -> MarketProbabilities:
        """
        Calcula probabilidades de todos los mercados.
        
        Invoca los tres métodos anteriores y retorna resultado consolidado.
        Formatea todas las probabilidades a 4 decimales.
        
        Args:
            score_matrix: Matriz de probabilidades de marcadores
            goal_line: Línea de goles para Over/Under (default 2.5)
        
        Returns:
            MarketProbabilities con todas las probabilidades de mercados
        
        Requirements: 3.1, 4.1, 5.1
        """
        logger.debug(f"Aggregating all market probabilities (goal_line={goal_line})")
        
        # Calculate each market
        prob_home_win, prob_draw, prob_away_win = self.aggregate_1x2_market(score_matrix)
        prob_over_25, prob_under_25 = self.aggregate_over_under_market(score_matrix, goal_line)
        prob_btts_yes, prob_btts_no = self.aggregate_btts_market(score_matrix)
        
        logger.info(
            "All market probabilities calculated",
            goal_line=goal_line,
            prob_home_win=prob_home_win,
            prob_draw=prob_draw,
            prob_away_win=prob_away_win,
            prob_over_25=prob_over_25,
            prob_under_25=prob_under_25,
            prob_btts_yes=prob_btts_yes,
            prob_btts_no=prob_btts_no
        )
        
        return MarketProbabilities(
            prob_home_win=prob_home_win,
            prob_draw=prob_draw,
            prob_away_win=prob_away_win,
            prob_over_25=prob_over_25,
            prob_under_25=prob_under_25,
            prob_btts_yes=prob_btts_yes,
            prob_btts_no=prob_btts_no
        )
