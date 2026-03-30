"""
Structured logging system for automated daily workflow.

Provides workflow-specific logging with structured JSON format, severity levels,
and workflow summary report generation.

Requirements: 10.1, 10.2, 10.3, 10.4
"""

import logging
import json
from typing import Dict, Any, Optional, List
from datetime import datetime, date
from pathlib import Path
from enum import Enum

from src.database_manager import DatabaseManager
from sqlalchemy import text


class LogLevel(Enum):
    """Log severity levels."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class WorkflowLogger:
    """
    Structured logging system for workflow components.
    
    Provides:
    - Structured JSON logging format
    - Component-specific logging with match_id context
    - Workflow summary report generation
    - Database logging to workflow_logs table
    """
    
    def __init__(self, component: str, db_manager: Optional[DatabaseManager] = None,
                 log_file: Optional[str] = None):
        """
        Initialize workflow logger.
        
        Args:
            component: Component name (e.g., 'OddsFetcher', 'PredictionEngine')
            db_manager: Database manager for storing logs
            log_file: Optional file path for JSON logs
        """
        self.component = component
        self.db_manager = db_manager
        self.log_file = log_file
        
        # Set up standard logger
        self.logger = logging.getLogger(f"workflow.{component}")
        
        # Set up JSON file handler if specified
        if log_file:
            self._setup_json_file_handler(log_file)
    
    def _setup_json_file_handler(self, log_file: str):
        """Set up JSON file handler for structured logging."""
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        handler = logging.FileHandler(log_file, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(message)s'))
        self.logger.addHandler(handler)
    
    def _create_log_entry(self, level: LogLevel, message: str,
                         match_id: Optional[str] = None,
                         goal_line: Optional[float] = None,
                         error_details: Optional[Dict[str, Any]] = None,
                         **extra_context: Any) -> Dict[str, Any]:
        """
        Create structured log entry.
        
        Args:
            level: Log severity level
            message: Log message
            match_id: Optional match identifier
            goal_line: Optional goal line value
            error_details: Optional error details dict
            **extra_context: Additional context fields
        
        Returns:
            Structured log entry dict
        """
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": level.value,
            "component": self.component,
            "message": message
        }
        
        if match_id:
            log_entry["match_id"] = match_id
        
        if goal_line is not None:
            log_entry["goal_line"] = goal_line
        
        if error_details:
            log_entry["error"] = error_details
        
        # Add any extra context
        log_entry.update(extra_context)
        
        return log_entry
    
    def _log(self, level: LogLevel, message: str,
            match_id: Optional[str] = None,
            goal_line: Optional[float] = None,
            error_details: Optional[Dict[str, Any]] = None,
            **extra_context: Any):
        """
        Internal logging method.
        
        Args:
            level: Log severity level
            message: Log message
            match_id: Optional match identifier
            goal_line: Optional goal line value
            error_details: Optional error details dict
            **extra_context: Additional context fields
        """
        # Create structured log entry
        log_entry = self._create_log_entry(
            level, message, match_id, goal_line, error_details, **extra_context
        )
        
        # Log to standard logger
        log_method = getattr(self.logger, level.value.lower())
        log_method(message, extra=log_entry)
        
        # Write JSON to file if configured
        if self.log_file:
            try:
                with open(self.log_file, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(log_entry) + '\n')
            except Exception as e:
                self.logger.error(f"Failed to write JSON log: {e}")
    
    def debug(self, message: str, match_id: Optional[str] = None,
             goal_line: Optional[float] = None, **extra_context: Any):
        """Log DEBUG level message."""
        self._log(LogLevel.DEBUG, message, match_id, goal_line, **extra_context)
    
    def info(self, message: str, match_id: Optional[str] = None,
            goal_line: Optional[float] = None, **extra_context: Any):
        """Log INFO level message."""
        self._log(LogLevel.INFO, message, match_id, goal_line, **extra_context)
    
    def warning(self, message: str, match_id: Optional[str] = None,
               goal_line: Optional[float] = None, **extra_context: Any):
        """Log WARNING level message."""
        self._log(LogLevel.WARNING, message, match_id, goal_line, **extra_context)
    
    def error(self, message: str, match_id: Optional[str] = None,
             goal_line: Optional[float] = None,
             error: Optional[Exception] = None, **extra_context: Any):
        """
        Log ERROR level message.
        
        Args:
            message: Error message
            match_id: Optional match identifier
            goal_line: Optional goal line value
            error: Optional exception object
            **extra_context: Additional context fields
        """
        error_details = None
        if error:
            error_details = {
                "type": type(error).__name__,
                "message": str(error)
            }
        
        self._log(LogLevel.ERROR, message, match_id, goal_line, error_details, **extra_context)
    
    def critical(self, message: str, match_id: Optional[str] = None,
                goal_line: Optional[float] = None,
                error: Optional[Exception] = None, **extra_context: Any):
        """
        Log CRITICAL level message.
        
        Args:
            message: Critical error message
            match_id: Optional match identifier
            goal_line: Optional goal line value
            error: Optional exception object
            **extra_context: Additional context fields
        """
        error_details = None
        if error:
            error_details = {
                "type": type(error).__name__,
                "message": str(error)
            }
        
        self._log(LogLevel.CRITICAL, message, match_id, goal_line, error_details, **extra_context)
    
    async def store_workflow_log(self, workflow_date: date, stage: str,
                                 status: str, matches_processed: int = 0,
                                 bets_identified: int = 0, error_count: int = 0,
                                 message: str = ""):
        """
        Store workflow log entry in database.
        
        Args:
            workflow_date: Date of workflow execution
            stage: Workflow stage name
            status: 'success', 'failure', or 'partial'
            matches_processed: Number of matches processed
            bets_identified: Number of value bets identified
            error_count: Number of errors encountered
            message: Summary message
        
        Requirements: 10.4
        """
        if not self.db_manager:
            self.warning("Database manager not configured, skipping database log")
            return
        
        try:
            async with self.db_manager._get_session() as session:
                query = text("""
                    INSERT INTO workflow_logs
                    (workflow_date, stage, status, matches_processed, bets_identified,
                     error_count, message)
                    VALUES
                    (:workflow_date, :stage, :status, :matches_processed, :bets_identified,
                     :error_count, :message)
                """)
                
                await session.execute(query, {
                    'workflow_date': workflow_date,
                    'stage': stage,
                    'status': status,
                    'matches_processed': matches_processed,
                    'bets_identified': bets_identified,
                    'error_count': error_count,
                    'message': message[:500]  # Truncate if too long
                })
                
                await session.commit()
                
                self.info(f"Stored workflow log: {stage} - {status}")
                
        except Exception as e:
            self.error(f"Failed to store workflow log: {e}", error=e)


class WorkflowSummaryReporter:
    """
    Generates workflow summary reports.
    
    Requirements: 10.4
    """
    
    @staticmethod
    def generate_summary_report(workflow_date: date,
                               matches_retrieved: int,
                               matches_processed: int,
                               odds_fetched: int,
                               predictions_generated: int,
                               value_bets_identified: int,
                               errors: List[str],
                               warnings: List[str],
                               execution_time_seconds: float) -> str:
        """
        Generate formatted workflow summary report.
        
        Args:
            workflow_date: Date of workflow execution
            matches_retrieved: Number of matches retrieved
            matches_processed: Number of matches processed
            odds_fetched: Number of odds fetched
            predictions_generated: Number of predictions generated
            value_bets_identified: Number of value bets identified
            errors: List of error messages
            warnings: List of warning messages
            execution_time_seconds: Total execution time in seconds
        
        Returns:
            Formatted summary report string
        """
        # Determine status
        if errors:
            status = "Partial Success" if matches_processed > 0 else "Failed"
        else:
            status = "Success"
        
        # Format execution time
        minutes = int(execution_time_seconds // 60)
        seconds = int(execution_time_seconds % 60)
        time_str = f"{minutes}m {seconds}s"
        
        # Build report
        report_lines = [
            "",
            "=" * 80,
            f"Daily Workflow Summary - {workflow_date}",
            "=" * 80,
            f"Matches Retrieved: {matches_retrieved}",
            f"Matches Processed: {matches_processed}",
            f"Odds Fetched: {odds_fetched}",
            f"Predictions Generated: {predictions_generated}",
            f"Value Bets Identified: {value_bets_identified}",
            ""
        ]
        
        # Add errors section
        if errors:
            report_lines.append(f"Errors ({len(errors)}):")
            for i, error in enumerate(errors[:10], 1):  # Show first 10 errors
                report_lines.append(f"  {i}. {error}")
            if len(errors) > 10:
                report_lines.append(f"  ... and {len(errors) - 10} more errors")
            report_lines.append("")
        
        # Add warnings section
        if warnings:
            report_lines.append(f"Warnings ({len(warnings)}):")
            for i, warning in enumerate(warnings[:10], 1):  # Show first 10 warnings
                report_lines.append(f"  {i}. {warning}")
            if len(warnings) > 10:
                report_lines.append(f"  ... and {len(warnings) - 10} more warnings")
            report_lines.append("")
        
        # Add summary
        report_lines.extend([
            f"Execution Time: {time_str}",
            f"Status: {status}",
            "=" * 80,
            ""
        ])
        
        return "\n".join(report_lines)
    
    @staticmethod
    def generate_json_summary(workflow_date: date,
                             matches_retrieved: int,
                             matches_processed: int,
                             odds_fetched: int,
                             predictions_generated: int,
                             value_bets_identified: int,
                             errors: List[str],
                             warnings: List[str],
                             execution_time_seconds: float) -> Dict[str, Any]:
        """
        Generate JSON workflow summary.
        
        Args:
            workflow_date: Date of workflow execution
            matches_retrieved: Number of matches retrieved
            matches_processed: Number of matches processed
            odds_fetched: Number of odds fetched
            predictions_generated: Number of predictions generated
            value_bets_identified: Number of value bets identified
            errors: List of error messages
            warnings: List of warning messages
            execution_time_seconds: Total execution time in seconds
        
        Returns:
            JSON-serializable summary dict
        """
        status = "success"
        if errors:
            status = "partial" if matches_processed > 0 else "failure"
        
        return {
            "workflow_date": workflow_date.isoformat(),
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "status": status,
            "metrics": {
                "matches_retrieved": matches_retrieved,
                "matches_processed": matches_processed,
                "odds_fetched": odds_fetched,
                "predictions_generated": predictions_generated,
                "value_bets_identified": value_bets_identified
            },
            "errors": {
                "count": len(errors),
                "messages": errors
            },
            "warnings": {
                "count": len(warnings),
                "messages": warnings
            },
            "execution_time_seconds": execution_time_seconds
        }
