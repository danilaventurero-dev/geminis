# Workflow Scheduler Setup Guide

This guide explains how to set up and run the automated workflow scheduler.

## Overview

The workflow scheduler automates three key tasks:

1. **Daily Workflow** - Runs once per day at configured time (default: 9:00 AM)
   - Retrieves today's matches
   - Fetches opening odds
   - Generates predictions
   - Detects value bets

2. **Closing Odds Collection** - Runs every 5 minutes
   - Collects closing odds for matches starting within 15 minutes
   - Enables CLV (Closing Line Value) calculation

3. **Result Tracking** - Runs every 30 minutes
   - Updates match results for completed matches
   - Calculates performance metrics

## Configuration

Edit `config/workflow_config.yaml` to configure the scheduler:

```yaml
schedule:
  daily_workflow_time: "09:00"  # Run daily at 9 AM
  closing_odds_minutes_before: 15  # Fetch closing odds 15 min before kickoff
  result_check_hours_after: 3  # Check results 3 hours after kickoff
```

## Running the Scheduler

### Option 1: Manual Execution (Development)

Run the scheduler directly:

```bash
python scripts/run_scheduler.py
```

The scheduler will run continuously until stopped with Ctrl+C.

### Option 2: Systemd Service (Production - Linux)

For production deployment on Linux systems, set up a systemd service:

#### 1. Create Service File

Create `/etc/systemd/system/workflow-scheduler.service`:

```ini
[Unit]
Description=Automated Daily Workflow Scheduler
After=network.target postgresql.service

[Service]
Type=simple
User=YOUR_USERNAME
WorkingDirectory=/path/to/your/project
Environment="PATH=/path/to/your/venv/bin:/usr/bin"
ExecStart=/path/to/your/venv/bin/python scripts/run_scheduler.py
Restart=always
RestartSec=10
StandardOutput=append:/path/to/your/project/logs/scheduler.log
StandardError=append:/path/to/your/project/logs/scheduler.log

[Install]
WantedBy=multi-user.target
```

**Replace:**
- `YOUR_USERNAME` with your system username
- `/path/to/your/project` with the actual project path
- `/path/to/your/venv` with your Python virtual environment path

#### 2. Enable and Start Service

```bash
# Reload systemd to recognize new service
sudo systemctl daemon-reload

# Enable service to start on boot
sudo systemctl enable workflow-scheduler

# Start the service
sudo systemctl start workflow-scheduler

# Check status
sudo systemctl status workflow-scheduler
```

#### 3. Manage Service

```bash
# Stop the service
sudo systemctl stop workflow-scheduler

# Restart the service
sudo systemctl restart workflow-scheduler

# View logs
sudo journalctl -u workflow-scheduler -f

# View recent logs
sudo journalctl -u workflow-scheduler -n 100
```

### Option 3: Cron (Alternative)

If you prefer cron over a continuous service, you can schedule individual tasks:

```bash
# Edit crontab
crontab -e

# Add entries (adjust paths as needed)
# Daily workflow at 9:00 AM
0 9 * * * cd /path/to/project && /path/to/venv/bin/python -c "import asyncio; from src.workflow.scheduler import WorkflowScheduler; asyncio.run(scheduler.run_daily_workflow_scheduled())"

# Closing odds collection every 5 minutes
*/5 * * * * cd /path/to/project && /path/to/venv/bin/python -c "import asyncio; from src.workflow.scheduler import WorkflowScheduler; asyncio.run(scheduler.run_closing_odds_collection_scheduled())"

# Result tracking every 30 minutes
*/30 * * * * cd /path/to/project && /path/to/venv/bin/python -c "import asyncio; from src.workflow.scheduler import WorkflowScheduler; asyncio.run(scheduler.run_result_tracking_scheduled())"
```

**Note:** The systemd service approach is recommended over cron because:
- Better process management and automatic restarts
- Integrated logging with journalctl
- Dependency management (waits for network and database)
- Single continuous process is more efficient

### Option 4: Docker (Container Deployment)

Create a `Dockerfile.scheduler`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Run scheduler
CMD ["python", "scripts/run_scheduler.py"]
```

Build and run:

```bash
# Build image
docker build -f Dockerfile.scheduler -t workflow-scheduler .

# Run container
docker run -d \
  --name workflow-scheduler \
  --restart unless-stopped \
  -v $(pwd)/logs:/app/logs \
  -v $(pwd)/config:/app/config \
  --env-file .env \
  workflow-scheduler
```

## Locking Mechanism

The scheduler uses file-based locking to ensure only one instance runs at a time:

- Lock file: `logs/workflow.lock`
- If another instance is running, new instances will exit gracefully
- Lock is automatically released when the scheduler stops

This prevents:
- Duplicate workflow executions
- Race conditions in database updates
- Resource conflicts

## Manual Odds Input (Fallback)

When web scraping fails, use the manual odds input interface:

```bash
python -m src.workflow.manual_odds_input
```

This interactive CLI will:
1. Show matches missing odds for today
2. Prompt you to select a match
3. Guide you through entering odds for multiple goal lines
4. Validate and save the odds to the database

The manually entered odds are marked with `bookmaker='manual'` in the database.

## Monitoring

### Check Scheduler Status

```bash
# If running as systemd service
sudo systemctl status workflow-scheduler

# If running manually
ps aux | grep run_scheduler.py
```

### View Logs

```bash
# Scheduler logs
tail -f logs/scheduler.log

# Workflow logs (JSON format)
tail -f logs/workflow.json

# Application logs
tail -f logs/app.log

# Systemd logs (if using systemd)
sudo journalctl -u workflow-scheduler -f
```

### Check Workflow Execution

Query the `workflow_logs` table to see execution history:

```sql
SELECT 
    workflow_date,
    stage,
    status,
    matches_processed,
    bets_identified,
    error_count,
    message,
    created_at
FROM workflow_logs
ORDER BY created_at DESC
LIMIT 10;
```

### Check Lock Status

```bash
# Check if lock file exists
ls -la logs/workflow.lock

# See which process holds the lock
cat logs/workflow.lock
```

## Troubleshooting

### Scheduler Won't Start

1. Check if another instance is running:
   ```bash
   ps aux | grep run_scheduler.py
   ```

2. Remove stale lock file if no process is running:
   ```bash
   rm logs/workflow.lock
   ```

3. Check database connectivity:
   ```bash
   psql -h localhost -U postgres -d sports_betting -c "SELECT 1;"
   ```

### Daily Workflow Not Running

1. Check scheduler logs for errors
2. Verify configuration in `config/workflow_config.yaml`
3. Ensure system time is correct:
   ```bash
   date
   ```

### Closing Odds Not Collected

1. Check if matches are scheduled within the time window
2. Verify scraper is working:
   ```bash
   python scripts/test_betsson_scraper.py
   ```

3. Check for rate limiting or IP blocking

### Results Not Updating

1. Verify Football-Data API credentials in `.env`
2. Check API quota/rate limits
3. Ensure matches have `status='FINISHED'` in database

## Performance Considerations

### Resource Usage

- **Memory**: ~100-200 MB for scheduler process
- **CPU**: Minimal (mostly idle, spikes during workflow execution)
- **Disk**: Log files grow over time (implement log rotation)

### Log Rotation

Set up log rotation to prevent disk space issues:

Create `/etc/logrotate.d/workflow-scheduler`:

```
/path/to/your/project/logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 0644 YOUR_USERNAME YOUR_USERNAME
}
```

### Database Connections

The scheduler maintains a connection pool. Monitor active connections:

```sql
SELECT 
    count(*),
    state
FROM pg_stat_activity
WHERE datname = 'sports_betting'
GROUP BY state;
```

## Security Considerations

1. **File Permissions**: Ensure lock file directory is writable only by scheduler user
2. **Database Credentials**: Store in `.env` file with restricted permissions (chmod 600)
3. **API Keys**: Never commit API keys to version control
4. **Log Files**: May contain sensitive data - restrict access

## Alerting (Optional)

Enable alerting in `config/workflow_config.yaml`:

```yaml
alerts:
  enabled: true
  email:
    enabled: true
    recipients:
      - your-email@example.com
  slack:
    enabled: true
    webhook_url: "https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
```

Alerts are sent for:
- Critical errors that halt workflow
- Database connection failures
- Zero value bets for multiple consecutive days
- Workflow execution time exceeds threshold

## Testing

Test individual scheduler components:

```bash
# Test daily workflow (without scheduling)
python -c "
import asyncio
from scripts.run_scheduler import *
asyncio.run(orchestrator.run_daily_workflow())
"

# Test closing odds collection
python -c "
import asyncio
from scripts.run_scheduler import *
asyncio.run(scheduler.run_closing_odds_collection_scheduled())
"

# Test result tracking
python -c "
import asyncio
from scripts.run_scheduler import *
asyncio.run(scheduler.run_result_tracking_scheduled())
"
```

## Next Steps

After setting up the scheduler:

1. Monitor the first few executions to ensure everything works
2. Set up log rotation to manage disk space
3. Configure alerting for critical errors
4. Document any manual interventions needed
5. Create backup strategy for database and logs
