"""
Scheduler for automated daily workflow execution.

Handles:
- Daily workflow execution at configured time
- Closing odds collection (15 minutes before kickoff)
- Result tracking (after match completion)
- Locking mechanism to prevent concurrent executions
"""

import asyncio
import logging
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Optional
from uuid import UUID
import fcntl
import os

from src.workflow.workflow_orchestrator import WorkflowOrchestrator
from src.database_manager import DatabaseManager
from sqlalchemy import text


logger = logging.getLogger(__name__)


class WorkflowScheduler:
    """
    Scheduler for automated workflow execution.
    
    Ensures only one workflow instance runs at a time using file-based locking.
    Schedules daily workflow, closing odds collection, and result tracking.
    """
    
    def __init__(self, orchestrator: WorkflowOrchestrator, db_manager: DatabaseManager, config: dict):
        """
        Initialize workflow scheduler.
        
        Args:
            orchestrator: Workflow orchestrator instance
            db_manager: Database manager instance
            config: Configuration dict with schedule settings
        """
        self.orchestrator = orchestrator
        self.db = db_manager
        self.config = config
        
        # Parse schedule configuration
        schedule_config = config.get('schedule', {})
        self.daily_workflow_time = self._parse_time(
            schedule_config.get('daily_workflow_time', '09:00')
        )
        self.closing_odds_minutes_before = schedule_config.get('closing_odds_minutes_before', 15)
        self.result_check_hours_after = schedule_config.get('result_check_hours_after', 3)
        
        # Lock file path
        self.lock_file_path = Path('logs/workflow.lock')
        self.lock_file_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_file: Optional[int] = None
    
    def _parse_time(self, time_str: str) -> time:
        """
        Parse time string in HH:MM format.
        
        Args:
            time_str: Time string (e.g., "09:00")
        
        Returns:
            time object
        """
        hour, minute = map(int, time_str.split(':'))
        return time(hour=hour, minute=minute)
    
    def acquire_lock(self) -> bool:
        """
        Acquire exclusive lock to prevent concurrent workflow executions.
        
        Uses file-based locking (fcntl on Unix systems).
        
        Returns:
            True if lock acquired, False if another instance is running
        """
        try:
            # Open lock file
            self.lock_file = os.open(str(self.lock_file_path), os.O_CREAT | os.O_RDWR)
            
            # Try to acquire exclusive lock (non-blocking)
            fcntl.flock(self.lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            
            # Write PID to lock file
            os.write(self.lock_file, f"{os.getpid()}\n".encode())
            
            logger.info(f"Acquired workflow lock (PID: {os.getpid()})")
            return True
            
        except BlockingIOError:
            # Lock is held by another process
            logger.warning("Another workflow instance is already running")
            return False
        except Exception as e:
            logger.error(f"Error acquiring lock: {e}")
            return False
    
    def release_lock(self):
        """Release the workflow lock."""
        if self.lock_file is not None:
            try:
                fcntl.flock(self.lock_file, fcntl.LOCK_UN)
                os.close(self.lock_file)
                self.lock_file = None
                logger.info("Released workflow lock")
            except Exception as e:
                logger.error(f"Error releasing lock: {e}")
    
    async def run_daily_workflow_scheduled(self):
        """
        Run daily workflow at scheduled time with locking.
        
        Acquires lock before execution to ensure only one instance runs.
        """
        logger.info(f"Daily workflow scheduled for {self.daily_workflow_time}")
        
        # Acquire lock
        if not self.acquire_lock():
            logger.warning("Skipping workflow execution - another instance is running")
            return
        
        try:
            # Execute workflow
            logger.info("Starting scheduled daily workflow")
            summary = await self.orchestrator.run_daily_workflow()
            
            logger.info(
                f"Daily workflow completed: {summary.matches_processed} matches processed, "
                f"{summary.value_bets_identified} value bets identified"
            )
            
        except Exception as e:
            logger.error(f"Error in scheduled daily workflow: {e}", exc_info=True)
        finally:
            # Always release lock
            self.release_lock()
    
    async def run_closing_odds_collection_scheduled(self):
        """
        Run closing odds collection for matches starting soon.
        
        Collects closing odds for matches starting within the configured time window
        (default: 15 minutes before kickoff).
        """
        logger.info("Running scheduled closing odds collection")
        
        try:
            # Get matches starting soon
            matches = await self._get_matches_starting_soon()
            
            if not matches:
                logger.info("No matches starting soon")
                return
            
            logger.info(f"Collecting closing odds for {len(matches)} matches")
            
            # Collect closing odds for each match
            for match_id, home_team, away_team in matches:
                try:
                    success = await self.orchestrator.run_closing_odds_collection(match_id)
                    if success:
                        logger.info(f"Collected closing odds for {home_team} vs {away_team}")
                    else:
                        logger.warning(f"Failed to collect closing odds for {home_team} vs {away_team}")
                except Exception as e:
                    logger.error(
                        f"Error collecting closing odds for {home_team} vs {away_team}: {e}",
                        exc_info=True
                    )
            
        except Exception as e:
            logger.error(f"Error in scheduled closing odds collection: {e}", exc_info=True)
    
    async def run_result_tracking_scheduled(self):
        """
        Run result tracking for recently completed matches.
        
        Tracks results for matches that completed within the configured time window
        (default: 3 hours after kickoff).
        """
        logger.info("Running scheduled result tracking")
        
        try:
            # Get recently completed matches
            matches = await self._get_recently_completed_matches()
            
            if not matches:
                logger.info("No recently completed matches")
                return
            
            logger.info(f"Tracking results for {len(matches)} matches")
            
            # Track results for each match
            for match_id, home_team, away_team in matches:
                try:
                    success = await self.orchestrator.run_result_tracking(match_id)
                    if success:
                        logger.info(f"Tracked results for {home_team} vs {away_team}")
                    else:
                        logger.warning(f"Failed to track results for {home_team} vs {away_team}")
                except Exception as e:
                    logger.error(
                        f"Error tracking results for {home_team} vs {away_team}: {e}",
                        exc_info=True
                    )
            
        except Exception as e:
            logger.error(f"Error in scheduled result tracking: {e}", exc_info=True)
    
    async def _get_matches_starting_soon(self) -> list:
        """
        Get matches starting within the configured time window.
        
        Returns:
            List of (match_id, home_team, away_team) tuples
        """
        async with self.db._get_session() as session:
            # Calculate time window
            now = datetime.now()
            window_start = now
            window_end = now + timedelta(minutes=self.closing_odds_minutes_before + 5)
            
            query = text("""
                SELECT m.id, m.home_team, m.away_team
                FROM matches m
                WHERE m.fecha BETWEEN :window_start AND :window_end
                  AND m.home_score IS NULL
                  AND m.away_score IS NULL
                ORDER BY m.fecha
            """)
            
            result = await session.execute(query, {
                'window_start': window_start,
                'window_end': window_end
            })
            
            return result.fetchall()
    
    async def _get_recently_completed_matches(self) -> list:
        """
        Get matches that completed within the configured time window.
        
        Returns:
            List of (match_id, home_team, away_team) tuples
        """
        async with self.db._get_session() as session:
            # Calculate time window
            now = datetime.now()
            window_start = now - timedelta(hours=self.result_check_hours_after + 1)
            window_end = now - timedelta(hours=self.result_check_hours_after - 1)
            
            query = text("""
                SELECT m.id, m.home_team, m.away_team
                FROM matches m
                WHERE m.fecha BETWEEN :window_start AND :window_end
                  AND m.status = 'FINISHED'
                  AND NOT EXISTS (
                      SELECT 1 FROM value_bets vb
                      WHERE vb.match_id = m.id
                        AND vb.result IS NOT NULL
                  )
                ORDER BY m.fecha
            """)
            
            result = await session.execute(query, {
                'window_start': window_start,
                'window_end': window_end
            })
            
            return result.fetchall()
    
    async def run_scheduler_loop(self):
        """
        Run the scheduler loop continuously.
        
        Checks every minute for scheduled tasks:
        - Daily workflow at configured time
        - Closing odds collection for matches starting soon
        - Result tracking for recently completed matches
        """
        logger.info("Starting workflow scheduler loop")
        logger.info(f"Daily workflow scheduled for {self.daily_workflow_time}")
        logger.info(f"Closing odds collection: {self.closing_odds_minutes_before} minutes before kickoff")
        logger.info(f"Result tracking: {self.result_check_hours_after} hours after kickoff")
        
        last_daily_run_date = None
        
        while True:
            try:
                now = datetime.now()
                current_time = now.time()
                current_date = now.date()
                
                # Check if it's time for daily workflow
                if (current_time.hour == self.daily_workflow_time.hour and
                    current_time.minute == self.daily_workflow_time.minute and
                    current_date != last_daily_run_date):
                    
                    logger.info("Triggering daily workflow")
                    await self.run_daily_workflow_scheduled()
                    last_daily_run_date = current_date
                
                # Run closing odds collection every 5 minutes
                if current_time.minute % 5 == 0:
                    await self.run_closing_odds_collection_scheduled()
                
                # Run result tracking every 30 minutes
                if current_time.minute % 30 == 0:
                    await self.run_result_tracking_scheduled()
                
                # Sleep for 60 seconds before next check
                await asyncio.sleep(60)
                
            except Exception as e:
                logger.error(f"Error in scheduler loop: {e}", exc_info=True)
                # Sleep before retrying
                await asyncio.sleep(60)
    
    def __enter__(self):
        """Context manager entry - acquire lock."""
        self.acquire_lock()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - release lock."""
        self.release_lock()


async def main():
    """
    Main entry point for running the scheduler.
    
    Usage:
        python -m src.workflow.scheduler
    """
    import yaml
    from src.database_manager import DatabaseManager
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.football_data_client import FootballDataClient
    
    # Load configuration
    with open('config/workflow_config.yaml', 'r') as f:
        config = yaml.safe_load(f)
    
    # Initialize components
    db_manager = DatabaseManager()
    xg_engine = ExpectedGoalsEngine(db_manager)
    football_data_client = FootballDataClient()
    
    # Create orchestrator
    orchestrator = WorkflowOrchestrator(
        db_manager=db_manager,
        xg_engine=xg_engine,
        football_data_client=football_data_client,
        config=config
    )
    
    # Create scheduler
    scheduler = WorkflowScheduler(
        orchestrator=orchestrator,
        db_manager=db_manager,
        config=config
    )
    
    # Run scheduler loop
    try:
        await scheduler.run_scheduler_loop()
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user")
    finally:
        scheduler.release_lock()


if __name__ == '__main__':
    asyncio.run(main())
