"""
Goal Distribution Service for calculating Poisson distributions.

This module provides the GoalDistributionService class which calculates
Poisson probability distributions for expected goals in football matches.

Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6
"""

import math
from typing import List

from src.simulation_models import GoalDistribution
from src.logging_config import get_logger


logger = get_logger(__name__)


class GoalDistributionService:
    """
    Calculates Poisson distributions for expected goals.
    
    Uses the Poisson formula: P(k) = (λ^k * e^-λ) / k!
    where λ = expected_goals and k = number of goals (0-6).
    
    Requirements: 1.1, 1.2, 1.3, 1.4
    """
    
    MAX_GOALS = 6
    MIN_EXPECTED_GOALS = 0.1
    MAX_EXPECTED_GOALS = 5.0
    NORMALIZATION_THRESHOLD = 0.999
    
    # Pre-calculated factorials for performance
    _FACTORIALS = [
        1,      # 0!
        1,      # 1!
        2,      # 2!
        6,      # 3!
        24,     # 4!
        120,    # 5!
        720,    # 6!
    ]
    
    def calculate_poisson_distribution(
        self,
        expected_goals: float
    ) -> GoalDistribution:
        """
        Calcula distribución de Poisson para goles esperados.
        
        Fórmula: P(k) = (λ^k * e^-λ) / k! donde λ = expected_goals
        
        Trunca en 6 goles y normaliza si sum(P) < 0.999.
        Retorna GoalDistribution con 7 probabilidades.
        
        Args:
            expected_goals: Expected goals value (lambda parameter)
        
        Returns:
            GoalDistribution with probabilities for 0-6 goals
        
        Raises:
            ValueError: Si expected_goals < 0.1 o > 5.0
        
        Requirements: 1.1, 1.2, 1.3, 1.4
        """
        # Validate input
        if expected_goals < self.MIN_EXPECTED_GOALS:
            raise ValueError(
                f"Invalid expected goals: {expected_goals} is too low "
                f"(minimum: {self.MIN_EXPECTED_GOALS})"
            )
        
        if expected_goals > self.MAX_EXPECTED_GOALS:
            raise ValueError(
                f"Invalid expected goals: {expected_goals} is too high "
                f"(maximum: {self.MAX_EXPECTED_GOALS})"
            )
        
        logger.debug(
            "Calculating Poisson distribution",
            expected_goals=expected_goals
        )
        
        # Calculate Poisson probabilities
        probabilities = self._calculate_probabilities(expected_goals)
        
        # Check if normalization is needed
        total = sum(probabilities)
        is_normalized = False
        
        if total < self.NORMALIZATION_THRESHOLD:
            logger.debug(
                "Normalizing distribution",
                original_sum=total,
                expected_goals=expected_goals
            )
            probabilities = [p / total for p in probabilities]
            is_normalized = True
        
        # Round to 6 decimal places
        probabilities = [round(p, 6) for p in probabilities]
        
        logger.debug(
            "Poisson distribution calculated",
            expected_goals=expected_goals,
            sum=sum(probabilities),
            is_normalized=is_normalized
        )
        
        return GoalDistribution(
            expected_goals=expected_goals,
            probabilities=probabilities,
            is_normalized=is_normalized
        )
    
    def _calculate_probabilities(self, lambda_param: float) -> List[float]:
        """
        Calculate raw Poisson probabilities for k = 0 to MAX_GOALS.
        
        Args:
            lambda_param: Expected goals (λ parameter)
        
        Returns:
            List of probabilities for 0-6 goals
        """
        probabilities = []
        exp_neg_lambda = math.exp(-lambda_param)
        
        for k in range(self.MAX_GOALS + 1):
            # P(k) = (λ^k * e^-λ) / k!
            lambda_power_k = lambda_param ** k
            factorial_k = self._FACTORIALS[k]
            
            prob = (lambda_power_k * exp_neg_lambda) / factorial_k
            probabilities.append(prob)
        
        return probabilities
