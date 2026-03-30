"""
Score Matrix Builder for constructing scoreline probability matrices.

This module provides the ScoreMatrixBuilder class which builds a 7x7 matrix
of scoreline probabilities by combining home and away goal distributions.

Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6
"""

from typing import Dict, List, Tuple

from src.simulation_models import GoalDistribution, ScoreMatrix
from src.logging_config import get_logger


logger = get_logger(__name__)


class ScoreMatrixBuilder:
    """
    Construye matriz de probabilidades de marcadores.
    
    Para cada (i, j) donde i, j ∈ [0, 6]:
        P(i-j) = P(home=i) * P(away=j)
    
    Asume independencia estadística entre goles de ambos equipos.
    
    Requirements: 2.1, 2.2, 2.3, 2.4, 2.5
    """
    
    TOLERANCE = 0.001
    TOP_N_SCORES = 10
    
    def build_score_matrix(
        self,
        home_distribution: GoalDistribution,
        away_distribution: GoalDistribution
    ) -> ScoreMatrix:
        """
        Construye matriz 7x7 de probabilidades de marcadores.
        
        Para cada (i, j) donde i, j ∈ [0, 6]:
            P(i-j) = P(home=i) * P(away=j)
        
        Retorna diccionario con 49 scorelines y top 10 más probables.
        Verifica que sum(all P) ≈ 1.0 (tolerancia 0.001).
        
        Args:
            home_distribution: Distribución de goles del equipo local
            away_distribution: Distribución de goles del equipo visitante
        
        Returns:
            ScoreMatrix con 49 probabilidades y top 10 scorelines
        
        Requirements: 2.1, 2.2, 2.3, 2.4, 2.5
        """
        logger.debug(
            "Building score matrix",
            home_expected_goals=home_distribution.expected_goals,
            away_expected_goals=away_distribution.expected_goals
        )
        
        # Build probability matrix
        probabilities: Dict[str, float] = {}
        
        for home_goals in range(7):
            for away_goals in range(7):
                # P(i-j) = P(home=i) * P(away=j) - Independence assumption
                prob = (
                    home_distribution.probabilities[home_goals] *
                    away_distribution.probabilities[away_goals]
                )
                
                # Round to 6 decimal places
                prob = round(prob, 6)
                
                # Store with key format "i-j"
                key = f"{home_goals}-{away_goals}"
                probabilities[key] = prob
        
        # Calculate total probability
        total_probability = sum(probabilities.values())
        
        # Verify consistency
        if abs(total_probability - 1.0) > self.TOLERANCE:
            logger.warning(
                "Score matrix probability sum out of tolerance",
                total=total_probability,
                tolerance=self.TOLERANCE
            )
        
        # Extract top N most likely scores
        sorted_scores = sorted(
            probabilities.items(),
            key=lambda x: x[1],
            reverse=True
        )
        most_likely_scores = sorted_scores[:self.TOP_N_SCORES]
        
        logger.debug(
            "Score matrix built",
            total_scorelines=len(probabilities),
            total_probability=total_probability,
            most_likely_score=most_likely_scores[0] if most_likely_scores else None
        )
        
        return ScoreMatrix(
            probabilities=probabilities,
            total_probability=round(total_probability, 6),
            most_likely_scores=most_likely_scores
        )
