"""
Test Workflow with Manual Odds Input.

Tests the workflow pipeline with manually entered odds (bypassing scraping).
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.workflow.match_retriever import MatchRetriever
from src.workflow.margin_remover import MarginRemover
from src.workflow.prediction_engine import PredictionEngine
from src.workflow.value_detector import ValueDetector
from src.workflow.models import OddsData
from sqlalchemy import text


async def main():
    """Test workflow with manual odds."""
    
    print("\n" + "="*80)
    print("TEST WORKFLOW - MANUAL ODDS INPUT")
    print("="*80 + "\n")
    
    # Load configuration
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    # Load workflow configuration
    workflow_config_path = Path(__file__).parent.parent / 'config' / 'workflow_config.yaml'
    with open(workflow_config_path, 'r') as f:
        workflow_config = yaml.safe_load(f)
    
    # Initialize database
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Initialize components
        team_stats_service = TeamStatisticsService(db_manager)
        league_stats_service = LeagueStatisticsService(db_manager)
        lambda_calculator = LambdaCalculator(LambdaConfig())
        
        xg_engine = ExpectedGoalsEngine(
            team_stats_service=team_stats_service,
            league_stats_service=league_stats_service,
            lambda_calculator=lambda_calculator,
        )
        
        synced_competitions = workflow_config.get('synced_competitions', [])
        match_retriever = MatchRetriever(db_manager, synced_competitions)
        margin_remover = MarginRemover()
        prediction_engine = PredictionEngine(db_manager, xg_engine)
        value_detector = ValueDetector(db_manager, workflow_config.get('edge_threshold', 0.05))
        
        # Step 1: Get today's matches
        print("Step 1: Retrieving today's matches...")
        matches = await match_retriever.get_todays_matches()
        print(f"Found {len(matches)} matches for today\n")
        
        if not matches:
            print("No matches found for today. Try syncing more matches first.")
            return
        
        # Show matches
        print("Available matches:")
        for i, match in enumerate(matches, 1):
            print(f"{i}. {match.home_team} vs {match.away_team} ({match.competition})")
        
        # Select a match to test
        print("\nEnter match number to test (or 0 to test all): ", end='')
        try:
            choice = int(input())
            if choice == 0:
                selected_matches = matches
            elif 1 <= choice <= len(matches):
                selected_matches = [matches[choice - 1]]
            else:
                print("Invalid choice")
                return
        except ValueError:
            print("Invalid input")
            return
        
        # Process selected matches
        for match in selected_matches:
            print("\n" + "-"*80)
            print(f"Processing: {match.home_team} vs {match.away_team}")
            print("-"*80)
            
            # Manual odds input
            print("\nEnter odds for Over/Under 2.5:")
            print("Over 2.5 odds: ", end='')
            try:
                over_odds = float(input())
                print("Under 2.5 odds: ", end='')
                under_odds = float(input())
            except ValueError:
                print("Invalid odds, skipping match")
                continue
            
            # Create odds data
            odds_data = OddsData(
                match_id=str(match.match_id),
                goal_line=2.5,
                over_odds=over_odds,
                under_odds=under_odds,
                bookmaker='Manual',
                odds_type='opening',
                fetched_at=datetime.utcnow()
            )
            
            # Store odds in database
            async with db_manager._get_session() as session:
                query = text("""
                    INSERT INTO odds_data 
                    (match_id, goal_line, odds_type, over_odds, under_odds, bookmaker, fetched_at)
                    VALUES 
                    (:match_id, :goal_line, :odds_type, :over_odds, :under_odds, :bookmaker, :fetched_at)
                    ON CONFLICT (match_id, goal_line, odds_type) DO UPDATE SET
                        over_odds = EXCLUDED.over_odds,
                        under_odds = EXCLUDED.under_odds,
                        fetched_at = EXCLUDED.fetched_at
                """)
                await session.execute(query, {
                    'match_id': odds_data.match_id,
                    'goal_line': float(odds_data.goal_line),
                    'odds_type': odds_data.odds_type,
                    'over_odds': float(odds_data.over_odds),
                    'under_odds': float(odds_data.under_odds),
                    'bookmaker': odds_data.bookmaker,
                    'fetched_at': odds_data.fetched_at
                })
                await session.commit()
            
            print(f"✓ Odds stored: Over {over_odds} / Under {under_odds}")
            
            # Step 2: Remove margin
            fair_prob_over, fair_prob_under = margin_remover.remove_margin(over_odds, under_odds)
            margin = margin_remover.calculate_margin(over_odds, under_odds)
            print(f"✓ Margin removed: {margin:.2%}")
            print(f"  Fair probabilities: Over {fair_prob_over:.4f} / Under {fair_prob_under:.4f}")
            
            # Step 3: Generate prediction
            print("\n✓ Generating prediction...")
            prediction = await prediction_engine.generate_prediction(
                match.match_id,
                match.home_team,
                match.away_team,
                match.league_id,
                2.5
            )
            print(f"  Model probabilities: Over {prediction.model_prob_over:.4f} / Under {prediction.model_prob_under:.4f}")
            
            # Get expected goals
            async with db_manager._get_session() as session:
                query = text("""
                    SELECT expected_home_goals, expected_away_goals
                    FROM match_predictions
                    WHERE match_id = :match_id AND goal_line = 2.5
                    ORDER BY predicted_at DESC
                    LIMIT 1
                """)
                result = await session.execute(query, {'match_id': str(match.match_id)})
                row = result.fetchone()
                expected_home_goals, expected_away_goals = row if row else (0, 0)
            
            print(f"  Expected goals: {expected_home_goals:.2f} - {expected_away_goals:.2f}")
            
            # Step 4: Detect value
            print("\n✓ Detecting value...")
            value_bet = await value_detector.detect_value(
                match.match_id,
                match.home_team,
                match.away_team,
                match.kickoff_time,
                2.5,
                prediction.model_prob_over,
                prediction.model_prob_under,
                fair_prob_over,
                fair_prob_under,
                over_odds,
                under_odds,
                expected_home_goals,
                expected_away_goals
            )
            
            if value_bet:
                print(f"\n🎯 VALUE BET FOUND!")
                print(f"  Bet: {value_bet.bet_type.upper()} 2.5 @ {value_bet.market_odds:.2f}")
                print(f"  Edge: {value_bet.edge:.2%}")
                print(f"  Stake: {value_bet.stake} units")
                print(f"  Model prob: {value_bet.model_prob:.4f}")
                print(f"  Market prob: {value_bet.implied_prob:.4f}")
            else:
                print("\n❌ No value bet found")
                edge_over = prediction.model_prob_over - fair_prob_over
                edge_under = prediction.model_prob_under - fair_prob_under
                print(f"  Edge Over: {edge_over:.2%}")
                print(f"  Edge Under: {edge_under:.2%}")
        
        print("\n" + "="*80)
        print("TEST COMPLETED")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
