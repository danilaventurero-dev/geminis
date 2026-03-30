"""
Automated Daily Workflow System.

This package contains components for the automated daily workflow that:
- Fetches odds via web scraping
- Generates predictions using xG model
- Identifies value bets
- Tracks results
- Calculates performance metrics
"""

from src.workflow.workflow_logger import WorkflowLogger, WorkflowSummaryReporter, LogLevel
from src.workflow.database_retry import (
    execute_with_retry,
    with_retry,
    DatabaseRetryError,
    RetryConfig
)

# Lazy import for alerting to avoid aiohttp version conflicts
def _get_alerting():
    """Lazy import of alerting module."""
    from src.workflow.alerting import (
        AlertManager,
        AlertConfig,
        create_alert_manager_from_config
    )
    return AlertManager, AlertConfig, create_alert_manager_from_config

__version__ = "1.0.0"

__all__ = [
    'WorkflowLogger',
    'WorkflowSummaryReporter',
    'LogLevel',
    'execute_with_retry',
    'with_retry',
    'DatabaseRetryError',
    'RetryConfig',
]
