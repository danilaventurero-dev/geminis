"""
Logging configuration and utilities for the sports betting API integration system.

This module sets up structured logging with JSON output, log rotation, and helper
functions for logging API requests, database operations, and errors.
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Any, Dict, Optional
import structlog
from datetime import datetime


def setup_logging(log_level: str = "INFO", log_dir: str = "logs", max_bytes: int = 100 * 1024 * 1024) -> None:
    """
    Configure structured logging with JSON output and log rotation.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory to store log files
        max_bytes: Maximum size of log file before rotation (default: 100 MB)
    
    Requirements: 7.1, 7.2, 7.3, 7.4, 7.5
    """
    # Create logs directory if it doesn't exist
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, log_level.upper()),
        handlers=[
            # Console handler
            logging.StreamHandler(sys.stdout),
            # File handler with rotation (100 MB max)
            logging.handlers.RotatingFileHandler(
                log_path / "app.log",
                maxBytes=max_bytes,
                backupCount=5,
                encoding="utf-8"
            )
        ]
    )
    
    # Configure structlog
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer()
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, log_level.upper())),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.BoundLogger:
    """
    Get a structured logger instance.
    
    Args:
        name: Logger name (typically module name)
    
    Returns:
        Configured structlog logger
    """
    return structlog.get_logger(name)


def log_api_request(
    logger: structlog.BoundLogger,
    endpoint: str,
    method: str,
    status_code: Optional[int] = None,
    duration_ms: Optional[float] = None,
    error: Optional[str] = None,
    **extra_context: Any
) -> None:
    """
    Log an API request with standardized format.
    
    Args:
        logger: Structlog logger instance
        endpoint: API endpoint URL
        method: HTTP method (GET, POST, etc.)
        status_code: HTTP response status code
        duration_ms: Request duration in milliseconds
        error: Error message if request failed
        **extra_context: Additional context to include in log
    
    Requirements: 7.1, 7.4
    """
    log_data = {
        "event_type": "api_request",
        "endpoint": endpoint,
        "method": method,
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    if status_code is not None:
        log_data["status_code"] = status_code
    
    if duration_ms is not None:
        log_data["duration_ms"] = duration_ms
    
    if error:
        log_data["error"] = error
        logger.error("API request failed", **log_data, **extra_context)
    else:
        logger.info("API request completed", **log_data, **extra_context)


def log_database_operation(
    logger: structlog.BoundLogger,
    operation: str,
    table: str,
    records_affected: int,
    duration_ms: Optional[float] = None,
    error: Optional[str] = None,
    **extra_context: Any
) -> None:
    """
    Log a database operation with standardized format.
    
    Args:
        logger: Structlog logger instance
        operation: Database operation type (INSERT, UPDATE, DELETE, SELECT, UPSERT)
        table: Table name
        records_affected: Number of records affected by the operation
        duration_ms: Operation duration in milliseconds
        error: Error message if operation failed
        **extra_context: Additional context to include in log
    
    Requirements: 7.2, 7.4
    """
    log_data = {
        "event_type": "database_operation",
        "operation": operation,
        "table": table,
        "records_affected": records_affected,
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    if duration_ms is not None:
        log_data["duration_ms"] = duration_ms
    
    if error:
        log_data["error"] = error
        logger.error("Database operation failed", **log_data, **extra_context)
    else:
        logger.info("Database operation completed", **log_data, **extra_context)


def log_error_with_context(
    logger: structlog.BoundLogger,
    error: Exception,
    context: Dict[str, Any],
    operation: str
) -> None:
    """
    Log an error with full stack trace and context.
    
    Args:
        logger: Structlog logger instance
        error: Exception that occurred
        context: Context dictionary with relevant information
        operation: Description of the operation that failed
    
    Requirements: 6.4, 7.3
    """
    logger.error(
        f"Error during {operation}",
        event_type="error",
        error_type=type(error).__name__,
        error_message=str(error),
        operation=operation,
        timestamp=datetime.utcnow().isoformat(),
        exc_info=True,
        **context
    )


def add_correlation_id(correlation_id: str) -> None:
    """
    Add a correlation ID to the logging context for request tracing.
    
    Args:
        correlation_id: Unique identifier for tracing related operations
    
    Requirements: 7.4
    """
    structlog.contextvars.bind_contextvars(correlation_id=correlation_id)


def clear_correlation_id() -> None:
    """
    Clear the correlation ID from the logging context.
    
    Requirements: 7.4
    """
    structlog.contextvars.clear_contextvars()
