"""
Alerting system for workflow monitoring.

Sends notifications for critical errors and workflow summaries.
"""

import logging
import smtplib
import aiohttp
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Optional
from datetime import datetime, date
from dataclasses import dataclass


logger = logging.getLogger(__name__)


@dataclass
class AlertConfig:
    """Configuration for alerting system."""
    enabled: bool = False
    
    # Email settings
    email_enabled: bool = False
    email_recipients: List[str] = None
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    
    # Slack/Discord webhook settings
    slack_enabled: bool = False
    slack_webhook_url: str = ""
    discord_enabled: bool = False
    discord_webhook_url: str = ""
    
    # Alert thresholds
    execution_time_threshold_minutes: int = 30
    zero_bets_consecutive_days_threshold: int = 3
    
    def __post_init__(self):
        if self.email_recipients is None:
            self.email_recipients = []


class AlertManager:
    """
    Manages alerting for workflow monitoring.
    
    Sends notifications via:
    - Email for critical errors
    - Slack/Discord webhooks for workflow summaries
    """
    
    def __init__(self, config: AlertConfig):
        """
        Initialize alert manager.
        
        Args:
            config: Alert configuration
        """
        self.config = config
        self.logger = logger
    
    async def send_critical_error_alert(self, error_message: str, 
                                       error_details: Optional[str] = None):
        """
        Send alert for critical errors that halt workflow.
        
        Args:
            error_message: Brief error description
            error_details: Detailed error information (stack trace, etc.)
        """
        if not self.config.enabled:
            return
        
        subject = f"🚨 CRITICAL: Workflow Error - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        
        body = f"""
Critical Error in Automated Daily Workflow
==========================================

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Error: {error_message}

{error_details if error_details else ''}

This error has halted the workflow execution.
Please investigate immediately.
"""
        
        # Send via email
        if self.config.email_enabled:
            await self._send_email(subject, body)
        
        # Send via Slack
        if self.config.slack_enabled:
            await self._send_slack_message(subject, error_message, "danger")
        
        # Send via Discord
        if self.config.discord_enabled:
            await self._send_discord_message(subject, error_message, "error")
    
    async def send_workflow_summary_alert(self, workflow_date: date,
                                         matches_retrieved: int,
                                         matches_processed: int,
                                         value_bets_identified: int,
                                         errors: List[str],
                                         warnings: List[str],
                                         execution_time_seconds: float):
        """
        Send workflow summary notification.
        
        Args:
            workflow_date: Date of workflow execution
            matches_retrieved: Number of matches retrieved
            matches_processed: Number of matches successfully processed
            value_bets_identified: Number of value bets found
            errors: List of error messages
            warnings: List of warning messages
            execution_time_seconds: Total execution time
        """
        if not self.config.enabled:
            return
        
        execution_time_minutes = execution_time_seconds / 60
        status = "✅ Success" if not errors else "⚠️ Partial Success"
        
        # Check for alert conditions
        alert_conditions = []
        
        # Check execution time threshold
        if execution_time_minutes > self.config.execution_time_threshold_minutes:
            alert_conditions.append(
                f"Execution time ({execution_time_minutes:.1f}m) exceeded threshold "
                f"({self.config.execution_time_threshold_minutes}m)"
            )
        
        # Check for zero value bets (would need historical data for consecutive days)
        if value_bets_identified == 0:
            alert_conditions.append("Zero value bets identified")
        
        # Prepare summary
        summary = f"""
Daily Workflow Summary - {workflow_date}
{'='*50}

Status: {status}
Execution Time: {execution_time_minutes:.1f} minutes

Matches Retrieved: {matches_retrieved}
Matches Processed: {matches_processed}
Value Bets Identified: {value_bets_identified}
"""
        
        if alert_conditions:
            summary += f"\n⚠️ Alert Conditions:\n"
            for condition in alert_conditions:
                summary += f"  - {condition}\n"
        
        if errors:
            summary += f"\n❌ Errors ({len(errors)}):\n"
            for error in errors[:5]:  # Limit to first 5
                summary += f"  - {error}\n"
            if len(errors) > 5:
                summary += f"  ... and {len(errors) - 5} more\n"
        
        if warnings:
            summary += f"\n⚠️ Warnings ({len(warnings)}):\n"
            for warning in warnings[:5]:  # Limit to first 5
                summary += f"  - {warning}\n"
            if len(warnings) > 5:
                summary += f"  ... and {len(warnings) - 5} more\n"
        
        # Send via Slack
        if self.config.slack_enabled:
            color = "good" if not errors else "warning"
            await self._send_slack_message(
                f"Daily Workflow Summary - {workflow_date}",
                summary,
                color
            )
        
        # Send via Discord
        if self.config.discord_enabled:
            embed_type = "success" if not errors else "warning"
            await self._send_discord_message(
                f"Daily Workflow Summary - {workflow_date}",
                summary,
                embed_type
            )
        
        # Send email only if there are errors or alert conditions
        if self.config.email_enabled and (errors or alert_conditions):
            subject = f"Workflow Summary - {workflow_date} - {status}"
            await self._send_email(subject, summary)
    
    async def send_database_connection_failure_alert(self, retry_count: int,
                                                    error_message: str):
        """
        Send alert for database connection failures.
        
        Args:
            retry_count: Number of retry attempts made
            error_message: Error description
        """
        if not self.config.enabled:
            return
        
        subject = f"🔴 Database Connection Failure - {retry_count} retries"
        
        body = f"""
Database Connection Failure
===========================

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Retry Attempts: {retry_count}
Error: {error_message}

The workflow is unable to connect to the database after {retry_count} attempts.
Please check database availability and connection settings.
"""
        
        # Send via email
        if self.config.email_enabled:
            await self._send_email(subject, body)
        
        # Send via Slack
        if self.config.slack_enabled:
            await self._send_slack_message(subject, error_message, "danger")
        
        # Send via Discord
        if self.config.discord_enabled:
            await self._send_discord_message(subject, error_message, "error")
    
    async def send_zero_bets_consecutive_days_alert(self, consecutive_days: int):
        """
        Send alert when zero value bets identified for multiple consecutive days.
        
        This may indicate a model issue or data problem.
        
        Args:
            consecutive_days: Number of consecutive days with zero bets
        """
        if not self.config.enabled:
            return
        
        if consecutive_days < self.config.zero_bets_consecutive_days_threshold:
            return
        
        subject = f"⚠️ Zero Value Bets for {consecutive_days} Consecutive Days"
        
        body = f"""
Zero Value Bets Alert
====================

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Consecutive Days: {consecutive_days}

The workflow has identified zero value bets for {consecutive_days} consecutive days.
This may indicate:
- Model issue or misconfiguration
- Data quality problems
- Market conditions (very unlikely for this duration)

Please investigate the model and data pipeline.
"""
        
        # Send via email
        if self.config.email_enabled:
            await self._send_email(subject, body)
        
        # Send via Slack
        if self.config.slack_enabled:
            await self._send_slack_message(subject, body, "warning")
        
        # Send via Discord
        if self.config.discord_enabled:
            await self._send_discord_message(subject, body, "warning")
    
    async def _send_email(self, subject: str, body: str):
        """
        Send email notification.
        
        Args:
            subject: Email subject
            body: Email body
        """
        try:
            msg = MIMEMultipart()
            msg['From'] = self.config.smtp_from
            msg['To'] = ', '.join(self.config.email_recipients)
            msg['Subject'] = subject
            
            msg.attach(MIMEText(body, 'plain'))
            
            # Connect to SMTP server
            server = smtplib.SMTP(self.config.smtp_host, self.config.smtp_port)
            server.starttls()
            server.login(self.config.smtp_username, self.config.smtp_password)
            
            # Send email
            server.send_message(msg)
            server.quit()
            
            self.logger.info(f"Email alert sent to {len(self.config.email_recipients)} recipients")
            
        except Exception as e:
            self.logger.error(f"Failed to send email alert: {e}", exc_info=True)
    
    async def _send_slack_message(self, title: str, message: str, color: str = "good"):
        """
        Send message to Slack via webhook.
        
        Args:
            title: Message title
            message: Message content
            color: Message color (good, warning, danger)
        """
        try:
            payload = {
                "attachments": [
                    {
                        "color": color,
                        "title": title,
                        "text": message,
                        "footer": "Automated Daily Workflow",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.config.slack_webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status == 200:
                        self.logger.info("Slack alert sent successfully")
                    else:
                        self.logger.error(f"Failed to send Slack alert: {response.status}")
                        
        except Exception as e:
            self.logger.error(f"Failed to send Slack alert: {e}", exc_info=True)
    
    async def _send_discord_message(self, title: str, message: str, 
                                   embed_type: str = "info"):
        """
        Send message to Discord via webhook.
        
        Args:
            title: Message title
            message: Message content
            embed_type: Message type (success, warning, error, info)
        """
        try:
            # Map embed type to color
            color_map = {
                "success": 0x00FF00,  # Green
                "warning": 0xFFA500,  # Orange
                "error": 0xFF0000,    # Red
                "info": 0x0099FF      # Blue
            }
            
            payload = {
                "embeds": [
                    {
                        "title": title,
                        "description": message,
                        "color": color_map.get(embed_type, 0x0099FF),
                        "footer": {
                            "text": "Automated Daily Workflow"
                        },
                        "timestamp": datetime.now().isoformat()
                    }
                ]
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.config.discord_webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status in (200, 204):
                        self.logger.info("Discord alert sent successfully")
                    else:
                        self.logger.error(f"Failed to send Discord alert: {response.status}")
                        
        except Exception as e:
            self.logger.error(f"Failed to send Discord alert: {e}", exc_info=True)


def create_alert_manager_from_config(config: dict) -> AlertManager:
    """
    Create AlertManager from configuration dictionary.
    
    Args:
        config: Configuration dictionary
    
    Returns:
        AlertManager instance
    """
    alerts_config = config.get('alerts', {})
    
    alert_config = AlertConfig(
        enabled=alerts_config.get('enabled', False),
        
        # Email
        email_enabled=alerts_config.get('email', {}).get('enabled', False),
        email_recipients=alerts_config.get('email', {}).get('recipients', []),
        smtp_host=alerts_config.get('email', {}).get('smtp_host', 'smtp.gmail.com'),
        smtp_port=alerts_config.get('email', {}).get('smtp_port', 587),
        smtp_username=alerts_config.get('email', {}).get('smtp_username', ''),
        smtp_password=alerts_config.get('email', {}).get('smtp_password', ''),
        smtp_from=alerts_config.get('email', {}).get('smtp_from', ''),
        
        # Slack
        slack_enabled=alerts_config.get('slack', {}).get('enabled', False),
        slack_webhook_url=alerts_config.get('slack', {}).get('webhook_url', ''),
        
        # Discord
        discord_enabled=alerts_config.get('discord', {}).get('enabled', False),
        discord_webhook_url=alerts_config.get('discord', {}).get('webhook_url', ''),
        
        # Thresholds
        execution_time_threshold_minutes=alerts_config.get(
            'execution_time_threshold_minutes', 30
        ),
        zero_bets_consecutive_days_threshold=alerts_config.get(
            'zero_bets_consecutive_days_threshold', 3
        )
    )
    
    return AlertManager(alert_config)
