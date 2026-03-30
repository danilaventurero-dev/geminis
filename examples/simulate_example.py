"""
Example script demonstrating the Match Simulation Engine.

This script shows how to use the simulation engine to calculate
match probabilities from expected goals.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.goal_distribution_service import GoalDistributionService
from src.score_matrix_builder import ScoreMatrixBuilder
from src.market_probability_aggregator import MarketProbabilityAggregator
from src.match_simulation_engine import MatchSimulationEngine
from src.prediction_models import ExpectedGoalsResult
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.logging_config import setup_logging


async def simulate_example_matches():
    """Simulate several example matches with different expected goals."""
    
    # Load configuration
    config = ConfigurationManager.load()
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    # Initialize database
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    # Initialize simulation engine
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_aggregator = MarketProbabilityAggregator()
    
    engine = MatchSimulationEngine(
        goal_dist_service,
        score_matrix_builder,
        market_aggregator,
        db_manager
    )
    
    # Example matches with different scenarios
    examples = [
        {
            "name": "Balanced Match",
            "home_xg": 1.5,
            "away_xg": 1.5,
            "description": "Two evenly matched teams"
        },
        {
            "name": "Home Favorite",
            "home_xg": 2.3,
            "away_xg": 0.9,
            "description": "Strong home team vs weak away team"
        },
        {
            "name": "Away Favorite",
            "home_xg": 0.8,
            "away_xg": 2.1,
            "description": "Weak home team vs strong away team"
        },
        {
            "name": "High Scoring",
            "home_xg": 2.5,
            "away_xg": 2.2,
            "description": "Two attacking teams, expect many goals"
        },
        {
            "name": "Low Scoring",
            "home_xg": 0.6,
            "away_xg": 0.7,
            "description": "Two defensive teams, expect few goals"
        },
    ]
    
    print("\n" + "="*80)
    print("MATCH SIMULATION EXAMPLES")
    print("="*80 + "\n")
    
    for example in examples:
        print(f"\n{example['name']}")
        print(f"Description: {example['description']}")
        print(f"Expected Goals: Home {example['home_xg']:.2f} - Away {example['away_xg']:.2f}")
        print("-" * 80)
        
        # Create expected goals result
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=example['home_xg'],
            expected_away_goals=example['away_xg']
        )
        
        # Simulate match
        result = await engine.simulate_match(xg_result)
        
        if result.error_message:
            print(f"ERROR: {result.error_message}")
            continue
        
        # Display results
        print("\nMarket Probabilities:")
        print(f"  1X2 Market:")
        print(f"    Home Win:  {result.prob_home_win*100:5.2f}%")
        print(f"    Draw:      {result.prob_draw*100:5.2f}%")
        print(f"    Away Win:  {result.prob_away_win*100:5.2f}%")
        
        print(f"\n  Over/Under 2.5 Goals:")
        print(f"    Over 2.5:  {result.prob_over_25*100:5.2f}%")
        print(f"    Under 2.5: {result.prob_under_25*100:5.2f}%")
        
        print(f"\n  Both Teams To Score:")
        print(f"    Yes:       {result.prob_btts_yes*100:5.2f}%")
        print(f"    No:        {result.prob_btts_no*100:5.2f}%")
        
        print(f"\n  Most Likely Scores:")
        for i, (score, prob) in enumerate(result.top_10_scores[:5], 1):
            print(f"    {i}. {score:5s}  {prob*100:5.2f}%")
        
        # Verify consistency
        total_1x2 = result.prob_home_win + result.prob_draw + result.prob_away_win
        total_ou = result.prob_over_25 + result.prob_under_25
        total_btts = result.prob_btts_yes + result.prob_btts_no
        
        print(f"\n  Consistency Checks:")
        print(f"    1X2 sum:   {total_1x2:.6f} (should be ~1.0)")
        print(f"    O/U sum:   {total_ou:.6f} (should be ~1.0)")
        print(f"    BTTS sum:  {total_btts:.6f} (should be ~1.0)")
        
        print()
    
    print("="*80)
    print("SIMULATION COMPLETE")
    print("="*80 + "\n")
    
    await db_manager.close()


async def demonstrate_batch_simulation():
    """Demonstrate batch simulation of multiple matches."""
    
    # Load configuration
    config = ConfigurationManager.load()
    
    # Initialize database
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    # Initialize simulation engine
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_aggregator = MarketProbabilityAggregator()
    
    engine = MatchSimulationEngine(
        goal_dist_service,
        score_matrix_builder,
        market_aggregator,
        db_manager
    )
    
    # Create batch of matches
    xg_results = [
        ExpectedGoalsResult(None, 1.5, 1.2),
        ExpectedGoalsResult(None, 2.0, 1.0),
        ExpectedGoalsResult(None, 0.8, 1.8),
        ExpectedGoalsResult(None, 2.5, 2.2),
        ExpectedGoalsResult(None, 0.6, 0.7),
    ]
    
    print("\n" + "="*80)
    print("BATCH SIMULATION EXAMPLE")
    print("="*80 + "\n")
    print(f"Simulating {len(xg_results)} matches concurrently...\n")
    
    # Simulate all matches
    import time
    start_time = time.time()
    results = await engine.simulate_batch(xg_results)
    elapsed_time = time.time() - start_time
    
    print(f"Completed in {elapsed_time*1000:.2f}ms\n")
    print("-" * 80)
    
    # Display summary
    for i, result in enumerate(results, 1):
        print(f"\nMatch {i}: xG {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
        print(f"  1X2: {result.prob_home_win*100:.1f}% / {result.prob_draw*100:.1f}% / {result.prob_away_win*100:.1f}%")
        print(f"  O/U: {result.prob_over_25*100:.1f}% / {result.prob_under_25*100:.1f}%")
        print(f"  Most likely: {result.top_10_scores[0][0]} ({result.top_10_scores[0][1]*100:.1f}%)")
    
    print("\n" + "="*80)
    print(f"Average time per match: {elapsed_time*1000/len(results):.2f}ms")
    print("="*80 + "\n")
    
    await db_manager.close()


if __name__ == '__main__':
    print("\n=== Match Simulation Engine Examples ===\n")
    print("1. Individual match simulations")
    print("2. Batch simulation\n")
    
    choice = input("Select example (1 or 2): ").strip()
    
    if choice == '1':
        asyncio.run(simulate_example_matches())
    elif choice == '2':
        asyncio.run(demonstrate_batch_simulation())
    else:
        print("Invalid choice. Please select 1 or 2.")
