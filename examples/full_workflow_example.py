"""
Example: Complete workflow with real data.

This script demonstrates the full workflow from syncing data
to simulating matches with real data from API-Football.

Usage:
    python examples/full_workflow_example.py
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.api_client import APIClient
from src.data_mapper import DataMapper
from src.sync_orchestrator import SyncOrchestrator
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


async def main():
    """Execute complete workflow with real data."""
    
    print("\n" + "="*80)
    print("COMPLETE WORKFLOW EXAMPLE WITH REAL DATA")
    print("="*80 + "\n")
    
    # Load configuration
    config = ConfigurationManager.load()
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    # Initialize components
    print("Initializing components...")
    api_client = APIClient(config.api)
    data_mapper = DataMapper()
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    await db_manager.create_tables()
    
    sync_orchestrator = SyncOrchestrator(api_client, data_mapper, db_manager)
    
    # Prediction services
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    xg_engine = ExpectedGoalsEngine(
        team_stats_service,
        league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    # Simulation services
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_aggregator = MarketProbabilityAggregator()
    sim_engine = MatchSimulationEngine(
        goal_dist_service,
        score_matrix_builder,
        market_aggregator,
        db_manager
    )
    
    print("✓ Components initialized\n")
    
    # STEP 1: Sync leagues
    print("-" * 80)
    print("STEP 1: Syncing leagues from API")
    print("-" * 80)
    
    try:
        league_count = await sync_orchestrator.sync_leagues(country="Spain")
        print(f"✓ Synced {league_count} leagues from Spain\n")
    except Exception as e:
        print(f"✗ Error syncing leagues: {e}")
        print("Note: This might fail if you don't have a valid API key configured\n")
    
    # STEP 2: Get league ID
    print("-" * 80)
    print("STEP 2: Getting league information")
    print("-" * 80)
    
    # Query for La Liga
    league = await db_manager.get_league_by_external_id(140, 2024)
    
    if not league:
        print("✗ La Liga not found in database")
        print("Please run: python main.py sync-leagues --country Spain")
        await cleanup(api_client, db_manager)
        return
    
    print(f"✓ Found league: {league.name}")
    print(f"  ID: {league.id}")
    print(f"  External ID: {league.external_id}")
    print(f"  Season: {league.season}\n")
    
    # STEP 3: Sync matches
    print("-" * 80)
    print("STEP 3: Syncing matches from API")
    print("-" * 80)
    
    try:
        match_count = await sync_orchestrator.sync_matches(
            league_id=league.external_id,
            season=league.season
        )
        print(f"✓ Synced {match_count} matches\n")
    except Exception as e:
        print(f"✗ Error syncing matches: {e}")
        print("Note: This might fail if you don't have a valid API key configured\n")
    
    # STEP 4: Get matches with status NS
    print("-" * 80)
    print("STEP 4: Getting upcoming matches (status: NS)")
    print("-" * 80)
    
    matches = await db_manager.get_matches_by_status("NS")
    league_matches = [m for m in matches if m.league_id == league.id][:5]  # Limit to 5
    
    if not league_matches:
        print("✗ No upcoming matches found")
        print("Note: All matches might be finished or not synced yet\n")
        await cleanup(api_client, db_manager)
        return
    
    print(f"✓ Found {len(league_matches)} upcoming matches:")
    for match in league_matches:
        round_str = f"R{match.round}" if match.round else "?"
        print(f"  [{round_str}] {match.home_team} vs {match.away_team} ({match.fecha.strftime('%Y-%m-%d')})")
    print()
    
    # STEP 5: Calculate expected goals
    print("-" * 80)
    print("STEP 5: Calculating expected goals")
    print("-" * 80)
    
    ref_date = datetime.now()
    xg_requests = [
        MatchPredictionRequest(
            match_id=m.id,
            home_team=m.home_team,
            away_team=m.away_team,
            league_id=m.league_id,
            reference_date=ref_date
        )
        for m in league_matches
    ]
    
    xg_results = await xg_engine.calculate_batch(xg_requests)
    
    success_count = sum(1 for r in xg_results if r.error_message is None and r.expected_home_goals is not None)
    print(f"✓ Calculated xG for {success_count}/{len(xg_results)} matches\n")
    
    for i, result in enumerate(xg_results):
        match = league_matches[i]
        round_str = f"R{match.round}" if match.round else "?"
        if result.error_message:
            print(f"  [{round_str}] {match.home_team} vs {match.away_team}: {result.error_message}")
        elif result.expected_home_goals is None:
            print(f"  [{round_str}] {match.home_team} vs {match.away_team}: Insufficient data")
        else:
            print(f"  [{round_str}] {match.home_team} vs {match.away_team}: xG {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
    print()
    
    # STEP 6: Simulate matches
    print("-" * 80)
    print("STEP 6: Simulating matches")
    print("-" * 80)
    
    sim_results = await sim_engine.simulate_batch(xg_results)
    
    success_count = sum(1 for r in sim_results if r.error_message is None)
    print(f"✓ Simulated {success_count}/{len(sim_results)} matches\n")
    
    for i, result in enumerate(sim_results):
        match = league_matches[i]
        round_str = f"R{match.round}" if match.round else "?"
        
        if result.error_message:
            print(f"✗ [{round_str}] {match.home_team} vs {match.away_team}")
            print(f"   Error: {result.error_message}\n")
        elif result.expected_home_goals == 0.0:
            print(f"- [{round_str}] {match.home_team} vs {match.away_team}")
            print(f"   Insufficient data\n")
        else:
            print(f"✓ [{round_str}] {match.home_team} vs {match.away_team}")
            print(f"   xG: {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
            print(f"   1X2: {result.prob_home_win*100:.1f}% / {result.prob_draw*100:.1f}% / {result.prob_away_win*100:.1f}%")
            print(f"   O/U 2.5: {result.prob_over_25*100:.1f}% / {result.prob_under_25*100:.1f}%")
            print(f"   BTTS: {result.prob_btts_yes*100:.1f}%")
            print(f"   Most likely: {result.top_10_scores[0][0]} ({result.top_10_scores[0][1]*100:.1f}%)\n")
    
    # STEP 7: Summary
    print("=" * 80)
    print("WORKFLOW COMPLETED SUCCESSFULLY")
    print("=" * 80)
    print(f"\nSummary:")
    print(f"  • Leagues synced: {league.name}")
    print(f"  • Matches processed: {len(league_matches)}")
    print(f"  • xG calculated: {sum(1 for r in xg_results if r.expected_home_goals is not None)}")
    print(f"  • Simulations completed: {sum(1 for r in sim_results if r.error_message is None)}")
    print(f"  • Results stored in database: match_simulations table")
    print()
    print("Next steps:")
    print("  1. Sync odds: python main.py sync-odds")
    print("  2. Compare probabilities with market odds (Step 4)")
    print("  3. Detect value bets")
    print()
    
    await cleanup(api_client, db_manager)


async def cleanup(api_client, db_manager):
    """Cleanup resources."""
    await api_client.close()
    await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nWorkflow interrupted by user")
    except Exception as e:
        print(f"\n\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
