"""
Margin Remover for calculating fair probabilities from market odds.

Removes bookmaker margin using proportional method to get true implied probabilities.
"""

import logging
from typing import Tuple


logger = logging.getLogger(__name__)


class MarginRemover:
    """
    Removes bookmaker margin from odds to calculate fair probabilities.
    
    Uses proportional margin removal method:
    - Calculate raw implied probabilities from odds
    - Calculate total margin
    - Normalize probabilities to sum to 1.0
    """
    
    def __init__(self):
        """Initialize margin remover."""
        pass
    
    def remove_margin(self, over_odds: float, under_odds: float) -> Tuple[float, float]:
        """
        Remove bookmaker margin using proportional method.
        
        Formula:
        1. raw_prob_over = 1 / over_odds
        2. raw_prob_under = 1 / under_odds
        3. total = raw_prob_over + raw_prob_under
        4. fair_prob_over = raw_prob_over / total
        5. fair_prob_under = raw_prob_under / total
        
        This ensures fair probabilities sum to exactly 1.0.
        
        Args:
            over_odds: Decimal odds for over
            under_odds: Decimal odds for under
        
        Returns:
            Tuple of (over_prob, under_prob) with margin removed
        
        Raises:
            ValueError: If odds are invalid (< 1.0)
        """
        # Validate odds
        if over_odds < 1.0 or under_odds < 1.0:
            raise ValueError(f"Invalid odds: over={over_odds}, under={under_odds}. Odds must be >= 1.0")
        
        # Calculate raw implied probabilities
        raw_prob_over = 1.0 / over_odds
        raw_prob_under = 1.0 / under_odds
        
        # Calculate total (includes margin)
        total = raw_prob_over + raw_prob_under
        
        # Calculate margin
        margin = total - 1.0
        
        # Normalize to remove margin (proportional method)
        fair_prob_over = raw_prob_over / total
        fair_prob_under = raw_prob_under / total
        
        # Verify probabilities sum to 1.0 (within floating point precision)
        prob_sum = fair_prob_over + fair_prob_under
        if abs(prob_sum - 1.0) > 1e-9:
            logger.warning(
                f"Fair probabilities don't sum to 1.0: {prob_sum:.10f} "
                f"(over={fair_prob_over:.10f}, under={fair_prob_under:.10f})"
            )
        
        logger.debug(
            f"Margin removal: odds=({over_odds:.2f}, {under_odds:.2f}), "
            f"margin={margin:.4f}, "
            f"fair_probs=({fair_prob_over:.4f}, {fair_prob_under:.4f})"
        )
        
        return fair_prob_over, fair_prob_under
    
    def calculate_margin(self, over_odds: float, under_odds: float) -> float:
        """
        Calculate the bookmaker margin percentage.
        
        Margin = (1/over_odds + 1/under_odds) - 1.0
        
        Args:
            over_odds: Decimal odds for over
            under_odds: Decimal odds for under
        
        Returns:
            Margin as decimal (e.g., 0.05 for 5% margin)
        
        Raises:
            ValueError: If odds are invalid (< 1.0)
        """
        # Validate odds
        if over_odds < 1.0 or under_odds < 1.0:
            raise ValueError(f"Invalid odds: over={over_odds}, under={under_odds}. Odds must be >= 1.0")
        
        # Calculate implied probabilities
        implied_over = 1.0 / over_odds
        implied_under = 1.0 / under_odds
        
        # Margin is the overround
        margin = (implied_over + implied_under) - 1.0
        
        return margin
    
    def get_raw_probabilities(self, over_odds: float, under_odds: float) -> Tuple[float, float]:
        """
        Get raw implied probabilities without margin removal.
        
        Args:
            over_odds: Decimal odds for over
            under_odds: Decimal odds for under
        
        Returns:
            Tuple of (raw_prob_over, raw_prob_under)
        
        Raises:
            ValueError: If odds are invalid (< 1.0)
        """
        # Validate odds
        if over_odds < 1.0 or under_odds < 1.0:
            raise ValueError(f"Invalid odds: over={over_odds}, under={under_odds}. Odds must be >= 1.0")
        
        raw_prob_over = 1.0 / over_odds
        raw_prob_under = 1.0 / under_odds
        
        return raw_prob_over, raw_prob_under
