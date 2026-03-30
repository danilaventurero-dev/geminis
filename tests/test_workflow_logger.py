"""
Unit tests for workflow logging system.

Tests structured logging, severity levels, and workflow summary generation.
"""

import pytest
import json
import tempfile
from pathlib import Path
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

from src.workflow.workflow_logger import (
    WorkflowLogger,
    WorkflowSummaryReporter,
    LogLevel
)


class TestWorkflowLogger:
    """Test WorkflowLogger class."""
    
    def test_create_log_entry_basic(self):
        """Test basic log entry creation."""
        logger = WorkflowLogger(component="TestComponent")
        
        entry = logger._create_log_entry(
            LogLevel.INFO,
            "Test message"
        )
        
        assert entry["level"] == "INFO"
        assert entry["component"] == "TestComponent"
        assert entry["message"] == "Test message"
        assert "timestamp" in entry
    
    def test_create_log_entry_with_match_context(self):
        """Test log entry with match_id and goal_line."""
        logger = WorkflowLogger(component="OddsFetcher")
        
        entry = logger._create_log_entry(
            LogLevel.WARNING,
            "Odds unavailable",
            match_id="match_123",
            goal_line=2.5
        )
        
        assert entry["match_id"] == "match_123"
        assert entry["goal_line"] == 2.5
        assert entry["level"] == "WARNING"
    
    def test_create_log_entry_with_error_details(self):
        """Test log entry with error details."""
        logger = WorkflowLogger(component="PredictionEngine")
        
        error_details = {
            "type": "ValueError",
            "message": "Invalid input"
        }
        
        entry = logger._create_log_entry(
            LogLevel.ERROR,
            "Prediction failed",
            error_details=error_details
        )
        
        assert entry["error"] == error_details
        assert entry["level"] == "ERROR"
    
    def test_create_log_entry_with_extra_context(self):
        """Test log entry with extra context fields."""
        logger = WorkflowLogger(component="ValueDetector")
        
        entry = logger._create_log_entry(
            LogLevel.INFO,
            "Value bet detected",
            edge=0.08,
            odds=2.5,
            stake=100
        )
        
        assert entry["edge"] == 0.08
        assert entry["odds"] == 2.5
        assert entry["stake"] == 100
    
    def test_log_levels(self):
        """Test all log level methods."""
        logger = WorkflowLogger(component="TestComponent")
        
        # Test each log level
        logger.debug("Debug message")
        logger.info("Info message")
        logger.warning("Warning message")
        logger.error("Error message")
        logger.critical("Critical message")
        
        # No assertions - just verify no exceptions
    
    def test_error_with_exception(self):
        """Test error logging with exception object."""
        logger = WorkflowLogger(component="TestComponent")
        
        try:
            raise ValueError("Test error")
        except ValueError as e:
            logger.error("Operation failed", error=e)
        
        # No assertions - just verify no exceptions
    
    def test_json_file_logging(self):
        """Test JSON file logging."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "test.json"
            
            logger = WorkflowLogger(
                component="TestComponent",
                log_file=str(log_file)
            )
            
            logger.info("Test message", match_id="match_123")
            
            # Read and verify JSON log
            assert log_file.exists()
            
            with open(log_file, 'r') as f:
                log_line = f.readline()
                log_entry = json.loads(log_line)
            
            assert log_entry["component"] == "TestComponent"
            assert log_entry["message"] == "Test message"
            assert log_entry["match_id"] == "match_123"
    
    @pytest.mark.asyncio
    async def test_store_workflow_log(self):
        """Test storing workflow log to database."""
        db_manager = MagicMock()
        session_mock = AsyncMock()
        db_manager._get_session.return_value.__aenter__.return_value = session_mock
        
        logger = WorkflowLogger(
            component="WorkflowOrchestrator",
            db_manager=db_manager
        )
        
        await logger.store_workflow_log(
            workflow_date=date(2024, 1, 15),
            stage='daily_workflow',
            status='success',
            matches_processed=10,
            bets_identified=5,
            error_count=0,
            message="Test workflow"
        )
        
        # Verify database insert was called
        session_mock.execute.assert_called_once()
        session_mock.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_store_workflow_log_without_db(self):
        """Test storing workflow log without database manager."""
        logger = WorkflowLogger(component="TestComponent")
        
        # Should not raise exception
        await logger.store_workflow_log(
            workflow_date=date(2024, 1, 15),
            stage='test',
            status='success'
        )


class TestWorkflowSummaryReporter:
    """Test WorkflowSummaryReporter class."""
    
    def test_generate_summary_report_success(self):
        """Test summary report generation for successful workflow."""
        report = WorkflowSummaryReporter.generate_summary_report(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=10,
            matches_processed=10,
            odds_fetched=20,
            predictions_generated=20,
            value_bets_identified=5,
            errors=[],
            warnings=[],
            execution_time_seconds=125.5
        )
        
        assert "2024-01-15" in report
        assert "Matches Retrieved: 10" in report
        assert "Matches Processed: 10" in report
        assert "Value Bets Identified: 5" in report
        assert "Status: Success" in report
        assert "2m 5s" in report
    
    def test_generate_summary_report_with_errors(self):
        """Test summary report with errors."""
        errors = [
            "Match 1: Connection timeout",
            "Match 2: Invalid data"
        ]
        
        report = WorkflowSummaryReporter.generate_summary_report(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=10,
            matches_processed=8,
            odds_fetched=16,
            predictions_generated=16,
            value_bets_identified=3,
            errors=errors,
            warnings=[],
            execution_time_seconds=180.0
        )
        
        assert "Errors (2):" in report
        assert "Match 1: Connection timeout" in report
        assert "Match 2: Invalid data" in report
        assert "Status: Partial Success" in report
    
    def test_generate_summary_report_with_warnings(self):
        """Test summary report with warnings."""
        warnings = [
            "Match 1: No Over/Under 3.5 odds available",
            "Match 2: Rate limit hit"
        ]
        
        report = WorkflowSummaryReporter.generate_summary_report(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=10,
            matches_processed=10,
            odds_fetched=18,
            predictions_generated=18,
            value_bets_identified=4,
            errors=[],
            warnings=warnings,
            execution_time_seconds=90.0
        )
        
        assert "Warnings (2):" in report
        assert "Match 1: No Over/Under 3.5 odds available" in report
        assert "Match 2: Rate limit hit" in report
    
    def test_generate_summary_report_truncates_long_lists(self):
        """Test that long error/warning lists are truncated."""
        errors = [f"Error {i}" for i in range(15)]
        
        report = WorkflowSummaryReporter.generate_summary_report(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=20,
            matches_processed=5,
            odds_fetched=10,
            predictions_generated=10,
            value_bets_identified=2,
            errors=errors,
            warnings=[],
            execution_time_seconds=60.0
        )
        
        assert "Errors (15):" in report
        assert "... and 5 more errors" in report
    
    def test_generate_json_summary_success(self):
        """Test JSON summary generation for successful workflow."""
        summary = WorkflowSummaryReporter.generate_json_summary(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=10,
            matches_processed=10,
            odds_fetched=20,
            predictions_generated=20,
            value_bets_identified=5,
            errors=[],
            warnings=[],
            execution_time_seconds=125.5
        )
        
        assert summary["workflow_date"] == "2024-01-15"
        assert summary["status"] == "success"
        assert summary["metrics"]["matches_retrieved"] == 10
        assert summary["metrics"]["value_bets_identified"] == 5
        assert summary["errors"]["count"] == 0
        assert summary["warnings"]["count"] == 0
        assert summary["execution_time_seconds"] == 125.5
    
    def test_generate_json_summary_with_errors(self):
        """Test JSON summary with errors."""
        errors = ["Error 1", "Error 2"]
        
        summary = WorkflowSummaryReporter.generate_json_summary(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=10,
            matches_processed=8,
            odds_fetched=16,
            predictions_generated=16,
            value_bets_identified=3,
            errors=errors,
            warnings=[],
            execution_time_seconds=180.0
        )
        
        assert summary["status"] == "partial"
        assert summary["errors"]["count"] == 2
        assert summary["errors"]["messages"] == errors
    
    def test_generate_json_summary_failure(self):
        """Test JSON summary for failed workflow."""
        errors = ["Critical error"]
        
        summary = WorkflowSummaryReporter.generate_json_summary(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=10,
            matches_processed=0,
            odds_fetched=0,
            predictions_generated=0,
            value_bets_identified=0,
            errors=errors,
            warnings=[],
            execution_time_seconds=5.0
        )
        
        assert summary["status"] == "failure"
        assert summary["metrics"]["matches_processed"] == 0
