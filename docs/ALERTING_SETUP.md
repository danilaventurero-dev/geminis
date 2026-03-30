# Alerting System Setup Guide

## Overview

The alerting system provides notifications for critical errors and workflow summaries through multiple channels:
- **Email**: Critical error notifications
- **Slack**: Workflow summaries and alerts
- **Discord**: Workflow summaries and alerts

## Configuration

Edit `config/workflow_config.yaml` to enable and configure alerting:

```yaml
alerts:
  enabled: true  # Master switch for all alerts
  
  # Email notifications for critical errors
  email:
    enabled: true
    recipients:
      - "admin@example.com"
      - "team@example.com"
    smtp_host: "smtp.gmail.com"
    smtp_port: 587
    smtp_username: "your-email@gmail.com"
    smtp_password: "your-app-password"  # Use app-specific password for Gmail
    smtp_from: "workflow-alerts@example.com"
  
  # Slack webhook integration
  slack:
    enabled: true
    webhook_url: "https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
  
  # Discord webhook integration
  discord:
    enabled: true
    webhook_url: "https://discord.com/api/webhooks/YOUR/WEBHOOK/URL"
  
  # Alert thresholds
  execution_time_threshold_minutes: 30  # Alert if workflow takes longer
  zero_bets_consecutive_days_threshold: 3  # Alert if no bets for X days
```

## Setting Up Email Alerts

### Gmail Setup

1. Enable 2-factor authentication on your Google account
2. Generate an app-specific password:
   - Go to Google Account settings
   - Security → 2-Step Verification → App passwords
   - Generate a new app password for "Mail"
3. Use this app password in the configuration (not your regular password)

### Other SMTP Providers

For other email providers, update the SMTP settings:
- **Outlook/Office365**: `smtp.office365.com`, port 587
- **Yahoo**: `smtp.mail.yahoo.com`, port 587
- **Custom SMTP**: Use your provider's settings

## Setting Up Slack Alerts

1. Create a Slack app or use an existing one
2. Enable Incoming Webhooks
3. Add a webhook to your desired channel
4. Copy the webhook URL to the configuration

**Slack Webhook Setup:**
- Go to https://api.slack.com/apps
- Create a new app or select existing
- Navigate to "Incoming Webhooks"
- Activate Incoming Webhooks
- Click "Add New Webhook to Workspace"
- Select the channel and authorize
- Copy the webhook URL

## Setting Up Discord Alerts

1. Open your Discord server
2. Go to Server Settings → Integrations → Webhooks
3. Create a new webhook
4. Select the channel for alerts
5. Copy the webhook URL to the configuration

**Discord Webhook Setup:**
- Right-click on the channel → Edit Channel
- Integrations → Webhooks → New Webhook
- Name it (e.g., "Workflow Alerts")
- Copy the webhook URL

## Alert Types

### 1. Critical Error Alerts

Sent when the workflow encounters a critical error that halts execution.

**Triggers:**
- Database connection failures after all retries
- API authentication failures
- Unhandled exceptions in workflow orchestrator

**Channels:** Email, Slack, Discord

**Example:**
```
🚨 CRITICAL: Workflow Error - 2024-01-15 09:30

Critical Error in Automated Daily Workflow
==========================================

Time: 2024-01-15 09:30:45
Error: Database connection failed

Connection timeout after 30 seconds
[Stack trace...]

This error has halted the workflow execution.
Please investigate immediately.
```

### 2. Workflow Summary Alerts

Sent after each daily workflow execution with summary statistics.

**Triggers:**
- After every workflow execution
- Only sent via email if there are errors or alert conditions

**Channels:** Slack, Discord (always), Email (only with errors)

**Example:**
```
Daily Workflow Summary - 2024-01-15
==================================================

Status: ✅ Success
Execution Time: 5.2 minutes

Matches Retrieved: 47
Matches Processed: 45
Value Bets Identified: 12

⚠️ Warnings (2):
  - Match 123: No closing odds available
  - Match 456: Rate limit hit, retried successfully
```

### 3. Database Connection Failure Alerts

Sent when database connection fails after all retry attempts.

**Triggers:**
- Database connection fails after 3 retries

**Channels:** Email, Slack, Discord

### 4. Zero Bets Consecutive Days Alert

Sent when no value bets are identified for multiple consecutive days.

**Triggers:**
- Zero value bets for N consecutive days (configurable, default: 3)
- May indicate model issues or data problems

**Channels:** Email, Slack, Discord

**Example:**
```
⚠️ Zero Value Bets for 5 Consecutive Days

The workflow has identified zero value bets for 5 consecutive days.
This may indicate:
- Model issue or misconfiguration
- Data quality problems
- Market conditions (very unlikely for this duration)

Please investigate the model and data pipeline.
```

### 5. Execution Time Threshold Alert

Included in workflow summary when execution time exceeds threshold.

**Triggers:**
- Workflow execution time exceeds configured threshold (default: 30 minutes)

**Channels:** Included in workflow summary alerts

## Testing Alerts

### Test Email Configuration

Create a test script `scripts/test_email_alert.py`:

```python
import asyncio
from src.workflow.alerting import AlertConfig, AlertManager

async def test_email():
    config = AlertConfig(
        enabled=True,
        email_enabled=True,
        email_recipients=["your-email@example.com"],
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="your-email@gmail.com",
        smtp_password="your-app-password",
        smtp_from="alerts@example.com"
    )
    
    manager = AlertManager(config)
    await manager.send_critical_error_alert(
        error_message="Test alert - please ignore",
        error_details="This is a test of the email alerting system."
    )
    print("Test email sent!")

if __name__ == "__main__":
    asyncio.run(test_email())
```

Run: `python scripts/test_email_alert.py`

### Test Slack Webhook

```python
import asyncio
from src.workflow.alerting import AlertConfig, AlertManager
from datetime import date

async def test_slack():
    config = AlertConfig(
        enabled=True,
        slack_enabled=True,
        slack_webhook_url="https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
    )
    
    manager = AlertManager(config)
    await manager.send_workflow_summary_alert(
        workflow_date=date.today(),
        matches_retrieved=10,
        matches_processed=10,
        value_bets_identified=3,
        errors=[],
        warnings=["Test warning"],
        execution_time_seconds=120
    )
    print("Test Slack message sent!")

if __name__ == "__main__":
    asyncio.run(test_slack())
```

### Test Discord Webhook

```python
import asyncio
from src.workflow.alerting import AlertConfig, AlertManager
from datetime import date

async def test_discord():
    config = AlertConfig(
        enabled=True,
        discord_enabled=True,
        discord_webhook_url="https://discord.com/api/webhooks/YOUR/WEBHOOK/URL"
    )
    
    manager = AlertManager(config)
    await manager.send_workflow_summary_alert(
        workflow_date=date.today(),
        matches_retrieved=10,
        matches_processed=10,
        value_bets_identified=3,
        errors=[],
        warnings=["Test warning"],
        execution_time_seconds=120
    )
    print("Test Discord message sent!")

if __name__ == "__main__":
    asyncio.run(test_discord())
```

## Troubleshooting

### Email Alerts Not Sending

1. **Check SMTP credentials**: Verify username and password are correct
2. **App-specific password**: For Gmail, use an app-specific password, not your regular password
3. **Firewall**: Ensure port 587 is not blocked
4. **Check logs**: Look for error messages in `logs/workflow.log`

### Slack Alerts Not Sending

1. **Verify webhook URL**: Ensure the URL is correct and active
2. **Check permissions**: Webhook must have permission to post to the channel
3. **Test webhook**: Use curl to test:
   ```bash
   curl -X POST -H 'Content-type: application/json' \
     --data '{"text":"Test message"}' \
     YOUR_WEBHOOK_URL
   ```

### Discord Alerts Not Sending

1. **Verify webhook URL**: Ensure the URL is correct and active
2. **Check channel permissions**: Webhook must have permission to post
3. **Test webhook**: Use curl to test:
   ```bash
   curl -X POST -H 'Content-type: application/json' \
     --data '{"content":"Test message"}' \
     YOUR_WEBHOOK_URL
   ```

## Security Best Practices

1. **Never commit credentials**: Keep `workflow_config.yaml` out of version control if it contains real credentials
2. **Use environment variables**: Consider using environment variables for sensitive data:
   ```python
   import os
   config['alerts']['email']['smtp_password'] = os.getenv('SMTP_PASSWORD')
   ```
3. **Rotate credentials**: Regularly rotate SMTP passwords and webhook URLs
4. **Limit recipients**: Only send alerts to necessary personnel
5. **Use app-specific passwords**: For Gmail, always use app-specific passwords

## Integration with Workflow

The alerting system is automatically integrated into the workflow orchestrator:

```python
from src.workflow.workflow_orchestrator import WorkflowOrchestrator

# Alerts are automatically sent during workflow execution
orchestrator = WorkflowOrchestrator(db_manager, xg_engine, football_client, config)
summary = await orchestrator.run_daily_workflow()

# Alerts sent:
# - Workflow summary (always via Slack/Discord)
# - Critical errors (if any occur)
# - Database failures (if connection fails)
# - Zero bets alert (if threshold reached)
```

## Monitoring Alert Delivery

Check the workflow logs for alert delivery status:

```bash
tail -f logs/workflow.log | grep -i alert
```

Successful alerts will log:
```
INFO: Email alert sent to 2 recipients
INFO: Slack alert sent successfully
INFO: Discord alert sent successfully
```

Failed alerts will log:
```
ERROR: Failed to send email alert: [error details]
ERROR: Failed to send Slack alert: [error details]
```

## Customizing Alert Messages

To customize alert messages, modify the methods in `src/workflow/alerting.py`:

- `send_critical_error_alert()`: Critical error format
- `send_workflow_summary_alert()`: Summary format
- `send_database_connection_failure_alert()`: Database error format
- `send_zero_bets_consecutive_days_alert()`: Zero bets alert format

## Running Tests

Run the alerting system tests:

```bash
pytest tests/workflow/test_alerting.py -v
```

This will test:
- Email notification sending
- Slack webhook integration
- Discord webhook integration
- Alert trigger conditions
- Configuration loading
