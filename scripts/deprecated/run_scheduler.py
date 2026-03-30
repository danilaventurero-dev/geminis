#!/usr/bin/env python3
"""
Script to run the workflow scheduler.

This script initializes all required components and starts the scheduler loop.
The scheduler will:
- Run daily workflow at configured time (default: 9:00 AM)
- Collect closing odds 15 minutes before match kickoff
- Track results 3 hours after match completion

Usage:
    python scripts/run_scheduler.py
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml
from src.database_manager import DatabaseManager
from src.expected_goals_engine import ExpectedGoalsEngine
from src.football_data_client import FootballDataClient
from src.workflow.workflow_orchestrator import WorkflowOrchestrator
from src.workflow.scheduler import WorkflowScheduler


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/scheduler.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


async def main():
    """Main entry point for scheduler."""
    logger.info("=" * 80)
    logger.info("STARTING WORKFLOW SCHEDULER")
    logger.info("=" * 80)
    
    try:
        # Load configuration
        config_path = Path('config/workflow_config.yaml')
        if not config_path.exists():
            logger.error(f"Configuration file not found: {config_path}")
            sys.exit(1)
        
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        logger.info("Loaded configuration from config/workflow_config.yaml")
        
        # Initialize database manager
        logger.info("Initializing database manager...")
        db_manager = DatabaseManager()
        
        # Initialize xG engine
        logger.info("Initializing Expected Goals engine...")
        xg_engine = ExpectedGoalsEngine(db_manager)
        
        # Initialize Football-Data client
        logger.info("Initializing Football-Data client...")
        football_data_client = FootballDataClient()
        
        # Create workflow orchestrator
        logger.info("Creating workflow orchestrator...")
        orchestrator = WorkflowOrchestrator(
            db_manager=db_manager,
            xg_engine=xg_engine,
            football_data_client=football_data_client,
            config=config
        )
        
        # Create scheduler
        logger.info("Creating scheduler...")
        scheduler = WorkflowScheduler(
            orchestrator=orchestrator,
            db_manager=db_manager,
            config=config
        )
        
        # Display schedule configuration
        schedule_config = config.get('schedule', {})
        logger.info("")
        logger.info("Schedule Configuration:")
        logger.info(f"  Daily workflow time: {schedule_config.get('daily_workflow_time', '09:00')}")
        logger.info(f"  Closing odds collection: {schedule_config.get('closing_odds_minutes_before', 15)} minutes before kickoff")
        logger.info(f"  Result tracking: {schedule_config.get('result_check_hours_after', 3)} hours after kickoff")
        logger.info("")
        
        # Run scheduler loop
        logger.info("Starting scheduler loop...")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 80)
        
        await scheduler.run_scheduler_loop()
        
    except KeyboardInterrupt:
        logger.info("")
        logger.info("=" * 80)
        logger.info("Scheduler stopped by user")
        logger.info("=" * 80)
    except Exception as e:
        logger.error(f"Fatal error in scheduler: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())
