# Task 14 Implementation: Scheduling and Automation

## Overview

This document describes the implementation of Task 14 from the automated-daily-workflow spec: **Implement scheduling and automation**.

## Implemented Components

### 1. Workflow Scheduler (`src/workflow/scheduler.py`)

The `WorkflowScheduler` class provides automated execution of workflow tasks with the following features:

#### Key Features

**Daily Workflow Execution**
- Runs at configured time (default: 9:00 AM)
- File-based locking mechanism prevents concurrent executions
- Uses `fcntl` for exclusive locks on Unix systems
- Automatically releases lock after execution

**Closing Odds Collection**
- Runs every 5 minutes
- Collects closing odds for matches starting within 15 minutes
- Enables CLV (Closing Line Value) calculation

**Result Tracking**
- Runs every 30 minutes
- Updates results for matches completed 3 hours ago
- Triggers performance metrics calculation

#### Locking Mechanism

The scheduler implements a robust locking mechanism to ensure only one workflow instance runs at a time:

```python
# Lock file location
logs/workflow.lock

# Lock acquisition
scheduler.acquire_lock()  # Returns True if successful, False if locked

# Lock release
scheduler.release_lock()

# Context manager support
with scheduler:
    # Lock is automatically acquired and released
    pass
```

**How it works:**
1. Creates lock file at `logs/workflow.lock`
2. Uses `fcntl.flock()` for exclusive, non-blocking lock
3. Writes process PID to lock file for debugging
4. Automatically releases lock on exit or error
5. Second instance attempting to run will skip execution

#### Configuration

Configure scheduling in `config/workflow_config.yaml`:

```yaml
schedule:
  daily_workflow_time: "09:00"  # HH:MM format
  closing_odds_minutes_before: 15  # Minutes before kickoff
  result_check_hours_after: 3  # Hours after kickoff
```

#### Usage

**Programmatic Usage:**

```python
from src.workflow.scheduler import WorkflowScheduler

# Create scheduler
scheduler = WorkflowScheduler(
    orchestrator=orchestrator,
    db_manager=db_manager,
    config=config
)

# Run scheduler loop (continuous)
await scheduler.run_scheduler_loop()

# Or run individual tasks
await scheduler.run_daily_workflow_scheduled()
await scheduler.run_closing_odds_collection_scheduled()
await scheduler.run_result_tracking_scheduled()
```

**Command Line:**

```bash
# Run scheduler continuously
python scripts/run_scheduler.py

# Or run as module
python -m src.workflow.scheduler
```

### 2. Manual Odds Input Interface (`src/workflow/manual_odds_input.py`)

The `ManualOddsInput` class provides a fallback interface for entering odds manually when web scraping fails.

#### Key Features

**Input Validation**
- Validates match_id (must be valid UUID)
- Validates goal_line (must be non-negative number)
- Validates odds (must be >= 1.01)
- Validates odds_type ('opening' or 'closing')

**Data Storage**
- Stores odds in `odds_data` table
- Marks manual entries with `bookmaker='manual'`
- Supports ON CONFLICT UPDATE for corrections
- Maintains referential integrity with matches table

**Batch Operations**
- Add multiple goal lines for a match at once
- Partial success handling (continues on individual failures)
- Returns count of successfully added entries

**Match Discovery**
- Identifies matches missing odds for a given date
- Displays match details (teams, competition, kickoff time)
- Helps prioritize manual input efforts

#### Usage

**Interactive CLI:**

```bash
# Run interactive CLI
python -m src.workflow.manual_odds_input

# The CLI will:
# 1. Show matches missing odds for today
# 2. Prompt for match selection
# 3. Guide through entering odds for multiple goal lines
# 4. Validate and save to database
```

**Programmatic Usage:**

```python
from src.workflow.manual_odds_input import ManualOddsInput

manual_input = ManualOddsInput(db_manager)

# Add single odds entry
await manual_input.add_odds(
    match_id=match_id,
    goal_line=2.5,
    over_odds=1.85,
    under_odds=2.05,
    odds_type='opening',
    bookmaker='manual'
)

# Add multiple goal lines at once
odds_list = [
    {'goal_line': 2.5, 'over_odds': 1.85, 'under_odds': 2.05, 'odds_type': 'opening'},
    {'goal_line': 3.5, 'over_odds': 2.50, 'under_odds': 1.60, 'odds_type': 'opening'}
]
success_count = await manual_input.add_odds_batch(match_id, odds_list)

# Find matches missing odds
matches = await manual_input.get_matches_missing_odds()
for match in matches:
    print(f"{match['home_team']} vs {match['away_team']}")
```

### 3. Scheduler Runner Script (`scripts/run_scheduler.py`)

A production-ready script for running the scheduler with proper initialization and error handling.

#### Features

- Loads configuration from `config/workflow_config.yaml`
- Initializes all required components (database, xG engine, Football-Data client)
- Sets up logging to both file and console
- Displays schedule configuration on startup
- Handles graceful shutdown on Ctrl+C
- Logs fatal errors and exits with appropriate code

#### Usage

```bash
python scripts/run_scheduler.py
```

### 4. Systemd Service Template (`config/workflow-scheduler.service.template`)

A systemd service template for production deployment on Linux systems.

#### Features

- Automatic start on system boot
- Automatic restart on failure
- Dependency management (waits for network and PostgreSQL)
- Integrated logging with journalctl
- Security hardening options (commented out)

#### Installation

See `docs/SCHEDULER_SETUP.md` for detailed installation instructions.

### 5. Documentation

**`docs/SCHEDULER_SETUP.md`**
- Comprehensive setup guide
- Multiple deployment options (manual, systemd, cron, Docker)
- Configuration instructions
- Monitoring and troubleshooting
- Security considerations
- Performance tuning

## Requirements Validation

### Requirement 1.1: Daily Workflow Execution ✓

**Acceptance Criteria:**
- ✓ Workflow executes once per day at scheduled time
- ✓ Locking mechanism ensures only one instance runs
- ✓ Configurable execution time (default: 9:00 AM)

**Implementation:**
- `WorkflowScheduler.run_daily_workflow_scheduled()` executes workflow at configured time
- File-based locking with `fcntl` prevents concurrent executions
- `last_daily_run_date` tracking prevents multiple runs on same day

### Requirement 3.4: Closing Odds Collection ✓

**Acceptance Criteria:**
- ✓ Closing odds retrieved within 15 minutes before match kickoff
- ✓ Automated scheduling for closing odds collection

**Implementation:**
- `WorkflowScheduler.run_closing_odds_collection_scheduled()` runs every 5 minutes
- Queries database for matches starting within configured window (default: 15 minutes)
- Calls `WorkflowOrchestrator.run_closing_odds_collection()` for each match

### Requirement 2.4: Manual Odds Input ✓

**Acceptance Criteria:**
- ✓ CLI or simple interface for manual odds input
- ✓ Validates input data (match_id, goal_line, odds format)
- ✓ Stores manually entered odds with source marker

**Implementation:**
- `ManualOddsInput` class provides programmatic interface
- Interactive CLI in `manual_odds_input.py` module
- Comprehensive validation of all inputs
- Stores with `bookmaker='manual'` marker

## Testing

### Unit Tests

**`tests/test_scheduler.py`**
- Tests locking mechanism (acquire, release, concurrent access)
- Tests configuration parsing
- Tests scheduled task execution
- Tests error handling
- Tests database queries for matches
- Tests context manager interface

**`tests/test_manual_odds_input.py`**
- Tests input validation (valid and invalid cases)
- Tests odds addition (single and batch)
- Tests match discovery
- Tests edge cases and boundary values
- Tests ON CONFLICT UPDATE behavior

### Running Tests

```bash
# Run scheduler tests
pytest tests/test_scheduler.py -v

# Run manual input tests
pytest tests/test_manual_odds_input.py -v

# Run all Task 14 tests
pytest tests/test_scheduler.py tests/test_manual_odds_input.py -v
```

## Deployment Options

### Option 1: Manual Execution (Development)

```bash
python scripts/run_scheduler.py
```

**Pros:**
- Simple to start/stop
- Easy debugging
- No system configuration needed

**Cons:**
- Requires terminal session
- No automatic restart
- Manual start after reboot

### Option 2: Systemd Service (Production - Linux)

```bash
# Install service
sudo cp config/workflow-scheduler.service.template /etc/systemd/system/workflow-scheduler.service
# Edit service file with actual paths
sudo systemctl daemon-reload
sudo systemctl enable workflow-scheduler
sudo systemctl start workflow-scheduler
```

**Pros:**
- Automatic start on boot
- Automatic restart on failure
- Integrated logging
- Process management

**Cons:**
- Linux only
- Requires root access for setup

### Option 3: Cron (Alternative)

```bash
# Add to crontab
0 9 * * * cd /path/to/project && python scripts/run_scheduler.py
```

**Pros:**
- Simple configuration
- Works on all Unix systems

**Cons:**
- No automatic restart
- Less efficient (multiple processes)
- Harder to monitor

### Option 4: Docker (Container Deployment)

```bash
docker build -f Dockerfile.scheduler -t workflow-scheduler .
docker run -d --name workflow-scheduler workflow-scheduler
```

**Pros:**
- Isolated environment
- Easy deployment
- Portable across systems

**Cons:**
- Requires Docker setup
- Additional complexity

## Monitoring

### Check Scheduler Status

```bash
# Systemd
sudo systemctl status workflow-scheduler

# Process
ps aux | grep run_scheduler.py

# Lock file
cat logs/workflow.lock
```

### View Logs

```bash
# Scheduler logs
tail -f logs/scheduler.log

# Workflow logs
tail -f logs/workflow.json

# Systemd logs
sudo journalctl -u workflow-scheduler -f
```

### Database Monitoring

```sql
-- Check workflow execution history
SELECT * FROM workflow_logs ORDER BY created_at DESC LIMIT 10;

-- Check manually entered odds
SELECT * FROM odds_data WHERE bookmaker = 'manual';

-- Check lock status
SELECT pg_advisory_lock_status();
```

## Troubleshooting

### Scheduler Won't Start

1. Check for existing lock: `rm logs/workflow.lock`
2. Check database connectivity
3. Verify configuration file exists
4. Check Python environment

### Daily Workflow Not Running

1. Check scheduler logs
2. Verify system time is correct
3. Check configuration time format
4. Ensure lock is released

### Manual Odds Input Fails

1. Verify match exists in database
2. Check odds format (>= 1.01)
3. Verify database connectivity
4. Check for constraint violations

## Security Considerations

1. **Lock File**: Ensure `logs/` directory has proper permissions
2. **Database Credentials**: Store in `.env` with restricted permissions (chmod 600)
3. **API Keys**: Never commit to version control
4. **Log Files**: May contain sensitive data - restrict access
5. **Systemd Service**: Run as non-root user

## Performance

### Resource Usage

- **Memory**: ~100-200 MB
- **CPU**: Minimal (mostly idle)
- **Disk**: Log files grow over time

### Optimization

- Implement log rotation
- Monitor database connection pool
- Use indexes on frequently queried columns
- Consider caching for repeated queries

## Future Enhancements

1. **Alerting**: Email/Slack notifications for critical errors
2. **Web UI**: Browser-based manual odds input
3. **API**: REST API for programmatic odds entry
4. **Metrics**: Prometheus metrics for monitoring
5. **Health Checks**: HTTP endpoint for health monitoring
6. **Distributed Locking**: Redis-based locking for multi-server deployment

## Summary

Task 14 has been successfully implemented with:

✓ **Sub-task 14.1**: Scheduler for daily workflow execution
  - Daily trigger at configured time
  - File-based locking mechanism
  - Closing odds collection scheduler
  - Result tracking scheduler

✓ **Sub-task 14.2**: Manual input interface for fallback odds entry
  - Interactive CLI
  - Programmatic API
  - Input validation
  - Batch operations

All requirements (1.1, 3.4, 2.4) have been validated and met.
