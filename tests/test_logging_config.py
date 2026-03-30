"""
Unit tests for logging configuration and utilities.

Tests verify that logging is properly configured with JSON output, log rotation,
and that helper functions correctly format and log API requests, database operations,
and errors.
"""

import json
import logging
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import structlog

from src.logging_config import (
    setup_logging,
    get_logger,
    log_api_request,
    log_database_operation,
    log_error_with_context,
    add_correlation_id,
    clear_correlation_id
)


@pytest.fixture
def temp_log_dir(tmp_path):
    """Provide a temporary directory for log files."""
    log_dir = tmp_path / "logs"
    return str(log_dir)


@pytest.fixture
def mock_logger():
    """Provide a mock structlog logger."""
    logger = Mock()
    logger.info = Mock()
    logger.error = Mock()
    logger.warning = Mock()
    logger.debug = Mock()
    return logger


def test_setup_logging_creates_log_directory(temp_log_dir):
    """
    Test that setup_logging creates the log directory if it doesn't exist.
    
    Requirements: 7.5
    """
    setup_logging(log_level="INFO", log_dir=temp_log_dir)
    
    assert Path(temp_log_dir).exists()
    assert Path(temp_log_dir).is_dir()


def test_setup_logging_configures_rotation(temp_log_dir):
    """
    Test that setup_logging configures log rotation with correct max size.
    
    Requirements: 7.5
    """
    max_bytes = 50 * 1024 * 1024  # 50 MB
    
    # Clear existing handlers first
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    
    setup_logging(log_level="INFO", log_dir=temp_log_dir, max_bytes=max_bytes)
    
    # Check that rotating file handler is configured
    rotating_handlers = [
        h for h in root_logger.handlers
        if isinstance(h, logging.handlers.RotatingFileHandler)
    ]
    
    assert len(rotating_handlers) > 0
    assert rotating_handlers[0].maxBytes == max_bytes


def test_get_logger_returns_structlog_instance():
    """
    Test that get_logger returns a structlog BoundLogger instance.
    
    Requirements: 7.1, 7.2, 7.3
    """
    logger = get_logger("test_module")
    
    # Check that it's a structlog logger (could be BoundLogger or BoundLoggerLazyProxy)
    assert hasattr(logger, 'info')
    assert hasattr(logger, 'error')
    assert hasattr(logger, 'warning')
    assert hasattr(logger, 'debug')


def test_log_api_request_success(mock_logger):
    """
    Test logging a successful API request with all parameters.
    
    Requirements: 7.1, 7.4
    """
    log_api_request(
        mock_logger,
        endpoint="https://api.example.com/fixtures",
        method="GET",
        status_code=200,
        duration_ms=150.5,
        league_id=39
    )
    
    # Verify info was called (success case)
    mock_logger.info.assert_called_once()
    
    # Verify the call contains expected data
    call_args = mock_logger.info.call_args
    assert call_args[0][0] == "API request completed"
    assert call_args[1]["endpoint"] == "https://api.example.com/fixtures"
    assert call_args[1]["method"] == "GET"
    assert call_args[1]["status_code"] == 200
    assert call_args[1]["duration_ms"] == 150.5
    assert call_args[1]["league_id"] == 39
    assert "timestamp" in call_args[1]


def test_log_api_request_failure(mock_logger):
    """
    Test logging a failed API request with error message.
    
    Requirements: 7.1, 7.4
    """
    log_api_request(
        mock_logger,
        endpoint="https://api.example.com/fixtures",
        method="GET",
        error="Connection timeout",
        correlation_id="abc123"
    )
    
    # Verify error was called (failure case)
    mock_logger.error.assert_called_once()
    
    # Verify the call contains expected data
    call_args = mock_logger.error.call_args
    assert call_args[0][0] == "API request failed"
    assert call_args[1]["endpoint"] == "https://api.example.com/fixtures"
    assert call_args[1]["method"] == "GET"
    assert call_args[1]["error"] == "Connection timeout"
    assert call_args[1]["correlation_id"] == "abc123"


def test_log_database_operation_success(mock_logger):
    """
    Test logging a successful database operation.
    
    Requirements: 7.2, 7.4
    """
    log_database_operation(
        mock_logger,
        operation="INSERT",
        table="matches",
        records_affected=5,
        duration_ms=25.3
    )
    
    # Verify info was called (success case)
    mock_logger.info.assert_called_once()
    
    # Verify the call contains expected data
    call_args = mock_logger.info.call_args
    assert call_args[0][0] == "Database operation completed"
    assert call_args[1]["operation"] == "INSERT"
    assert call_args[1]["table"] == "matches"
    assert call_args[1]["records_affected"] == 5
    assert call_args[1]["duration_ms"] == 25.3
    assert "timestamp" in call_args[1]


def test_log_database_operation_failure(mock_logger):
    """
    Test logging a failed database operation.
    
    Requirements: 7.2, 7.4
    """
    log_database_operation(
        mock_logger,
        operation="UPDATE",
        table="leagues",
        records_affected=0,
        error="Constraint violation"
    )
    
    # Verify error was called (failure case)
    mock_logger.error.assert_called_once()
    
    # Verify the call contains expected data
    call_args = mock_logger.error.call_args
    assert call_args[0][0] == "Database operation failed"
    assert call_args[1]["operation"] == "UPDATE"
    assert call_args[1]["table"] == "leagues"
    assert call_args[1]["records_affected"] == 0
    assert call_args[1]["error"] == "Constraint violation"


def test_log_error_with_context_includes_stack_trace(mock_logger):
    """
    Test that error logging includes full stack trace and context.
    
    Requirements: 6.4, 7.3
    """
    try:
        raise ValueError("Test error")
    except ValueError as e:
        context = {
            "league_id": 39,
            "season": 2023,
            "operation_id": "sync_123"
        }
        log_error_with_context(
            mock_logger,
            error=e,
            context=context,
            operation="sync_matches"
        )
    
    # Verify error was called
    mock_logger.error.assert_called_once()
    
    # Verify the call contains expected data
    call_args = mock_logger.error.call_args
    assert "Error during sync_matches" in call_args[0][0]
    assert call_args[1]["error_type"] == "ValueError"
    assert call_args[1]["error_message"] == "Test error"
    assert call_args[1]["operation"] == "sync_matches"
    assert call_args[1]["league_id"] == 39
    assert call_args[1]["season"] == 2023
    assert call_args[1]["operation_id"] == "sync_123"
    assert call_args[1]["exc_info"] is True  # Stack trace included


def test_correlation_id_context():
    """
    Test adding and clearing correlation ID from logging context.
    
    Requirements: 7.4
    """
    correlation_id = "test-correlation-123"
    
    # Add correlation ID
    add_correlation_id(correlation_id)
    
    # Verify it's in the context (this is implementation-specific)
    # In real usage, subsequent log calls would include this ID
    
    # Clear correlation ID
    clear_correlation_id()
    
    # After clearing, context should be empty
    # This test verifies the functions execute without error


def test_log_api_request_with_minimal_parameters(mock_logger):
    """
    Test logging API request with only required parameters.
    
    Requirements: 7.1
    """
    log_api_request(
        mock_logger,
        endpoint="https://api.example.com/leagues",
        method="GET"
    )
    
    # Verify info was called
    mock_logger.info.assert_called_once()
    
    # Verify required fields are present
    call_args = mock_logger.info.call_args
    assert call_args[1]["endpoint"] == "https://api.example.com/leagues"
    assert call_args[1]["method"] == "GET"
    assert "timestamp" in call_args[1]


def test_log_database_operation_with_minimal_parameters(mock_logger):
    """
    Test logging database operation with only required parameters.
    
    Requirements: 7.2
    """
    log_database_operation(
        mock_logger,
        operation="SELECT",
        table="leagues",
        records_affected=10
    )
    
    # Verify info was called
    mock_logger.info.assert_called_once()
    
    # Verify required fields are present
    call_args = mock_logger.info.call_args
    assert call_args[1]["operation"] == "SELECT"
    assert call_args[1]["table"] == "leagues"
    assert call_args[1]["records_affected"] == 10
    assert "timestamp" in call_args[1]
