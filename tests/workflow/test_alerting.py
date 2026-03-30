"""
Tests for alerting system.

Tests email notifications, webhook integrations, and alert triggers.
"""

import pytest
from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from src.workflow.alerting import AlertManager, AlertConfig


@pytest.fixture
def alert_config():
    """Create test alert configuration."""
    return AlertConfig(
        enabled=True,
        email_enabled=True,
        email_recipients=["test@example.com"],
        smtp_host="smtp.test.com",
        smtp_port=587,
        smtp_username="test_user",
        smtp_password="test_pass",
        smtp_from="alerts@example.com",
        slack_enabled=True,
        slack_webhook_url="https://hooks.slack.com/test",
        discord_enabled=True,
        discord_webhook_url="https://discord.com/api/webhooks/test",
        execution_time_threshold_minutes=30,
        zero_bets_consecutive_days_threshold=3
    )


@pytest.fixture
def alert_manager(alert_config):
    """Create alert manager instance."""
    return AlertManager(alert_config)


@pytest.mark.asyncio
async def test_critical_error_alert_sends_email(alert_manager):
    """Test that critical error alerts send email notifications."""
    with patch('smtplib.SMTP') as mock_smtp:
        mock_server = MagicMock()
        mock_smtp.return_value = mock_server
        
        await alert_manager.send_critical_error_alert(
            error_message="Database connection failed",
            error_details="Connection timeout after 30s"
        )
        
        # Verify SMTP connection was made
        mock_smtp.assert_called_once_with("smtp.test.com", 587)
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("test_user", "test_pass")
        mock_server.send_message.assert_called_once()
        mock_server.quit.assert_called_once()


@pytest.mark.asyncio
async def test_critical_error_alert_sends_slack(alert_manager):
    """Test that critical error alerts send Slack notifications."""
    with patch('aiohttp.ClientSession') as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_post = AsyncMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.post = mock_post
        
        await alert_manager.send_critical_error_alert(
            error_message="Database connection failed"
        )
        
        # Verify Slack webhook was called
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[0][0] == "https://hooks.slack.com/test"
        assert "attachments" in call_args[1]["json"]


@pytest.mark.asyncio
async def test_workflow_summary_alert_with_errors(alert_manager):
    """Test workflow summary alert when errors occur."""
    with patch('aiohttp.ClientSession') as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_post = AsyncMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.post = mock_post
        
        await alert_manager.send_workflow_summary_alert(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=50,
            matches_processed=48,
            value_bets_identified=12,
            errors=["Match 123: Failed to fetch odds", "Match 456: Prediction error"],
            warnings=["Match 789: No closing odds"],
            execution_time_seconds=300
        )
        
        # Verify Slack webhook was called
        assert mock_post.call_count >= 1


@pytest.mark.asyncio
async def test_workflow_summary_alert_execution_time_threshold(alert_manager):
    """Test alert when execution time exceeds threshold."""
    with patch('aiohttp.ClientSession') as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_post = AsyncMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.post = mock_post
        
        # Execution time: 35 minutes (exceeds 30 minute threshold)
        await alert_manager.send_workflow_summary_alert(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=50,
            matches_processed=50,
            value_bets_identified=12,
            errors=[],
            warnings=[],
            execution_time_seconds=2100  # 35 minutes
        )
        
        # Verify alert was sent
        assert mock_post.call_count >= 1


@pytest.mark.asyncio
async def test_workflow_summary_alert_zero_bets(alert_manager):
    """Test alert when zero value bets identified."""
    with patch('aiohttp.ClientSession') as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_post = AsyncMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.post = mock_post
        
        await alert_manager.send_workflow_summary_alert(
            workflow_date=date(2024, 1, 15),
            matches_retrieved=50,
            matches_processed=50,
            value_bets_identified=0,  # Zero bets
            errors=[],
            warnings=[],
            execution_time_seconds=300
        )
        
        # Verify alert was sent
        assert mock_post.call_count >= 1


@pytest.mark.asyncio
async def test_database_connection_failure_alert(alert_manager):
    """Test database connection failure alert."""
    with patch('smtplib.SMTP') as mock_smtp:
        mock_server = MagicMock()
        mock_smtp.return_value = mock_server
        
        await alert_manager.send_database_connection_failure_alert(
            retry_count=3,
            error_message="Connection timeout"
        )
        
        # Verify email was sent
        mock_server.send_message.assert_called_once()


@pytest.mark.asyncio
async def test_zero_bets_consecutive_days_alert(alert_manager):
    """Test alert for consecutive days with zero bets."""
    with patch('smtplib.SMTP') as mock_smtp:
        mock_server = MagicMock()
        mock_smtp.return_value = mock_server
        
        await alert_manager.send_zero_bets_consecutive_days_alert(
            consecutive_days=5
        )
        
        # Verify email was sent
        mock_server.send_message.assert_called_once()


@pytest.mark.asyncio
async def test_zero_bets_alert_below_threshold(alert_manager):
    """Test that alert is not sent when below threshold."""
    with patch('smtplib.SMTP') as mock_smtp:
        mock_server = MagicMock()
        mock_smtp.return_value = mock_server
        
        # Only 2 days (below threshold of 3)
        await alert_manager.send_zero_bets_consecutive_days_alert(
            consecutive_days=2
        )
        
        # Verify no email was sent
        mock_server.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_alerts_disabled(alert_config):
    """Test that alerts are not sent when disabled."""
    alert_config.enabled = False
    alert_manager = AlertManager(alert_config)
    
    with patch('smtplib.SMTP') as mock_smtp:
        mock_server = MagicMock()
        mock_smtp.return_value = mock_server
        
        await alert_manager.send_critical_error_alert(
            error_message="Test error"
        )
        
        # Verify no email was sent
        mock_smtp.assert_not_called()


@pytest.mark.asyncio
async def test_discord_webhook_format(alert_manager):
    """Test Discord webhook message format."""
    with patch('aiohttp.ClientSession') as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 204
        mock_post = AsyncMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.post = mock_post
        
        await alert_manager._send_discord_message(
            title="Test Alert",
            message="Test message",
            embed_type="error"
        )
        
        # Verify Discord webhook was called with correct format
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[0][0] == "https://discord.com/api/webhooks/test"
        payload = call_args[1]["json"]
        assert "embeds" in payload
        assert payload["embeds"][0]["title"] == "Test Alert"
        assert payload["embeds"][0]["color"] == 0xFF0000  # Red for error


@pytest.mark.asyncio
async def test_slack_webhook_format(alert_manager):
    """Test Slack webhook message format."""
    with patch('aiohttp.ClientSession') as mock_session:
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_post = AsyncMock(return_value=mock_response)
        mock_session.return_value.__aenter__.return_value.post = mock_post
        
        await alert_manager._send_slack_message(
            title="Test Alert",
            message="Test message",
            color="danger"
        )
        
        # Verify Slack webhook was called with correct format
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[0][0] == "https://hooks.slack.com/test"
        payload = call_args[1]["json"]
        assert "attachments" in payload
        assert payload["attachments"][0]["title"] == "Test Alert"
        assert payload["attachments"][0]["color"] == "danger"


def test_alert_config_from_dict():
    """Test creating AlertConfig from configuration dictionary."""
    from src.workflow.alerting import create_alert_manager_from_config
    
    config = {
        'alerts': {
            'enabled': True,
            'email': {
                'enabled': True,
                'recipients': ['test@example.com'],
                'smtp_host': 'smtp.test.com',
                'smtp_port': 587,
                'smtp_username': 'user',
                'smtp_password': 'pass',
                'smtp_from': 'from@example.com'
            },
            'slack': {
                'enabled': True,
                'webhook_url': 'https://slack.test'
            },
            'discord': {
                'enabled': True,
                'webhook_url': 'https://discord.test'
            },
            'execution_time_threshold_minutes': 45,
            'zero_bets_consecutive_days_threshold': 5
        }
    }
    
    alert_manager = create_alert_manager_from_config(config)
    
    assert alert_manager.config.enabled is True
    assert alert_manager.config.email_enabled is True
    assert alert_manager.config.email_recipients == ['test@example.com']
    assert alert_manager.config.slack_enabled is True
    assert alert_manager.config.discord_enabled is True
    assert alert_manager.config.execution_time_threshold_minutes == 45
    assert alert_manager.config.zero_bets_consecutive_days_threshold == 5
