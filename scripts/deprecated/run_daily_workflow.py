"""
Run Daily Workflow - Main execution script.

Executes the automated daily workflow for value bet detection.
"""

import asyncio
import sys
from pathlib import Path
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.football_data_client import FootballDataClient
from src.workflow.workflow_orchestrator import WorkflowOrchestrator


async def main():
    """Run daily workflow."""
    
    print("\n" + "="*80)
    print("AUTOMATED DAILY WORKFLOW")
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
        # Initialize xG engine
        team_stats_service = TeamStatisticsService(db_manager)
        league_stats_service = LeagueStatisticsService(db_manager)
        lambda_calculator = LambdaCalculator(LambdaConfig())
        
        xg_engine = ExpectedGoalsEngine(
            team_stats_service=team_stats_service,
            league_stats_service=league_stats_service,
            lambda_calculator=lambda_calculator,
        )
        
        # Initialize Football-Data client
        football_data_client = FootballDataClient(config.football_data.api_key)
        
        # Initialize workflow orchestrator
        orchestrator = WorkflowOrchestrator(
            db_manager=db_manager,
            xg_engine=xg_engine,
            football_data_client=football_data_client,
            config=workflow_config
        )
        
        # Run daily workflow
        summary = await orchestrator.run_daily_workflow()
        
        # Print summary
        print("\n" + "="*80)
        print("WORKFLOW SUMMARY")
        print("="*80)
        print(f"Date: {summary.workflow_date}")
        print(f"Matches retrieved: {summary.matches_retrieved}")
        print(f"Matches processed: {summary.matches_processed}")
        print(f"Odds fetched: {summary.odds_fetched}")
        print(f"Predictions generated: {summary.predictions_generated}")
        print(f"Value bets identified: {summary.value_bets_identified}")
        
        if summary.warnings:
            print(f"\nWarnings ({len(summary.warnings)}):")
            for warning in summary.warnings[:5]:  # Show first 5
                print(f"  - {warning}")
        
        if summary.errors:
            print(f"\nErrors ({len(summary.errors)}):")
            for error in summary.errors[:5]:  # Show first 5
                print(f"  - {error}")
        
        print("\n" + "="*80 + "\n")
        
        # Exit code based on results
        if summary.errors:
            sys.exit(1)  # Partial success
        else:
            sys.exit(0)  # Full success
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
