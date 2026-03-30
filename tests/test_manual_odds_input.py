"""
Unit tests for manual odds input interface.

Tests validation, data storage, and CLI functionality.
"""

import pytest
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch
from uuid import uuid4, UUID

from src.workflow.manual_odds_input import ManualOddsInput


@pytest.fixture
def mock_db_manager():
    """Create mock database manager."""
    db_manager = Mock()
    db_manager._get_session = AsyncMock()
    return db_manager


@pytest.fixture
def manual_input(mock_db_manager):
    """Create manual odds input instance."""
    return ManualOddsInput(mock_db_manager)


class TestManualOddsInput:
    """Test suite for ManualOddsInput."""
    
    def test_validate_odds_input_valid(self, manual_input):
        """Test validation with valid inputs."""
        match_id = uuid4()
        
        # Valid inputs
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        ) is True
        
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=3.5,
            over_odds=2.50,
            under_odds=1.60,
            odds_type='closing'
        ) is True
    
    def test_validate_odds_input_invalid_match_id(self, manual_input):
        """Test validation with invalid match_id."""
        # String instead of UUID
        assert manual_input._validate_odds_input(
            match_id="not-a-uuid",
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        ) is False
    
    def test_validate_odds_input_invalid_goal_line(self, manual_input):
        """Test validation with invalid goal_line."""
        match_id = uuid4()
        
        # Negative goal line
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=-1.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        ) is False
        
        # String goal line
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line="2.5",
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        ) is False
    
    def test_validate_odds_input_invalid_odds(self, manual_input):
        """Test validation with invalid odds."""
        match_id = uuid4()
        
        # Odds too low (< 1.01)
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=0.85,
            under_odds=2.05,
            odds_type='opening'
        ) is False
        
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=1.00,
            odds_type='opening'
        ) is False
        
        # Negative odds
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=-1.85,
            under_odds=2.05,
            odds_type='opening'
        ) is False
    
    def test_validate_odds_input_invalid_odds_type(self, manual_input):
        """Test validation with invalid odds_type."""
        match_id = uuid4()
        
        # Invalid odds type
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='invalid'
        ) is False
        
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='live'
        ) is False
    
    @pytest.mark.asyncio
    async def test_add_odds_success(self, manual_input, mock_db_manager):
        """Test successful odds addition."""
        match_id = uuid4()
        
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchone.return_value = (match_id,)  # Match exists
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Add odds
        success = await manual_input.add_odds(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening',
            bookmaker='manual'
        )
        
        # Verify success
        assert success is True
        mock_session.execute.assert_called()
        mock_session.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_add_odds_match_not_found(self, manual_input, mock_db_manager):
        """Test odds addition when match doesn't exist."""
        match_id = uuid4()
        
        # Mock database session - match not found
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchone.return_value = None  # Match doesn't exist
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Add odds
        success = await manual_input.add_odds(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        )
        
        # Verify failure
        assert success is False
    
    @pytest.mark.asyncio
    async def test_add_odds_invalid_input(self, manual_input, mock_db_manager):
        """Test odds addition with invalid input."""
        match_id = uuid4()
        
        # Add odds with invalid goal line
        success = await manual_input.add_odds(
            match_id=match_id,
            goal_line=-2.5,  # Invalid
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        )
        
        # Verify failure (validation should fail before DB access)
        assert success is False
    
    @pytest.mark.asyncio
    async def test_add_odds_batch_success(self, manual_input, mock_db_manager):
        """Test batch odds addition."""
        match_id = uuid4()
        
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchone.return_value = (match_id,)  # Match exists
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Batch odds data
        odds_list = [
            {
                'goal_line': 2.5,
                'over_odds': 1.85,
                'under_odds': 2.05,
                'odds_type': 'opening'
            },
            {
                'goal_line': 3.5,
                'over_odds': 2.50,
                'under_odds': 1.60,
                'odds_type': 'opening'
            }
        ]
        
        # Add batch
        success_count = await manual_input.add_odds_batch(match_id, odds_list)
        
        # Verify all succeeded
        assert success_count == 2
    
    @pytest.mark.asyncio
    async def test_add_odds_batch_partial_success(self, manual_input, mock_db_manager):
        """Test batch odds addition with some failures."""
        match_id = uuid4()
        
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchone.return_value = (match_id,)  # Match exists
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Batch odds data with one invalid entry
        odds_list = [
            {
                'goal_line': 2.5,
                'over_odds': 1.85,
                'under_odds': 2.05,
                'odds_type': 'opening'
            },
            {
                'goal_line': -3.5,  # Invalid
                'over_odds': 2.50,
                'under_odds': 1.60,
                'odds_type': 'opening'
            }
        ]
        
        # Add batch
        success_count = await manual_input.add_odds_batch(match_id, odds_list)
        
        # Verify only valid entry succeeded
        assert success_count == 1
    
    @pytest.mark.asyncio
    async def test_get_matches_missing_odds(self, manual_input, mock_db_manager):
        """Test retrieval of matches missing odds."""
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        match_id1 = uuid4()
        match_id2 = uuid4()
        mock_result.fetchall.return_value = [
            (match_id1, 'Team A', 'Team B', datetime.now(), 'La Liga'),
            (match_id2, 'Team C', 'Team D', datetime.now(), 'Premier League')
        ]
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Get matches
        matches = await manual_input.get_matches_missing_odds()
        
        # Verify results
        assert len(matches) == 2
        assert matches[0]['match_id'] == match_id1
        assert matches[0]['home_team'] == 'Team A'
        assert matches[1]['match_id'] == match_id2
        assert matches[1]['home_team'] == 'Team C'
    
    @pytest.mark.asyncio
    async def test_get_matches_missing_odds_empty(self, manual_input, mock_db_manager):
        """Test retrieval when no matches are missing odds."""
        # Mock database session - no matches
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchall.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Get matches
        matches = await manual_input.get_matches_missing_odds()
        
        # Verify empty result
        assert len(matches) == 0
    
    @pytest.mark.asyncio
    async def test_get_matches_missing_odds_with_date(self, manual_input, mock_db_manager):
        """Test retrieval of matches missing odds for specific date."""
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchall.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Get matches for specific date
        test_date = datetime(2024, 1, 15)
        matches = await manual_input.get_matches_missing_odds(date=test_date)
        
        # Verify query was called with correct date
        mock_session.execute.assert_called_once()
        call_args = mock_session.execute.call_args
        assert call_args[0][1]['date'] == test_date.date()


class TestManualOddsInputEdgeCases:
    """Test edge cases for manual odds input."""
    
    @pytest.mark.asyncio
    async def test_add_odds_with_extreme_values(self, manual_input, mock_db_manager):
        """Test odds addition with extreme but valid values."""
        match_id = uuid4()
        
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchone.return_value = (match_id,)
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Very high odds (but valid)
        success = await manual_input.add_odds(
            match_id=match_id,
            goal_line=5.5,
            over_odds=50.0,
            under_odds=1.01,
            odds_type='opening'
        )
        
        assert success is True
    
    @pytest.mark.asyncio
    async def test_add_odds_updates_existing(self, manual_input, mock_db_manager):
        """Test that adding odds updates existing entry (ON CONFLICT)."""
        match_id = uuid4()
        
        # Mock database session
        mock_session = AsyncMock()
        mock_result = Mock()
        mock_result.fetchone.return_value = (match_id,)
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()
        mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
        
        # Add odds twice (should update, not fail)
        success1 = await manual_input.add_odds(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        )
        
        success2 = await manual_input.add_odds(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.90,  # Updated odds
            under_odds=2.00,
            odds_type='opening'
        )
        
        assert success1 is True
        assert success2 is True
    
    def test_validate_odds_input_boundary_values(self, manual_input):
        """Test validation with boundary values."""
        match_id = uuid4()
        
        # Minimum valid odds (1.01)
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.01,
            under_odds=1.01,
            odds_type='opening'
        ) is True
        
        # Just below minimum (1.00)
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=2.5,
            over_odds=1.00,
            under_odds=2.05,
            odds_type='opening'
        ) is False
        
        # Zero goal line (valid)
        assert manual_input._validate_odds_input(
            match_id=match_id,
            goal_line=0.5,
            over_odds=1.85,
            under_odds=2.05,
            odds_type='opening'
        ) is True
