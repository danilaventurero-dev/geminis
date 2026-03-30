"""
Rating Calculator for converting team statistics into comparable ratings.

This module provides pure functions for calculating attack and defense ratings
using weighted formulas that combine season and recent form statistics.
"""

import logging
from typing import Optional

from src.prediction_models import (
    TeamSeasonStatistics,
    TeamRecentForm,
    LeagueAverages,
    TeamRatings
)


logger = logging.getLogger(__name__)


class RatingCalculator:
    """Pure functions for calculating team ratings."""
    
    def calculate_attack_rating(
        self,
        team_stats: TeamSeasonStatistics,
        recent_form: TeamRecentForm,
        league_averages: LeagueAverages,
        is_home: bool
    ) -> Optional[float]:
        """
        Calculate Attack Rating using ONLY goals (no xG).
        
        Formula (simplified without xG):
        - weighted_season = avg_goals / league_avg_goals
        - weighted_recent = last5_goals / league_avg_goals
        - attack_rating = 0.6 * weighted_season + 0.4 * weighted_recent
        - adjusted_rating = 0.7 * attack_rating + 0.3 * 1.0  (shrinkage)
        
        Args:
            team_stats: Season statistics for the team
            recent_form: Recent form statistics
            league_averages: League averages for normalization
            is_home: True if calculating for home context, False for away
            
        Returns:
            Attack rating or None if any required statistic is null
        """
        # Select appropriate statistics based on home/away context
        if is_home:
            avg_goals = team_stats.avg_home_goals_scored
            league_avg_goals = league_averages.league_avg_home_goals
        else:
            avg_goals = team_stats.avg_away_goals_scored
            league_avg_goals = league_averages.league_avg_away_goals
        
        # Check for null values
        if any(v is None for v in [
            avg_goals, league_avg_goals,
            recent_form.last5_goals_scored
        ]):
            logger.debug(f"Null values found in attack rating calculation for {team_stats.team_name}")
            return None
        
        # Avoid division by zero
        if league_avg_goals == 0:
            logger.warning(f"League average goals is zero for league {league_averages.league_id}")
            return None
        
        # Calculate weighted season attack (using ONLY goals)
        weighted_season_attack = avg_goals / league_avg_goals
        
        # Calculate weighted recent attack (using ONLY goals)
        weighted_recent_attack = recent_form.last5_goals_scored / league_avg_goals
        
        # Calculate raw attack rating (REBALANCED: 75% season, 25% recent)
        raw_attack_rating = 0.75 * weighted_season_attack + 0.25 * weighted_recent_attack
        
        # Apply shrinkage to reduce extremes (v1.1)
        attack_rating = 0.7 * raw_attack_rating + 0.3 * 1.0
        
        logger.debug(f"Attack rating for {team_stats.team_name} ({'home' if is_home else 'away'}): raw={raw_attack_rating:.3f}, adjusted={attack_rating:.3f}")
        return attack_rating
    
    def calculate_defense_rating(
        self,
        team_stats: TeamSeasonStatistics,
        recent_form: TeamRecentForm,
        league_averages: LeagueAverages,
        is_home: bool
    ) -> Optional[float]:
        """
        Calculate Defense Rating using ONLY goals (no xG).
        
        Formula (simplified without xG):
        - weighted_season = avg_goals_conceded / league_avg_goals_conceded
        - weighted_recent = last5_goals_conceded / league_avg_goals_conceded
        - defense_rating = 0.6 * weighted_season + 0.4 * weighted_recent
        - adjusted_rating = 0.7 * defense_rating + 0.3 * 1.0  (shrinkage)
        
        Args:
            team_stats: Season statistics for the team
            recent_form: Recent form statistics
            league_averages: League averages for normalization
            is_home: True if calculating for home context, False for away
            
        Returns:
            Defense rating or None if any required statistic is null
        """
        # Select appropriate statistics based on home/away context
        if is_home:
            avg_goals_conceded = team_stats.avg_home_goals_conceded
            league_avg_goals_conceded = league_averages.league_avg_away_goals  # Opponents' goals
        else:
            avg_goals_conceded = team_stats.avg_away_goals_conceded
            league_avg_goals_conceded = league_averages.league_avg_home_goals  # Opponents' goals
        
        # Check for null values
        if any(v is None for v in [
            avg_goals_conceded, league_avg_goals_conceded,
            recent_form.last5_goals_conceded
        ]):
            logger.debug(f"Null values found in defense rating calculation for {team_stats.team_name}")
            return None
        
        # Avoid division by zero
        if league_avg_goals_conceded == 0:
            logger.warning(f"League average goals conceded is zero for league {league_averages.league_id}")
            return None
        
        # Calculate weighted season defense (using ONLY goals)
        weighted_season_defense = avg_goals_conceded / league_avg_goals_conceded
        
        # Calculate weighted recent defense (using ONLY goals)
        weighted_recent_defense = recent_form.last5_goals_conceded / league_avg_goals_conceded
        
        # Calculate raw defense rating (REBALANCED: 75% season, 25% recent)
        raw_defense_rating = 0.75 * weighted_season_defense + 0.25 * weighted_recent_defense
        
        # Apply shrinkage to reduce extremes (v1.1)
        defense_rating = 0.7 * raw_defense_rating + 0.3 * 1.0
        
        logger.debug(f"Defense rating for {team_stats.team_name} ({'home' if is_home else 'away'}): raw={raw_defense_rating:.3f}, adjusted={defense_rating:.3f}")
        return defense_rating
    
    def calculate_team_ratings(
        self,
        team_stats: TeamSeasonStatistics,
        recent_form: TeamRecentForm,
        league_averages: LeagueAverages,
        is_home: bool
    ) -> TeamRatings:
        """
        Calculate both attack and defense ratings for a team.
        
        Args:
            team_stats: Season statistics for the team
            recent_form: Recent form statistics
            league_averages: League averages for normalization
            is_home: True if calculating for home context, False for away
            
        Returns:
            TeamRatings with both attack and defense ratings
        """
        attack_rating = self.calculate_attack_rating(
            team_stats, recent_form, league_averages, is_home
        )
        defense_rating = self.calculate_defense_rating(
            team_stats, recent_form, league_averages, is_home
        )
        
        return TeamRatings(
            team_name=team_stats.team_name,
            attack_rating=attack_rating,
            defense_rating=defense_rating,
            is_home=is_home
        )
