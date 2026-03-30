#!/usr/bin/env python3
"""
Test script for alerting system.

Run this script to test email, Slack, and Discord alerts.
"""

import asyncio
import sys
from datetime import date
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.workflow.alerting import create_alert_manager_from_config
import yaml


async def test_critical_error_alert(alert_manager):
    """Test critical error alert."""
    print("\n📧 Testing critical error alert...")
    await alert_manager.send_critical_error_alert(
        error_message="Test critical error - please ignore",
        error_details="This is a test of the critical error alerting system.\n"
                     "Stack trace would appear here in a real error."
    )
    print("✅ Critical error alert sent")


async def test_workflow_summary_alert(alert_manager):
    """Test workflow summary alert."""
    print("\n📊 Testing workflow summary alert...")
    await alert_manager.send_workflow_summary_alert(
        workflow_date=date.today(),
        matches_retrieved=50,
        matches_processed=48,
        value_bets_identified=12,
        errors=[
            "Match 123: Failed to fetch odds",
            "Match 456: Prediction generation failed"
        ],
        warnings=[
            "Match 789: No closing odds available",
            "Match 101: Rate limit hit, retried successfully"
        ],
        execution_time_seconds=320  # 5.3 minutes
    )
    print("✅ Workflow summary alert sent")


async def test_database_failure_alert(alert_manager):
    """Test database connection failure alert."""
    print("\n🔴 Testing database connection failure alert...")
    await alert_manager.send_database_connection_failure_alert(
        retry_count=3,
        error_message="Connection timeout after 30 seconds"
    )
    print("✅ Database failure alert sent")


async def test_zero_bets_alert(alert_manager):
    """Test zero bets consecutive days alert."""
    print("\n⚠️  Testing zero bets consecutive days alert...")
    await alert_manager.send_zero_bets_consecutive_days_alert(
        consecutive_days=5
    )
    print("✅ Zero bets alert sent")


async def main():
    """Main test function."""
    print("="*60)
    print("Alerting System Test")
    print("="*60)
    
    # Load configuration
    config_path = Path(__file__).parent.parent / "config" / "workflow_config.yaml"
    
    if not config_path.exists():
        print(f"❌ Configuration file not found: {config_path}")
        return
    
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    # Check if alerts are enabled
    if not config.get('alerts', {}).get('enabled', False):
        print("\n⚠️  Alerts are disabled in configuration!")
        print("To enable alerts, set 'alerts.enabled: true' in config/workflow_config.yaml")
        return
    
    # Create alert manager
    alert_manager = create_alert_manager_from_config(config)
    
    # Display configuration
    print("\n📋 Alert Configuration:")
    print(f"  Email enabled: {alert_manager.config.email_enabled}")
    if alert_manager.config.email_enabled:
        print(f"  Email recipients: {', '.join(alert_manager.config.email_recipients)}")
    print(f"  Slack enabled: {alert_manager.config.slack_enabled}")
    print(f"  Discord enabled: {alert_manager.config.discord_enabled}")
    
    if not any([
        alert_manager.config.email_enabled,
        alert_manager.config.slack_enabled,
        alert_manager.config.discord_enabled
    ]):
        print("\n⚠️  No alert channels are enabled!")
        print("Enable at least one channel (email, slack, or discord) in the configuration.")
        return
    
    # Ask user which tests to run
    print("\n" + "="*60)
    print("Select tests to run:")
    print("  1. Critical error alert")
    print("  2. Workflow summary alert")
    print("  3. Database connection failure alert")
    print("  4. Zero bets consecutive days alert")
    print("  5. All tests")
    print("  0. Exit")
    print("="*60)
    
    choice = input("\nEnter your choice (0-5): ").strip()
    
    try:
        if choice == "1":
            await test_critical_error_alert(alert_manager)
        elif choice == "2":
            await test_workflow_summary_alert(alert_manager)
        elif choice == "3":
            await test_database_failure_alert(alert_manager)
        elif choice == "4":
            await test_zero_bets_alert(alert_manager)
        elif choice == "5":
            await test_critical_error_alert(alert_manager)
            await asyncio.sleep(2)
            await test_workflow_summary_alert(alert_manager)
            await asyncio.sleep(2)
            await test_database_failure_alert(alert_manager)
            await asyncio.sleep(2)
            await test_zero_bets_alert(alert_manager)
        elif choice == "0":
            print("\n👋 Exiting...")
            return
        else:
            print("\n❌ Invalid choice")
            return
        
        print("\n" + "="*60)
        print("✅ Test completed successfully!")
        print("="*60)
        print("\nCheck your configured channels for the test alerts.")
        
    except Exception as e:
        print(f"\n❌ Error during test: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
