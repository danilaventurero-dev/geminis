"""
Odds and probability calculations for value detection.
"""

from typing import List, Tuple
import logging


logger = logging.getLogger(__name__)


class OddsCalculator:
    """Calculator for odds normalization and probability calculations."""
    
    @staticmethod
    def calculate_implied_probability(odds: float) -> float:
        """
        Calculate implied probability from decimal odds.
        
        Formula: 1 / odds
        
        Args:
            odds: Decimal odds (e.g., 2.05)
        
        Returns:
            Probability as decimal (0.0 - 1.0)
        
        Example:
            >>> OddsCalculator.calculate_implied_probability(2.05)
            0.4878
        """
        # Convert to float if Decimal
        odds = float(odds)
        
        if odds <= 1.0:
            raise ValueError(f"Odds must be > 1.0, got {odds}")
        
        return 1.0 / odds
    
    @staticmethod
    def calculate_margin(odds_list: List[float]) -> float:
        """
        Calculate bookmaker margin (overround).
        
        Formula: sum(1/odds for each outcome) - 1
        
        Args:
            odds_list: List of odds for all outcomes
        
        Returns:
            Margin as decimal (e.g., 0.05 = 5%)
        
        Example:
            >>> OddsCalculator.calculate_margin([2.05, 1.85])
            0.0285  # 2.85% margin
        """
        implied_probs = [1.0 / odds for odds in odds_list]
        return sum(implied_probs) - 1.0
    
    @staticmethod
    def remove_margin(odds_list: List[float]) -> List[float]:
        """
        Remove bookmaker margin from odds to get fair probabilities.
        
        Normalizes implied probabilities to sum to 1.0
        
        Args:
            odds_list: List of odds for all outcomes
        
        Returns:
            List of fair probabilities (sum = 1.0)
        
        Example:
            >>> OddsCalculator.remove_margin([2.05, 1.85])
            [0.4741, 0.5259]  # Fair probabilities
        """
        implied_probs = [1.0 / odds for odds in odds_list]
        total = sum(implied_probs)
        return [prob / total for prob in implied_probs]
    
    @staticmethod
    def calculate_edge(model_probability: float, implied_probability: float) -> float:
        """
        Calculate edge between model and market.
        
        Formula: model_prob - implied_prob
        
        Args:
            model_probability: Model's probability estimate
            implied_probability: Market's implied probability
        
        Returns:
            Edge as decimal (e.g., 0.092 = 9.2%)
        
        Example:
            >>> OddsCalculator.calculate_edge(0.58, 0.488)
            0.092  # 9.2% edge
        """
        return model_probability - implied_probability
    
    @staticmethod
    def calculate_expected_value(model_probability: float, odds: float) -> float:
        """
        Calculate expected value (EV) of a bet.
        
        Formula: (model_prob * (odds - 1)) - (1 - model_prob)
        
        Args:
            model_probability: Model's probability estimate
            odds: Decimal odds
        
        Returns:
            EV as decimal (e.g., 0.189 = 18.9% return per unit)
        
        Example:
            >>> OddsCalculator.calculate_expected_value(0.58, 2.05)
            0.189  # 18.9% expected return
        """
        # Convert to float if Decimal
        odds = float(odds)
        
        win_amount = model_probability * (odds - 1)
        loss_amount = 1 - model_probability
        return win_amount - loss_amount
    
    @staticmethod
    def validate_odds(odds: float, min_odds: float = 1.01, max_odds: float = 100.0) -> bool:
        """
        Validate odds are in reasonable range.
        
        Args:
            odds: Odds to validate
            min_odds: Minimum acceptable odds
            max_odds: Maximum acceptable odds
        
        Returns:
            True if valid, False otherwise
        """
        return min_odds <= odds <= max_odds


class StakeCalculator:
    """Calculator for stake sizing based on edge."""
    
    def __init__(
        self,
        no_bet_threshold: float = 0.05,
        one_unit_range: Tuple[float, float] = (0.05, 0.08),
        two_unit_range: Tuple[float, float] = (0.08, 0.12),
        three_unit_threshold: float = 0.12
    ):
        """
        Initialize stake calculator with thresholds.
        
        Args:
            no_bet_threshold: Minimum edge to bet (default 5%)
            one_unit_range: Edge range for 1 unit (default 5-8%)
            two_unit_range: Edge range for 2 units (default 8-12%)
            three_unit_threshold: Minimum edge for 3 units (default 12%)
        """
        self.no_bet_threshold = no_bet_threshold
        self.one_unit_range = one_unit_range
        self.two_unit_range = two_unit_range
        self.three_unit_threshold = three_unit_threshold
    
    def calculate_stake(self, edge: float) -> int:
        """
        Calculate stake in units based on edge.
        
        Rules:
        - edge < 5% → 0 units (no bet)
        - 5-8% → 1 unit
        - 8-12% → 2 units
        - 12%+ → 3 units
        
        Args:
            edge: Edge as decimal (e.g., 0.092 = 9.2%)
        
        Returns:
            Stake in units (0-3)
        
        Example:
            >>> calc = StakeCalculator()
            >>> calc.calculate_stake(0.092)
            2  # 9.2% edge → 2 units
        """
        if edge < self.no_bet_threshold:
            return 0
        elif self.one_unit_range[0] <= edge < self.one_unit_range[1]:
            return 1
        elif self.two_unit_range[0] <= edge < self.two_unit_range[1]:
            return 2
        else:  # edge >= three_unit_threshold
            return 3
    
    def calculate_kelly_stake(
        self,
        edge: float,
        odds: float,
        kelly_fraction: float = 0.25
    ) -> float:
        """
        Calculate Kelly Criterion stake (fractional Kelly).
        
        Formula: (edge / (odds - 1)) * kelly_fraction
        
        Args:
            edge: Edge as decimal
            odds: Decimal odds
            kelly_fraction: Fraction of Kelly to use (default 0.25 = quarter Kelly)
        
        Returns:
            Stake as fraction of bankroll
        
        Note:
            This is for future enhancement. Not used in v1.
        """
        if edge <= 0:
            return 0.0
        
        kelly = edge / (odds - 1)
        return kelly * kelly_fraction
