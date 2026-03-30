"""
Simple validation script to check that all modules can be imported.
This verifies the implementation is syntactically correct.
"""

import sys

def validate_imports():
    """Validate that all prediction engine modules can be imported."""
    errors = []
    
    try:
        from src.prediction_models import (
            TeamSeasonStatistics,
            TeamRecentForm,
            LeagueAverages,
            TeamRatings,
            ExpectedGoalsResult,
            MatchPredictionRequest
        )
        print("✓ prediction_models imported successfully")
    except Exception as e:
        errors.append(f"✗ prediction_models: {e}")
    
    try:
        from src.team_statistics_service import TeamStatisticsService
        print("✓ team_statistics_service imported successfully")
    except Exception as e:
        errors.append(f"✗ team_statistics_service: {e}")
    
    try:
        from src.league_statistics_service import LeagueStatisticsService
        print("✓ league_statistics_service imported successfully")
    except Exception as e:
        errors.append(f"✗ league_statistics_service: {e}")
    
    try:
        from src.rating_calculator import RatingCalculator
        print("✓ rating_calculator imported successfully")
    except Exception as e:
        errors.append(f"✗ rating_calculator: {e}")
    
    try:
        from src.expected_goals_calculator import ExpectedGoalsCalculator
        print("✓ expected_goals_calculator imported successfully")
    except Exception as e:
        errors.append(f"✗ expected_goals_calculator: {e}")
    
    try:
        from src.expected_goals_engine import ExpectedGoalsEngine
        print("✓ expected_goals_engine imported successfully")
    except Exception as e:
        errors.append(f"✗ expected_goals_engine: {e}")
    
    if errors:
        print("\n" + "\n".join(errors))
        return False
    
    print("\n✓ All modules validated successfully!")
    return True


if __name__ == "__main__":
    success = validate_imports()
    sys.exit(0 if success else 1)
