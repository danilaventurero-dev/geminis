"""
Workflow Orchestrator for automated daily workflow.

Coordinates all pipeline components to execute the complete workflow.
"""

import logging
import time
from typing import List
from datetime import date, datetime
from uuid import UUID

from src.workflow.models import WorkflowSummary, OddsData
from src.workflow.match_retriever import MatchRetriever, MatchInfo
from src.workflow.odds_fetcher import OddsFetcher
from src.workflow.margin_remover import MarginRemover
from src.workflow.prediction_engine import PredictionEngine
from src.workflow.value_detector import ValueDetector
from src.workflow.result_tracker import ResultTracker
from src.workflow.metrics_calculator import MetricsCalculator
from src.workflow.workflow_logger import WorkflowLogger, WorkflowSummaryReporter
from src.workflow.database_retry import execute_with_retry
from src.workflow.alerting import create_alert_manager_from_config, AlertManager
from src.database_manager import DatabaseManager
from src.expected_goals_engine import ExpectedGoalsEngine
from src.football_data_client import FootballDataClient
from sqlalchemy import text


logger = logging.getLogger(__name__)


class WorkflowOrchestrator:
    """
    Workflow orchestrator coordinating all pipeline components.
    
    Executes the complete daily workflow:
    1. Retrieve today's matches
    2. Fetch odds for each match
    3. Generate predictions
    4. Detect value bets
    5. Log results
    """
    
    def __init__(self, db_manager: DatabaseManager, xg_engine: ExpectedGoalsEngine,
                 football_data_client: FootballDataClient, config: dict):
        """
        Initialize workflow orchestrator.
        
        Args:
            db_manager: Database manager instance
            xg_engine: Expected goals engine instance
            football_data_client: Football-Data API client
            config: Configuration dict
        """
        self.db = db_manager
        self.config = config
        self.logger = logger
        
        # Initialize structured workflow logger
        self.workflow_logger = WorkflowLogger(
            component="WorkflowOrchestrator",
            db_manager=db_manager,
            log_file=config.get('workflow_log_file', 'logs/workflow.json')
        )
        
        # Initialize all components
        synced_competitions = config.get('synced_competitions', [])
        self.match_retriever = MatchRetriever(db_manager, synced_competitions)
        self.odds_fetcher = OddsFetcher(db_manager, logger, config)
        self.margin_remover = MarginRemover()
        self.prediction_engine = PredictionEngine(db_manager, xg_engine)
        self.value_detector = ValueDetector(db_manager, config.get('edge_threshold', 0.05))
        self.result_tracker = ResultTracker(db_manager, football_data_client, logger)
        self.metrics_calculator = MetricsCalculator(db_manager)
        
        # Initialize alert manager
        self.alert_manager = create_alert_manager_from_config(config)
    
    async def run_daily_workflow(self) -> WorkflowSummary:
        """
        Execute the complete daily workflow pipeline.
        
        Returns:
            WorkflowSummary with execution results
        """
        summary = WorkflowSummary(workflow_date=date.today())
        start_time = time.time()
        
        self.logger.info("="*80)
        self.logger.info("STARTING DAILY WORKFLOW")
        self.logger.info("="*80)
        self.workflow_logger.info("Starting daily workflow", workflow_date=str(summary.workflow_date))
        
        try:
            # Step 1: Retrieve today's matches
            self.logger.info("Step 1: Retrieving today's matches...")
            self.workflow_logger.info("Retrieving today's matches")
            
            try:
                matches = await execute_with_retry(
                    self.match_retriever.get_todays_matches,
                    operation_name="retrieve today's matches"
                )
            except Exception as e:
                # Send database connection failure alert
                await self.alert_manager.send_database_connection_failure_alert(
                    retry_count=3,
                    error_message=str(e)
                )
                raise
            
            summary.matches_retrieved = len(matches)
            self.logger.info(f"Retrieved {len(matches)} matches")
            self.workflow_logger.info(
                f"Retrieved {len(matches)} matches",
                matches_count=len(matches)
            )
            
            if not matches:
                self.logger.warning("No matches found for today")
                self.workflow_logger.warning("No matches found for today")
                
                # Calculate execution time
                execution_time = time.time() - start_time
                
                # Store workflow log
                await self.workflow_logger.store_workflow_log(
                    workflow_date=summary.workflow_date,
                    stage='daily_workflow',
                    status='success',
                    matches_processed=0,
                    bets_identified=0,
                    error_count=0,
                    message="No matches found for today"
                )
                
                # Generate summary report
                report = WorkflowSummaryReporter.generate_summary_report(
                    workflow_date=summary.workflow_date,
                    matches_retrieved=0,
                    matches_processed=0,
                    odds_fetched=0,
                    predictions_generated=0,
                    value_bets_identified=0,
                    errors=[],
                    warnings=["No matches found for today"],
                    execution_time_seconds=execution_time
                )
                self.logger.info(report)
                
                return summary
            
            # Step 2-5: Process each match
            for match in matches:
                try:
                    await self._process_match(match, summary)
                    summary.matches_processed += 1
                except Exception as e:
                    error_msg = f"Match {match.match_id} ({match.home_team} vs {match.away_team}): {str(e)}"
                    summary.errors.append(error_msg)
                    self.logger.error(f"Failed to process match: {error_msg}", exc_info=True)
                    self.workflow_logger.error(
                        f"Failed to process match: {match.home_team} vs {match.away_team}",
                        match_id=str(match.match_id),
                        error=e,
                        home_team=match.home_team,
                        away_team=match.away_team
                    )
                    continue  # Continue with next match (fail-safe)
            
            # Calculate execution time
            execution_time = time.time() - start_time
            
            # Store workflow log
            status = 'success' if not summary.errors else 'partial'
            await self.workflow_logger.store_workflow_log(
                workflow_date=summary.workflow_date,
                stage='daily_workflow',
                status=status,
                matches_processed=summary.matches_processed,
                bets_identified=summary.value_bets_identified,
                error_count=len(summary.errors),
                message=f"Processed {summary.matches_processed}/{summary.matches_retrieved} matches"
            )
            
            # Generate summary report
            report = WorkflowSummaryReporter.generate_summary_report(
                workflow_date=summary.workflow_date,
                matches_retrieved=summary.matches_retrieved,
                matches_processed=summary.matches_processed,
                odds_fetched=summary.odds_fetched,
                predictions_generated=summary.predictions_generated,
                value_bets_identified=summary.value_bets_identified,
                errors=summary.errors,
                warnings=summary.warnings,
                execution_time_seconds=execution_time
            )
            
            self.logger.info(report)
            self.workflow_logger.info(
                "Daily workflow completed",
                matches_processed=summary.matches_processed,
                matches_retrieved=summary.matches_retrieved,
                value_bets_identified=summary.value_bets_identified,
                error_count=len(summary.errors),
                execution_time_seconds=execution_time
            )
            
            # Send workflow summary alert
            await self.alert_manager.send_workflow_summary_alert(
                workflow_date=summary.workflow_date,
                matches_retrieved=summary.matches_retrieved,
                matches_processed=summary.matches_processed,
                value_bets_identified=summary.value_bets_identified,
                errors=summary.errors,
                warnings=summary.warnings,
                execution_time_seconds=execution_time
            )
            
            # Check for consecutive days with zero bets
            if summary.value_bets_identified == 0:
                consecutive_days = await self._check_consecutive_zero_bet_days()
                if consecutive_days > 0:
                    await self.alert_manager.send_zero_bets_consecutive_days_alert(
                        consecutive_days
                    )
            
            return summary
            
        except Exception as e:
            self.logger.critical(f"Critical error in workflow: {e}", exc_info=True)
            self.workflow_logger.critical(
                "Critical error in workflow",
                error=e
            )
            
            # Calculate execution time
            execution_time = time.time() - start_time
            
            # Store workflow log
            await self.workflow_logger.store_workflow_log(
                workflow_date=summary.workflow_date,
                stage='daily_workflow',
                status='failure',
                matches_processed=summary.matches_processed,
                bets_identified=summary.value_bets_identified,
                error_count=len(summary.errors) + 1,
                message=f"Critical error: {str(e)}"
            )
            
            # Send critical error alert
            import traceback
            error_details = traceback.format_exc()
            await self.alert_manager.send_critical_error_alert(
                error_message=str(e),
                error_details=error_details
            )
            
            raise  # Fail-fast for critical errors
    
    async def _process_match(self, match: MatchInfo, summary: WorkflowSummary):
        """
        Process a single match through the pipeline.
        
        Args:
            match: Match information
            summary: Workflow summary to update
        """
        self.logger.info(f"Processing: {match.home_team} vs {match.away_team} ({match.competition})")
        
        # Step 2: Fetch odds
        odds_data_list = await self.odds_fetcher.fetch_opening_odds(
            str(match.match_id),
            match.home_team,
            match.away_team,
            match.kickoff_time,
            match.competition
        )
        
        if not odds_data_list:
            warning_msg = f"No odds available for {match.home_team} vs {match.away_team}"
            summary.warnings.append(warning_msg)
            self.logger.warning(warning_msg)
            return
        
        summary.odds_fetched += len(odds_data_list)
        
        # Process each goal line
        for odds_data in odds_data_list:
            try:
                await self._process_goal_line(match, odds_data, summary)
            except Exception as e:
                error_msg = f"Goal line {odds_data.goal_line}: {str(e)}"
                summary.errors.append(error_msg)
                self.logger.error(f"Failed to process goal line: {error_msg}")
                continue
    
    async def _process_goal_line(self, match: MatchInfo, odds_data: OddsData,
                                 summary: WorkflowSummary):
        """
        Process a single goal line for a match.
        
        Args:
            match: Match information
            odds_data: Odds data for this goal line
            summary: Workflow summary to update
        """
        # Step 3: Remove margin
        fair_prob_over, fair_prob_under = self.margin_remover.remove_margin(
            odds_data.over_odds,
            odds_data.under_odds
        )
        
        # Step 4: Generate prediction
        prediction = await self.prediction_engine.generate_prediction(
            match.match_id,
            match.home_team,
            match.away_team,
            match.league_id,
            odds_data.goal_line
        )
        summary.predictions_generated += 1
        
        # Get expected goals for value detection
        async with self.db._get_session() as session:
            query = text("""
                SELECT expected_home_goals, expected_away_goals
                FROM match_predictions
                WHERE match_id = :match_id AND goal_line = :goal_line
                ORDER BY predicted_at DESC
                LIMIT 1
            """)
            result = await session.execute(query, {
                'match_id': str(match.match_id),
                'goal_line': float(odds_data.goal_line)
            })
            row = result.fetchone()
            expected_home_goals, expected_away_goals = row if row else (0, 0)
        
        # Step 5: Detect value
        value_bet = await self.value_detector.detect_value(
            match.match_id,
            match.home_team,
            match.away_team,
            match.kickoff_time,
            odds_data.goal_line,
            prediction.model_prob_over,
            prediction.model_prob_under,
            fair_prob_over,
            fair_prob_under,
            odds_data.over_odds,
            odds_data.under_odds,
            expected_home_goals,
            expected_away_goals
        )
        
        if value_bet:
            summary.value_bets_identified += 1
            self.logger.info(
                f"  ✓ Value bet: {value_bet.bet_type.upper()} {odds_data.goal_line} "
                f"@ {value_bet.market_odds:.2f} (edge: {value_bet.edge:.2%})"
            )
    
    async def run_closing_odds_collection(self, match_id: UUID) -> bool:
        """
        Collect closing odds for a specific match.
        
        Should be run 15 minutes before match kickoff.
        
        Args:
            match_id: Match UUID
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Get match info
            async with self.db._get_session() as session:
                query = text("""
                    SELECT m.home_team, m.away_team, m.fecha, l.name
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE m.id = :match_id
                """)
                result = await session.execute(query, {'match_id': str(match_id)})
                row = result.fetchone()
                
                if not row:
                    self.logger.error(f"Match {match_id} not found")
                    return False
                
                home_team, away_team, match_date, competition = row
            
            # Fetch closing odds
            closing_odds = await self.odds_fetcher.fetch_closing_odds(
                str(match_id),
                home_team,
                away_team,
                match_date,
                competition
            )
            
            if closing_odds:
                self.logger.info(f"Collected closing odds for match {match_id}")
                return True
            else:
                self.logger.warning(f"Failed to collect closing odds for match {match_id}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error collecting closing odds: {e}", exc_info=True)
            return False
    
    async def run_result_tracking(self, match_id: UUID) -> bool:
        """
        Track results and calculate metrics for a completed match.
        
        Args:
            match_id: Match UUID
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Update match result
            success = await self.result_tracker.update_match_result(match_id)
            
            if success:
                self.logger.info(f"Updated results for match {match_id}")
                
                # Generate metrics report
                await self.metrics_calculator.generate_metrics_report()
                
                return True
            else:
                self.logger.warning(f"Failed to update results for match {match_id}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error tracking results: {e}", exc_info=True)
            return False
    
    async def _log_workflow(self, stage: str, status: str, summary: WorkflowSummary):
        """
        Log workflow execution to database.
        
        Args:
            stage: Workflow stage name
            status: 'success', 'failure', or 'partial'
            summary: Workflow summary
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    INSERT INTO workflow_logs
                    (workflow_date, stage, status, matches_processed, bets_identified, 
                     error_count, message)
                    VALUES
                    (:workflow_date, :stage, :status, :matches_processed, :bets_identified,
                     :error_count, :message)
                """)
                
                message = f"Processed {summary.matches_processed}/{summary.matches_retrieved} matches"
                if summary.errors:
                    message += f". Errors: {'; '.join(summary.errors[:3])}"
                
                await session.execute(query, {
                    'workflow_date': summary.workflow_date,
                    'stage': stage,
                    'status': status,
                    'matches_processed': summary.matches_processed,
                    'bets_identified': summary.value_bets_identified,
                    'error_count': len(summary.errors),
                    'message': message[:500]  # Truncate if too long
                })
                
                await session.commit()
                
        except Exception as e:
            self.logger.error(f"Error logging workflow: {e}", exc_info=True)
    
    async def _check_consecutive_zero_bet_days(self) -> int:
        """
        Check how many consecutive days have had zero value bets.
        
        Returns:
            Number of consecutive days with zero bets (including today)
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    WITH daily_bets AS (
                        SELECT 
                            DATE(created_at) as bet_date,
                            COUNT(*) as bet_count
                        FROM value_bets
                        WHERE created_at >= CURRENT_DATE - INTERVAL '30 days'
                        GROUP BY DATE(created_at)
                        ORDER BY bet_date DESC
                    )
                    SELECT bet_date, bet_count
                    FROM daily_bets
                    ORDER BY bet_date DESC
                    LIMIT 10
                """)
                result = await session.execute(query)
                rows = result.fetchall()
                
                if not rows:
                    return 0
                
                # Count consecutive days with zero bets from today backwards
                consecutive_days = 0
                for bet_date, bet_count in rows:
                    if bet_count == 0:
                        consecutive_days += 1
                    else:
                        break
                
                return consecutive_days
                
        except Exception as e:
            self.logger.error(f"Error checking consecutive zero bet days: {e}")
            return 0
    
    async def _handle_database_error(self, error: Exception, retry_count: int):
        """
        Handle database errors and send alerts if needed.
        
        Args:
            error: Database error
            retry_count: Number of retries attempted
        """
        if retry_count >= 3:
            # Send alert after all retries exhausted
            await self.alert_manager.send_database_connection_failure_alert(
                retry_count=retry_count,
                error_message=str(error)
            )
