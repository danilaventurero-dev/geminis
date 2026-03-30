"""
Expected Goals Calculator for predicting match outcomes.

This module provides pure functions for calculating expected goals
using team ratings and league averages.
"""

import logging
from typing import Optional, Tuple

from src.prediction_models import TeamRatings, LeagueAverages


logger = logging.getLogger(__name__)


class ExpectedGoalsCalculator:
    """Pure functions for calculating expected goals."""
    
    HOME_ADVANTAGE_FACTOR = 1.10
    
    # Guardrails v1.2 - Relaxed limits to allow model to breathe
    MIN_HOME_GOALS = 0.5
    MAX_HOME_GOALS = 3.5
    MIN_AWAY_GOALS = 0.3
    MAX_AWAY_GOALS = 3.0
    MIN_TOTAL_GOALS = 0.8
    MAX_TOTAL_GOALS = 5.0
    
    def _apply_guardrails(self, home_goals: float, away_goals: float) -> Tuple[float, float]:
        """
        Apply guardrails to expected goals to prevent extreme values (v1.2 - relaxed).
        
        Args:
            home_goals: Raw expected home goals
            away_goals: Raw expected away goals
            
        Returns:
            Tuple of clamped (home_goals, away_goals)
        """
        # Clamp individual values
        home_clamped = max(self.MIN_HOME_GOALS, min(self.MAX_HOME_GOALS, home_goals))
        away_clamped = max(self.MIN_AWAY_GOALS, min(self.MAX_AWAY_GOALS, away_goals))
        
        # Check total
        total = home_clamped + away_clamped
        
        if total < self.MIN_TOTAL_GOALS:
            # Scale up proportionally
            scale = self.MIN_TOTAL_GOALS / total
            home_clamped *= scale
            away_clamped *= scale
        elif total > self.MAX_TOTAL_GOALS:
            # Scale down proportionally
            scale = self.MAX_TOTAL_GOALS / total
            home_clamped *= scale
            away_clamped *= scale
        
        if home_goals != home_clamped or away_goals != away_clamped:
            logger.debug(f"Guardrails applied: {home_goals:.2f}-{away_goals:.2f} → {home_clamped:.2f}-{away_clamped:.2f}")
        
        return (home_clamped, away_clamped)
    
    def calculate_expected_goals(
        self,
        home_ratings: TeamRatings,
        away_ratings: TeamRatings,
        league_averages: LeagueAverages
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Calculate expected goals for both teams.
        
        Formulas:
        - expected_home_goals = league_avg_home_goals * home_attack * away_defense * 1.10
        - expected_away_goals = league_avg_away_goals * away_attack * home_defense
        
        Args:
            home_ratings: Ratings for the home team
            away_ratings: Ratings for the away team
            league_averages: League averages for the match
            
        Returns:
            Tuple of (expected_home_goals, expected_away_goals) or (None, None) if any input is null
        """
        # Check for null values
        if any(v is None for v in [
            home_ratings.attack_rating,
            home_ratings.defense_rating,
            away_ratings.attack_rating,
            away_ratings.defense_rating,
            league_averages.league_avg_home_goals,
            league_averages.league_avg_away_goals
        ]):
            logger.debug("Null values found in expected goals calculation")
            return (None, None)
        
        # Calculate expected home goals
        expected_home_goals = (
            league_averages.league_avg_home_goals *
            home_ratings.attack_rating *
            away_ratings.defense_rating *
            self.HOME_ADVANTAGE_FACTOR
        )
        
        # Calculate expected away goals
        expected_away_goals = (
            league_averages.league_avg_away_goals *
            away_ratings.attack_rating *
            home_ratings.defense_rating
        )
        
        # Apply guardrails (v1.2 - relaxed)
        expected_home_goals, expected_away_goals = self._apply_guardrails(
            expected_home_goals, expected_away_goals
        )
        
        # Round to 2 decimal places
        expected_home_goals = round(expected_home_goals, 2)
        expected_away_goals = round(expected_away_goals, 2)
        
        logger.debug(f"Expected goals: Home {expected_home_goals}, Away {expected_away_goals}")
        
        return (expected_home_goals, expected_away_goals)
