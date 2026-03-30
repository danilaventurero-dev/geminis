"""
Simulate previous round of La Liga with historical data.

This script simulates a completed round using data from before that round
to demonstrate backtesting capabilities.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.goal_distribution_service import GoalDistributionService
from src.score_matrix_builder import ScoreMatrixBuilder
from src.market_probability_aggregator import MarketProbabilityAggregator
from src.match_simulation_engine import MatchSimulationEngine
from src.prediction_models import MatchPredictionRequest
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select
from src.db_models import LeagueORM, MatchORM
from uuid import UUID


async def main():
    """Simulate previous round with historical data."""
    
    print("\n" + "="*80)
    print("SIMULATING PREVIOUS ROUND OF LA LIGA WITH HISTORICAL DATA")
    print("="*80 + "\n")
    
    # Load configuration
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    # Initialize database
    print("Initializing database connection...")
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    print("✓ Database connected\n")
    
    # Get La Liga
    print("-" * 80)
    print("STEP 1: Finding La Liga in database")
    print("-" * 80)
    
    async with db_manager._get_session() as session:
        stmt = select(LeagueORM).where(
            LeagueORM.country == "Spain",
            LeagueORM.name.ilike("%liga%")
        ).order_by(LeagueORM.season.desc())
        
        result = await session.execute(stmt)
        league = result.scalar_one_or_none()
    
    if not league:
        print("✗ La Liga not found in database")
        print("\nPlease run first:")
        print("  py main.py sync-leagues --country Spain")
        await db_manager.close()
        return
    
    print(f"✓ Found: {league.name}")
    print(f"  ID: {league.id}")
    print(f"  Season: {league.season}\n")
    
    # Get finished matches to find previous rounds
    print("-" * 80)
    print("STEP 2: Finding completed rounds")
    print("-" * 80)
    
    async with db_manager._get_session() as session:
        # Get all finished matches with rounds
        stmt = select(MatchORM).where(
            MatchORM.league_id == league.id,
            MatchORM.status == "FT",
            MatchORM.round.isnot(None)
        ).order_by(MatchORM.round.desc(), MatchORM.fecha.desc())
        
        result = await session.execute(stmt)
        finished_matches = result.scalars().all()
    
    if not finished_matches:
        print("✗ No finished matches found")
        print("\nPlease run first:")
        print(f"  py main.py sync-matches --league-id {league.external_id} --season {league.season}")
        await db_manager.close()
        return
    
    # Find the most recent completed round
    rounds_with_matches = {}
    for match in finished_matches:
        if match.round not in rounds_with_matches:
            rounds_with_matches[match.round] = []
        rounds_with_matches[match.round].append(match)
    
    # Get the most recent round with at least 5 matches
    previous_round = None
    previous_round_matches = []
    
    for round_num in sorted(rounds_with_matches.keys(), reverse=True):
        if len(rounds_with_matches[round_num]) >= 5:
            previous_round = round_num
            previous_round_matches = rounds_with_matches[round_num][:10]  # Limit to 10
            break
    
    if not previous_round:
        print("✗ No completed round with enough matches found")
        await db_manager.close()
        return
    
    print(f"✓ Found completed round: {previous_round}")
    print(f"  Matches in round: {len(rounds_with_matches[previous_round])}")
    print(f"  Will simulate: {len(previous_round_matches)} matches\n")
    
    # Show matches
    print("Matches to simulate:")
    for match in previous_round_matches:
        print(f"  • {match.home_team} {match.home_goals}-{match.away_goals} {match.away_team}")
        print(f"    Date: {match.fecha.strftime('%Y-%m-%d %H:%M')}")
    print()
    
    # Set reference date to 1 day before the first match of the round
    first_match_date = min(m.fecha for m in previous_round_matches)
    reference_date = first_match_date - timedelta(days=1)
    
    print(f"Reference date for calculations: {reference_date.strftime('%Y-%m-%d %H:%M')}")
    print(f"(Using data from BEFORE the round started)\n")
    
    # Initialize prediction services
    print("-" * 80)
    print("STEP 3: Calculating expected goals with historical data")
    print("-" * 80)
    
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    xg_engine = ExpectedGoalsEngine(
        team_stats_service,
        league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    # Calculate xG for all matches
    xg_requests = [
        MatchPredictionRequest(
            match_id=m.id,
            home_team=m.home_team,
            away_team=m.away_team,
            league_id=m.league_id,
            reference_date=reference_date
        )
        for m in previous_round_matches
    ]
    
    xg_results = await xg_engine.calculate_batch(xg_requests)
    
    success_count = sum(1 for r in xg_results if r.error_message is None and r.expected_home_goals is not None)
    print(f"✓ Calculated xG for {success_count}/{len(xg_results)} matches\n")
    
    # Initialize simulation services
    print("-" * 80)
    print("STEP 4: Simulating matches")
    print("-" * 80)
    
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_aggregator = MarketProbabilityAggregator()
    
    sim_engine = MatchSimulationEngine(
        goal_dist_service,
        score_matrix_builder,
        market_aggregator,
        db_manager
    )
    
    sim_results = await sim_engine.simulate_batch(xg_results)
    
    success_count = sum(1 for r in sim_results if r.error_message is None)
    print(f"✓ Simulated {success_count}/{len(sim_results)} matches\n")
    
    # Display results with comparison to actual results
    print("=" * 80)
    print("RESULTS: PREDICTIONS vs ACTUAL")
    print("=" * 80 + "\n")
    
    correct_predictions = 0
    total_predictions = 0
    
    for i, result in enumerate(sim_results):
        match = previous_round_matches[i]
        
        if result.error_message or result.expected_home_goals == 0.0:
            print(f"✗ {match.home_team} vs {match.away_team}")
            print(f"   Could not calculate (insufficient data)\n")
            continue
        
        # Determine actual result
        if match.home_goals > match.away_goals:
            actual_result = "HOME"
        elif match.home_goals < match.away_goals:
            actual_result = "AWAY"
        else:
            actual_result = "DRAW"
        
        # Determine predicted result
        if result.prob_home_win > result.prob_draw and result.prob_home_win > result.prob_away_win:
            predicted_result = "HOME"
        elif result.prob_away_win > result.prob_draw and result.prob_away_win > result.prob_home_win:
            predicted_result = "AWAY"
        else:
            predicted_result = "DRAW"
        
        is_correct = predicted_result == actual_result
        if is_correct:
            correct_predictions += 1
        total_predictions += 1
        
        status_icon = "✓" if is_correct else "✗"
        
        print(f"{status_icon} {match.home_team} {match.home_goals}-{match.away_goals} {match.away_team}")
        print(f"   Predicted xG: {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
        if match.home_xg and match.away_xg:
            print(f"   Actual xG:    {float(match.home_xg):.2f} - {float(match.away_xg):.2f}")
        print(f"   Predicted 1X2: Home {result.prob_home_win*100:.1f}% | Draw {result.prob_draw*100:.1f}% | Away {result.prob_away_win*100:.1f}%")
        print(f"   Actual result: {actual_result} | Predicted: {predicted_result}")
        
        # Check over/under
        total_goals = match.home_goals + match.away_goals
        actual_ou = "OVER" if total_goals > 2 else "UNDER"
        predicted_ou = "OVER" if result.prob_over_25 > 0.5 else "UNDER"
        ou_correct = "✓" if actual_ou == predicted_ou else "✗"
        
        print(f"   {ou_correct} O/U 2.5: Predicted {result.prob_over_25*100:.1f}% over | Actual: {total_goals} goals ({actual_ou})")
        
        # Check BTTS
        actual_btts = "YES" if match.home_goals > 0 and match.away_goals > 0 else "NO"
        predicted_btts = "YES" if result.prob_btts_yes > 0.5 else "NO"
        btts_correct = "✓" if actual_btts == predicted_btts else "✗"
        
        print(f"   {btts_correct} BTTS: Predicted {result.prob_btts_yes*100:.1f}% yes | Actual: {actual_btts}")
        print()
    
    # Summary
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"\nRound: {previous_round}")
    print(f"Matches analyzed: {total_predictions}")
    print(f"Correct 1X2 predictions: {correct_predictions}/{total_predictions} ({correct_predictions/total_predictions*100:.1f}%)")
    print(f"\nNote: This is a backtest using data from BEFORE the round started")
    print(f"Reference date: {reference_date.strftime('%Y-%m-%d')}")
    print()
    
    await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nSimulation interrupted by user")
    except Exception as e:
        print(f"\n\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
