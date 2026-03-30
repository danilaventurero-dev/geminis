"""Script para debuggear el cálculo de xG."""
import asyncio
import sys
from pathlib import Path
from datetime import datetime
from uuid import UUID

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig, MatchPredictionRequest
from src.logging_config import setup_logging


async def main():
    config = ConfigurationManager.load()
    setup_logging(
        log_level="DEBUG",
        log_dir="logs",
        max_bytes=config._config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config._config.database)
    await db_manager.initialize()
    
    # Initialize services
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    engine = ExpectedGoalsEngine(
        team_stats_service,
        league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    # Test con un partido de la jornada 26
    league_id = UUID("a704f427-9cb6-4b2a-8581-8722aa927e4f")
    ref_date = datetime(2024, 12, 1)
    
    request = MatchPredictionRequest(
        home_team="FC Barcelona",
        away_team="Real Sociedad de Fútbol",
        league_id=league_id,
        reference_date=ref_date
    )
    
    print("\n=== DEBUG xG Calculation ===\n")
    print(f"Home: {request.home_team}")
    print(f"Away: {request.away_team}")
    print(f"League: {league_id}")
    print(f"Reference Date: {ref_date}\n")
    
    result = await engine.calculate_expected_goals(request)
    
    print(f"Result:")
    print(f"  expected_home_goals: {result.expected_home_goals}")
    print(f"  expected_away_goals: {result.expected_away_goals}")
    print(f"  error_message: {result.error_message}")
    print()
    
    await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
