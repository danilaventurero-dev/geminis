"""
Unit tests for workflow scheduler.

Tests locking mechanism, scheduling logic, and component integration.
"""

import asyncio
import os
import pytest
from datetime import datetime, time, timedelta
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from uuid import uuid4

from src.workflow.scheduler import WorkflowScheduler
from src.workflow.workflow_orchestrator import WorkflowOrchestrator
from src.workflow.models import WorkflowSummary


@pytest.fixture
def mock_orchestrator():
    """Create mock workflow orchestrator."""
    orchestrator = Mock(spec=WorkflowOrchestrator)
    orchestrator.run_daily_workflow = AsyncMock(return_value=WorkflowSummary(
        workflow_date=datetime.now().date(),
        matches_retrieved=10,
        matches_processed=10,
        odds_fetched=20,
        predictions_generated=20,
        value_bets_identified=5,
        errors=[],
        warnings=[]
    ))
    orchestrator.run_closing_odds_collection = AsyncMock(return_value=True)
    orchestrator.run_result_tracking = AsyncMock(return_value=True)
    return orchestrator


@pytest.fixture
def mock_db_manager():
    """Create mock database manager."""
    db_manager = Mock()
    db_manager._get_session = AsyncMock()
    return db_manager


@pytest.fixture
def test_config():
    """Create test configuration."""
    return {
        'schedule': {
            'daily_workflow_time': '09:00',
            'closing_odds_minutes_before': 15,
            'result_check_hours_after': 3
        }
    }


@pytest.fixture
def scheduler(mock_orchestrator, mock_db_manager, test_config):
    """Create scheduler instance for testing."""
    return WorkflowScheduler(
        orchestrator=mock_orchestrator,
        db_manager=mock_db_manager,
        config=test_config
    )


class TestWorkflowScheduler:
    """Test suite for WorkflowScheduler."""
    
    def test_parse_time(self, scheduler):
        """Test time string parsing."""
        # Valid time strings
        assert scheduler._parse_time('09:00') == time(9, 0)
        assert scheduler._parse_time('23:59') == time(23, 59)
        assert scheduler._parse_time('00:00') == time(0, 0)
        
        # Test configured time
        assert scheduler.daily_workflow_time == time(9, 0)
    
    def test_scheduler_initialization(self, scheduler, test_config):
        """Test scheduler initializes with correct configuration."""
        assert scheduler.daily_workflow_time == time(9, 0)
        assert scheduler.closing_odds_minutes_before == 15
        assert scheduler.result_check_hours_after == 3
        assert scheduler.lock_file_path == Path('logs/workflow.lock')
    
    def test_acquire_lock_success(self, scheduler):
        """Test successful lock acquisition."""
        # Clean up any existing lock
        if scheduler.lock_file_path.exists():
            scheduler.lock_file_path.unlink()
        
        # Acquire lock
        assert scheduler.acquire_lock() is True
        assert scheduler.lock_file is not None
        
        # Verify lock file exists
        assert scheduler.lock_file_path.exists()
        
        # Clean up
        scheduler.release_lock()
    
    def test_acquire_lock_already_locked(self, scheduler):
        """Test lock acquisition fails when already locked."""
        # Clean up any existing lock
        if scheduler.lock_file_path.exists():
            scheduler.lock_file_path.unlink()
        
        # First instance acquires lock
        assert scheduler.acquire_lock() is True
        
        # Create second scheduler instance
        scheduler2 = WorkflowScheduler(
            orchestrator=scheduler.orchestrator,
            db_manager=scheduler.db,
            config=scheduler.config
        )
        
        # Second instance should fail to acquire lock
        assert scheduler2.acquire_lock() is False
        
        # Clean up
        scheduler.release_lock()
    
    def test_release_lock(self, scheduler):
        """Test lock release."""
        # Clean up any existing lock
        if scheduler.lock_file_path.exists():
            scheduler.lock_file_path.unlink()
        
        # Acquire and release lock
        scheduler.acquire_lock()
        scheduler.release_lock()
        
        # Lock file should still exist but be unlocked
        assert scheduler.lock_file is None
    
    def test_context_manager(self, scheduler):
        """Test scheduler as context manager."""
        # Clean up any existing lock
        if scheduler.lock_file_path.exists():
            scheduler.lock_file_path.unlink()
        
        # Use as context manager
        with scheduler:
            assert scheduler.lock_file is not None
        
        # Lock should be released after context
        assert scheduler.lock_file is None
    
    @pytest.mark.asyncio
    async def test_run_daily_workflow_scheduled(self, scheduler, mock_orchestrator):
        """Test scheduled daily workflow execution."""
        # Clean up any existing lock
        if scheduler.lock_file_path.exists():
            scheduler.lock_file_path.unlink()
        
        # Run scheduled workflow
        await scheduler.run_daily_workflow_scheduled()
        
        # Verify orchestrator was called
        mock_orchestrator.run_daily_workflow.assert_called_once()
        
        # Verify lock was released
        assert scheduler.lock_file is None
    
    @pytest.mark.asyncio
    async def test_run_daily_workflow_with_existing_lock(self, scheduler, mock_orchestrator):
        """Test scheduled workflow skips when lock is held."""
        # Clean up any existing lock
        if scheduler.lock_file_path.exists():
            scheduler.lock_file_path.unlink()
        
        # Acquire lock manually
        scheduler.acquire_lock()
        
        # Create second scheduler
        scheduler2 = WorkflowScheduler(
            orchestrator=mock_orchestrator,
            db_manager=scheduler.db,
            config=scheduler.config
        )
        
        # Try to run workflow (should skip)
        await scheduler2.run_daily_workflow_scheduled()
        
        # Verify orchestrator was NOT called by second scheduler
        # (it was called 0 times because lock was held)
        assert mock_orchestrator.run_daily_workflow.call_count == 0
        
        # Clean up
        scheduler.release_lock()
    
    @pytest.mark.asyncio
    async def test_get_matches_starting_soon(self, scheduler, mock_db_manager):
        """Test retrieval of matches starting soon."""
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchall.return_value = [
            (uuid4(), 'Team A', 'Team B'),
            (uuid4(), 'Team C', 'Team D')
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Get matches
        matches = await scheduler._get_matches_starting_soon()
        
        # Verify results
        assert len(matches) == 2
        assert matches[0][1] == 'Team A'
        assert matches[1][1] == 'Team C'
    
    @pytest.mark.asyncio
    async def test_get_recently_completed_matches(self, scheduler, mock_db_manager):
        """Test retrieval of recently completed matches."""
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchall.return_value = [
            (uuid4(), 'Team A', 'Team B'),
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Get matches
        matches = await scheduler._get_recently_completed_matches()
        
        # Verify results
        assert len(matches) == 1
        assert matches[0][1] == 'Team A'
    
    @pytest.mark.asyncio
    async def test_run_closing_odds_collection_scheduled(self, scheduler, mock_orchestrator, mock_db_manager):
        """Test scheduled closing odds collection."""
        # Mock database to return matches starting soon
        mock_session = AsyncMock()
        mock_result = Mock()
        match_id = uuid4()
        mock_result.fetchall.return_value = [
            (match_id, 'Team A', 'Team B')
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Run closing odds collection
        await scheduler.run_closing_odds_collection_scheduled()
        
        # Verify orchestrator was called for the match
        mock_orchestrator.run_closing_odds_collection.assert_called_once_with(match_id)
    
    @pytest.mark.asyncio
    async def test_run_result_tracking_scheduled(self, scheduler, mock_orchestrator, mock_db_manager):
        """Test scheduled result tracking."""
        # Mock database to return completed matches
        mock_session = AsyncMock()
        mock_result = Mock()
        match_id = uuid4()
        mock_result.fetchall.return_value = [
            (match_id, 'Team A', 'Team B')
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Run result tracking
        await scheduler.run_result_tracking_scheduled()
        
        # Verify orchestrator was called for the match
        mock_orchestrator.run_result_tracking.assert_called_once_with(match_id)
    
    @pytest.mark.asyncio
    async def test_run_closing_odds_with_no_matches(self, scheduler, mock_orchestrator, mock_db_manager):
        """Test closing odds collection when no matches are starting soon."""
        # Mock database to return no matches
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchall.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Run closing odds collection
        await scheduler.run_closing_odds_collection_scheduled()
        
        # Verify orchestrator was NOT called
        mock_orchestrator.run_closing_odds_collection.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_run_result_tracking_with_no_matches(self, scheduler, mock_orchestrator, mock_db_manager):
        """Test result tracking when no matches are completed."""
        # Mock database to return no matches
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchall.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Run result tracking
        await scheduler.run_result_tracking_scheduled()
        
        # Verify orchestrator was NOT called
        mock_orchestrator.run_result_tracking.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_error_handling_in_closing_odds(self, scheduler, mock_orchestrator, mock_db_manager):
        """Test error handling in closing odds collection."""
        # Mock database to return a match
        mock_session = AsyncMock()
        mock_result = Mock()
        match_id = uuid4()
        mock_result.fetchall.return_value = [
            (match_id, 'Team A', 'Team B')
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Make orchestrator raise exception
        mock_orchestrator.run_closing_odds_collection.side_effect = Exception("Test error")
        
        # Run closing odds collection (should not raise)
        await scheduler.run_closing_odds_collection_scheduled()
        
        # Verify orchestrator was called despite error
        mock_orchestrator.run_closing_odds_collection.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_error_handling_in_result_tracking(self, scheduler, mock_orchestrator, mock_db_manager):
        """Test error handling in result tracking."""
        # Mock database to return a match
        mock_session = AsyncMock()
        mock_result = Mock()
        match_id = uuid4()
        mock_result.fetchall.return_value = [
            (match_id, 'Team A', 'Team B')
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Make orchestrator raise exception
        mock_orchestrator.run_result_tracking.side_effect = Exception("Test error")
        
        # Run result tracking (should not raise)
        await scheduler.run_result_tracking_scheduled()
        
        # Verify orchestrator was called despite error
        mock_orchestrator.run_result_tracking.assert_called_once()


class TestSchedulerConfiguration:
    """Test scheduler configuration parsing."""
    
    def test_default_configuration(self, mock_orchestrator, mock_db_manager):
        """Test scheduler with default configuration."""
        config = {}
        scheduler = WorkflowScheduler(mock_orchestrator, mock_db_manager, config)
        
        # Should use defaults
        assert scheduler.daily_workflow_time == time(9, 0)
        assert scheduler.closing_odds_minutes_before == 15
        assert scheduler.result_check_hours_after == 3
    
    def test_custom_configuration(self, mock_orchestrator, mock_db_manager):
        """Test scheduler with custom configuration."""
        config = {
            'schedule': {
                'daily_workflow_time': '14:30',
                'closing_odds_minutes_before': 20,
                'result_check_hours_after': 5
            }
        }
        scheduler = WorkflowScheduler(mock_orchestrator, mock_db_manager, config)
        
        # Should use custom values
        assert scheduler.daily_workflow_time == time(14, 30)
        assert scheduler.closing_odds_minutes_before == 20
        assert scheduler.result_check_hours_after == 5
