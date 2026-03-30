"""
Unit tests for ExpectedGoalsCalculator.
"""

import pytest
from uuid import uuid4

from src.expected_goals_calculator import ExpectedGoalsCalculator
from src.prediction_models import TeamRatings, LeagueAverages


@pytest.fixture
def calculator():
    """Create an ExpectedGoalsCalculator instance."""
    return ExpectedGoalsCalculator()


@pytest.fixture
def home_ratings():
    """Create sample home team ratings."""
    return TeamRatings(
        team_name="Home Team",
        attack_rating=1.2,
        defense_rating=0.9,
        is_home=True
    )


@pytest.fixture
def away_ratings():
    """Create sample away team ratings."""
    return TeamRatings(
        team_name="Away Team",
        attack_rating=1.0,
        defense_rating=1.1,
        is_home=False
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


def test_calculate_expected_goals(calculator, home_ratings, away_ratings, league_averages):
    """Test expected goals calculation with valid inputs."""
    home_xg, away_xg = calculator.calculate_expected_goals(
        home_ratings, away_ratings, league_averages
    )
    
    assert home_xg is not None
    assert away_xg is not None
    assert isinstance(home_xg, float)
    assert isinstance(away_xg, float)
    assert 0.4 <= home_xg <= 2.8  # Reasonable range
    assert 0.3 <= away_xg <= 2.3


def test_home_advantage_factor_applied(calculator, home_ratings, away_ratings, league_averages):
    """Test that home advantage factor is applied correctly."""
    home_xg, away_xg = calculator.calculate_expected_goals(
        home_ratings, away_ratings, league_averages
    )
    
    # Home goals should include 1.10 multiplier
    expected_home = 1.5 * 1.2 * 1.1 * 1.10
    assert abs(home_xg - round(expected_home, 2)) < 0.01
    
    # Away goals should NOT include home advantage
    expected_away = 1.2 * 1.0 * 0.9
    assert abs(away_xg - round(expected_away, 2)) < 0.01


def test_calculate_expected_goals_with_null_ratings(calculator, home_ratings, away_ratings, league_averages):
    """Test that null ratings return (None, None)."""
    home_ratings.attack_rating = None
    
    home_xg, away_xg = calculator.calculate_expected_goals(
        home_ratings, away_ratings, league_averages
    )
    
    assert home_xg is None
    assert away_xg is None


def test_calculate_expected_goals_with_null_league_avg(calculator, home_ratings, away_ratings, league_averages):
    """Test that null league averages return (None, None)."""
    league_averages.league_avg_home_goals = None
    
    home_xg, away_xg = calculator.calculate_expected_goals(
        home_ratings, away_ratings, league_averages
    )
    
    assert home_xg is None
    assert away_xg is None


def test_results_rounded_to_2_decimals(calculator, home_ratings, away_ratings, league_averages):
    """Test that results are rounded to 2 decimal places."""
    home_xg, away_xg = calculator.calculate_expected_goals(
        home_ratings, away_ratings, league_averages
    )
    
    # Check that values have at most 2 decimal places
    assert home_xg == round(home_xg, 2)
    assert away_xg == round(away_xg, 2)


def test_home_advantage_constant(calculator):
    """Test that HOME_ADVANTAGE_FACTOR is set correctly."""
    assert calculator.HOME_ADVANTAGE_FACTOR == 1.10


def test_expected_goals_formula(calculator):
    """Test the exact expected goals formula."""
    home_ratings = TeamRatings(
        team_name="Home",
        attack_rating=1.0,
        defense_rating=1.0,
        is_home=True
    )
    
    away_ratings = TeamRatings(
        team_name="Away",
        attack_rating=1.0,
        defense_rating=1.0,
        is_home=False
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
    
    home_xg, away_xg = calculator.calculate_expected_goals(
        home_ratings, away_ratings, league_averages
    )
    
    # With all ratings = 1.0:
    # home_xg = 1.5 * 1.0 * 1.0 * 1.10 = 1.65
    # away_xg = 1.2 * 1.0 * 1.0 = 1.2
    
    assert home_xg == 1.65
    assert away_xg == 1.20
