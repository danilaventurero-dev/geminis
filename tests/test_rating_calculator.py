"""
Unit tests for RatingCalculator.
"""

import pytest
from uuid import uuid4

from src.rating_calculator import RatingCalculator
from src.prediction_models import (
    TeamSeasonStatistics,
    TeamRecentForm,
    LeagueAverages
)


@pytest.fixture
def calculator():
    """Create a RatingCalculator instance."""
    return RatingCalculator()


@pytest.fixture
def team_stats():
    """Create sample team season statistics."""
    return TeamSeasonStatistics(
        team_name="Team A",
        league_id=uuid4(),
        avg_home_goals_scored=1.8,
        avg_home_goals_conceded=1.2,
        avg_home_xg=1.6,
        avg_home_xga=1.1,
        home_matches_count=10,
        avg_away_goals_scored=1.2,
        avg_away_goals_conceded=1.5,
        avg_away_xg=1.1,
        avg_away_xga=1.4,
        away_matches_count=10
    )


@pytest.fixture
def recent_form():
    """Create sample recent form statistics."""
    return TeamRecentForm(
        team_name="Team A",
        last5_goals_scored=2.0,
        last5_goals_conceded=1.0,
        last5_xg=1.8,
        last5_xga=0.9,
        matches_count=5
    )


@pytest.fixture
def league_averages():
    """Create sample league averages."""
    return LeagueAverages(
        league_id=uuid4(),
        season=2024,
        league_avg_home_goals=1.5,
        league_avg_away_goals=1.2,
        league_avg_home_xg=1.4,
        league_avg_away_xg=1.1,
        matches_count=100
    )


def test_calculate_attack_rating_home(calculator, team_stats, recent_form, league_averages):
    """Test attack rating calculation for home context."""
    rating = calculator.calculate_attack_rating(
        team_stats, recent_form, league_averages, is_home=True
    )
    
    assert rating is not None
    assert isinstance(rating, float)
    assert 0.5 <= rating <= 1.5  # Reasonable range


def test_calculate_attack_rating_away(calculator, team_stats, recent_form, league_averages):
    """Test attack rating calculation for away context."""
    rating = calculator.calculate_attack_rating(
        team_stats, recent_form, league_averages, is_home=False
    )
    
    assert rating is not None
    assert isinstance(rating, float)
    assert 0.5 <= rating <= 1.5


def test_calculate_attack_rating_with_null_values(calculator, team_stats, recent_form, league_averages):
    """Test attack rating returns None when inputs are null."""
    # Set a required value to None
    team_stats.avg_home_xg = None
    
    rating = calculator.calculate_attack_rating(
        team_stats, recent_form, league_averages, is_home=True
    )
    
    assert rating is None


def test_calculate_defense_rating_home(calculator, team_stats, recent_form, league_averages):
    """Test defense rating calculation for home context."""
    rating = calculator.calculate_defense_rating(
        team_stats, recent_form, league_averages, is_home=True
    )
    
    assert rating is not None
    assert isinstance(rating, float)
    assert 0.5 <= rating <= 1.5


def test_calculate_defense_rating_away(calculator, team_stats, recent_form, league_averages):
    """Test defense rating calculation for away context."""
    rating = calculator.calculate_defense_rating(
        team_stats, recent_form, league_averages, is_home=False
    )
    
    assert rating is not None
    assert isinstance(rating, float)
    assert 0.5 <= rating <= 1.5


def test_calculate_defense_rating_with_null_values(calculator, team_stats, recent_form, league_averages):
    """Test defense rating returns None when inputs are null."""
    recent_form.last5_xga = None
    
    rating = calculator.calculate_defense_rating(
        team_stats, recent_form, league_averages, is_home=True
    )
    
    assert rating is None


def test_calculate_team_ratings(calculator, team_stats, recent_form, league_averages):
    """Test calculating both attack and defense ratings."""
    ratings = calculator.calculate_team_ratings(
        team_stats, recent_form, league_averages, is_home=True
    )
    
    assert ratings.team_name == "Team A"
    assert ratings.is_home is True
    assert ratings.attack_rating is not None
    assert ratings.defense_rating is not None


def test_attack_rating_formula(calculator):
    """Test the exact attack rating formula."""
    team_stats = TeamSeasonStatistics(
        team_name="Test",
        league_id=uuid4(),
        avg_home_goals_scored=1.5,
        avg_home_goals_conceded=1.0,
        avg_home_xg=1.4,
        avg_home_xga=1.0,
        home_matches_count=10,
        avg_away_goals_scored=1.0,
        avg_away_goals_conceded=1.5,
        avg_away_xg=1.0,
        avg_away_xga=1.4,
        away_matches_count=10
    )
    
    recent_form = TeamRecentForm(
        team_name="Test",
        last5_goals_scored=2.0,
        last5_goals_conceded=1.0,
        last5_xg=1.8,
        last5_xga=1.0,
        matches_count=5
    )
    
    league_averages = LeagueAverages(
        league_id=uuid4(),
        season=2024,
        league_avg_home_goals=1.5,
        league_avg_away_goals=1.2,
        league_avg_home_xg=1.4,
        league_avg_away_xg=1.1,
        matches_count=100
    )
    
    rating = calculator.calculate_attack_rating(
        team_stats, recent_form, league_averages, is_home=True
    )
    
    # Manual calculation
    # weighted_season = (0.7 * 1.4 + 0.3 * 1.5) / 1.4 = 1.021428...
    # weighted_recent = (0.7 * 1.8 + 0.3 * 2.0) / 1.4 = 1.328571...
    # attack_rating = 0.6 * 1.021428 + 0.4 * 1.328571 = 1.144285...
    
    expected = 0.6 * ((0.7 * 1.4 + 0.3 * 1.5) / 1.4) + 0.4 * ((0.7 * 1.8 + 0.3 * 2.0) / 1.4)
    assert abs(rating - expected) < 0.001
