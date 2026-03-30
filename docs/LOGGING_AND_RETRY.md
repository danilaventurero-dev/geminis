# Logging and Error Handling Infrastructure

This document describes the logging and error handling infrastructure for the automated daily workflow system.

## Overview

The system provides:
- **Structured logging** with JSON format and severity levels
- **Database retry logic** with exponential backoff
- **Workflow summary reports** for monitoring and debugging
- **Component-specific logging** with match and goal line context

## Components

### 1. WorkflowLogger

Structured logging system for workflow components.

#### Features

- **Severity Levels**: DEBUG, INFO, WARNING, ERROR, CRITICAL
- **Structured Format**: JSON logging with component, match_id, goal_line, and error details
- **Database Integration**: Store workflow logs in `workflow_logs` table
- **File Logging**: Optional JSON file output for log aggregation

#### Usage

```python
from src.workflow.workflow_logger import WorkflowLogger

# Create logger for a component
logger = WorkflowLogger(
    component="OddsFetcher",
    db_manager=db_manager,  # Optional
    log_file="logs/workflow.json"  # Optional
)

# Log at different levels
logger.info("Fetching odds", match_id="match_123")
logger.warning("Rate limit approaching", match_id="match_123", requests_remaining=5)
logger.error("Failed to fetch odds", match_id="match_123", error=exception)

# Log with goal line context
logger.info("Odds fetched", match_id="match_123", goal_line=2.5, 
            over_odds=1.85, under_odds=2.10)

# Store workflow log in database
await logger.store_workflow_log(
    workflow_date=date.today(),
    stage='daily_workflow',
    status='success',
    matches_processed=10,
    bets_identified=5,
    error_count=0,
    message="Workflow completed successfully"
)
```

#### Log Entry Format

```json
{
  "timestamp": "2024-01-15T09:30:45Z",
  "level": "ERROR",
  "component": "OddsFetcher",
  "match_id": "match_12345",
  "goal_line": 2.5,
  "message": "Failed to fetch odds: Connection timeout",
  "error": {
    "type": "ConnectionError",
    "message": "Connection timeout after 30s"
  }
}
```

### 2. WorkflowSummaryReporter

Generates formatted workflow summary reports.

#### Usage

```python
from src.workflow.workflow_logger import WorkflowSummaryReporter

# Generate text report
report = WorkflowSummaryReporter.generate_summary_report(
    workflow_date=date(2024, 1, 15),
    matches_retrieved=47,
    matches_processed=45,
    odds_fetched=90,
    predictions_generated=90,
    value_bets_identified=12,
    errors=["Match 1: Connection timeout"],
    warnings=["Match 2: No Over/Under 3.5 odds"],
    execution_time_seconds=245.5
)
print(report)

# Generate JSON summary
json_summary = WorkflowSummaryReporter.generate_json_summary(
    workflow_date=date(2024, 1, 15),
    matches_retrieved=47,
    matches_processed=45,
    odds_fetched=90,
    predictions_generated=90,
    value_bets_identified=12,
    errors=[],
    warnings=[],
    execution_time_seconds=245.5
)
```

#### Report Format

```
================================================================================
Daily Workflow Summary - 2024-01-15
================================================================================
Matches Retrieved: 47
Matches Processed: 45
Odds Fetched: 90
Predictions Generated: 90
Value Bets Identified: 12

Errors (1):
  1. Match match_123: Connection timeout

Warnings (1):
  1. Match match_456: No Over/Under 3.5 odds available

Execution Time: 4m 5s
Status: Partial Success
================================================================================
```

### 3. Database Retry Logic

Automatic retry with exponential backoff for transient database errors.

#### Features

- **Exponential Backoff**: Delay = min(base_delay * 2^attempt, max_delay)
- **Transient Error Detection**: Automatically detects connection timeouts, deadlocks, etc.
- **Configurable**: Max retries, base delay, and max delay
- **Decorator Support**: `@with_retry` decorator for easy integration

#### Usage

**Function Wrapper:**

```python
from src.workflow.database_retry import execute_with_retry

async def fetch_matches():
    async with db.session() as session:
        return await session.execute(query)

# Execute with retry
matches = await execute_with_retry(
    fetch_matches,
    max_retries=3,
    base_delay=1.0,
    max_delay=30.0,
    operation_name="fetch matches"
)
```

**Decorator:**

```python
from src.workflow.database_retry import with_retry

@with_retry(max_retries=3, base_delay=1.0, operation_name="store prediction")
async def store_prediction(match_id: str, prediction: float):
    async with db.session() as session:
        await session.execute(insert_query, {...})
        await session.commit()
```

#### Retry Behavior

1. **First Attempt**: Execute operation immediately
2. **Transient Error**: Wait `base_delay * 2^0 = 1s`, retry
3. **Second Failure**: Wait `base_delay * 2^1 = 2s`, retry
4. **Third Failure**: Wait `base_delay * 2^2 = 4s`, retry
5. **Max Retries Reached**: Raise `DatabaseRetryError`

#### Transient Errors (Retried)

- Connection errors (refused, timeout, reset)
- Lock wait timeout
- Deadlock
- Too many connections
- Server has gone away
- Network errors

#### Non-Transient Errors (Not Retried)

- Syntax errors
- Table/column not found
- Constraint violations
- Authentication failures

### 4. RetryConfig

Configuration object for retry behavior.

#### Usage

```python
from src.workflow.database_retry import RetryConfig

# Create config
config = RetryConfig(
    max_retries=5,
    base_delay=2.0,
    max_delay=60.0,
    enabled=True
)

# From dictionary
config = RetryConfig.from_dict({
    'max_retries': 5,
    'base_delay': 2.0,
    'max_delay': 60.0
})

# To dictionary
config_dict = config.to_dict()
```

## Integration with Workflow Orchestrator

The workflow orchestrator uses both logging and retry infrastructure:

```python
from src.workflow.workflow_orchestrator import WorkflowOrchestrator

# Initialize orchestrator (automatically sets up logging)
orchestrator = WorkflowOrchestrator(
    db_manager=db_manager,
    xg_engine=xg_engine,
    football_data_client=client,
    config={
        'workflow_log_file': 'logs/workflow.json',
        'edge_threshold': 0.05,
        'synced_competitions': [...]
    }
)

# Run workflow (with automatic logging and retry)
summary = await orchestrator.run_daily_workflow()
```

The orchestrator:
- Uses `WorkflowLogger` for structured logging
- Wraps database operations with `execute_with_retry`
- Generates workflow summary reports
- Stores logs in `workflow_logs` table

## Database Schema

### workflow_logs Table

```sql
CREATE TABLE workflow_logs (
    log_id SERIAL PRIMARY KEY,
    workflow_date DATE NOT NULL,
    stage VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,  -- 'success', 'failure', 'partial'
    matches_processed INTEGER,
    bets_identified INTEGER,
    error_count INTEGER,
    message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_workflow_logs_date ON workflow_logs(workflow_date);
```

## Best Practices

### 1. Component-Specific Loggers

Create a logger for each component:

```python
class OddsFetcher:
    def __init__(self, db_manager, config):
        self.logger = WorkflowLogger(
            component="OddsFetcher",
            db_manager=db_manager
        )
```

### 2. Include Context

Always include relevant context (match_id, goal_line):

```python
self.logger.info("Processing match", 
                match_id=match_id,
                home_team=home_team,
                away_team=away_team)
```

### 3. Use Appropriate Log Levels

- **DEBUG**: Detailed information for debugging
- **INFO**: General workflow progress
- **WARNING**: Recoverable issues (missing data, rate limits)
- **ERROR**: Failed operations that don't halt workflow
- **CRITICAL**: System failures that halt workflow

### 4. Wrap Database Operations

Always wrap database operations with retry logic:

```python
# Good
result = await execute_with_retry(
    db_operation,
    operation_name="fetch odds"
)

# Bad (no retry)
result = await db_operation()
```

### 5. Log Errors with Context

Include exception objects and context:

```python
try:
    result = await operation()
except Exception as e:
    self.logger.error(
        "Operation failed",
        match_id=match_id,
        error=e,
        additional_context="..."
    )
```

## Examples

See `examples/logging_and_retry_example.py` for complete examples:

```bash
python examples/logging_and_retry_example.py
```

## Testing

Run tests for logging and retry infrastructure:

```bash
# Test logging
pytest tests/test_workflow_logger.py -v

# Test retry logic
pytest tests/test_database_retry.py -v
```

## Requirements Validation

This infrastructure satisfies the following requirements:

- **Requirement 10.1**: Error logging with match details
- **Requirement 10.2**: Prediction failure logging
- **Requirement 10.3**: Database retry with exponential backoff (up to 3 times)
- **Requirement 10.4**: Workflow summary report generation
