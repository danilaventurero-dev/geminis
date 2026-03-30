"""
Unit tests for TeamStatisticsService.
"""

import pytest
from datetime import datetime
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

from src.team_statistics_service import TeamStatisticsService
from src.prediction_models import TeamSeasonStatistics, TeamRecentForm


@pytest.fixture
def mock_db_manager():
    """Create a mock database manager."""
    return MagicMock()


@pytest.fixture
def service(mock_db_manager):
    """Create a TeamStatisticsService instance."""
    return TeamStatisticsService(mock_db_manager)


@pytest.mark.asyncio
async def test_get_season_statistics_with_matches(service, mock_db_manager):
    """Test season statistics calculation with valid matches."""
    team_name = "Team A"
    league_id = uuid4()
    reference_date = datetime(2024, 1, 1)
    
    # Mock home matches
    home_match = MagicMock()
    home_match.home_goals = 2
    home_match.away_goals = 1
    home_match.home_xg = 1.8
    home_match.away_xg = 0.9
    
    # Mock away matches
    away_match = MagicMock()
    away_match.away_goals = 1
    away_match.home_goals = 2
    away_match.away_xg = 1.2
    away_match.home_xg = 1.5
    
    # Mock database session
    mock_session = AsyncMock()
    mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
    
    # Mock query results
    home_result = MagicMock()
    home_result.scalars.return_value.all.return_value = [home_match]
    away_result = MagicMock()
    away_result.scalars.return_value.all.return_value = [away_match]
    
    mock_session.execute.side_effect = [home_result, away_result]
    
    # Execute
    stats = await service.get_season_statistics(team_name, league_id, reference_date)
    
    # Verify
    assert stats.team_name == team_name
    assert stats.league_id == league_id
    assert stats.avg_home_goals_scored == 2.0
    assert stats.avg_home_goals_conceded == 1.0
    assert stats.avg_home_xg == 1.8
    assert stats.avg_home_xga == 0.9
    assert stats.home_matches_count == 1
    assert stats.avg_away_goals_scored == 1.0
    assert stats.avg_away_goals_conceded == 2.0
    assert stats.avg_away_xg == 1.2
    assert stats.avg_away_xga == 1.5
    assert stats.away_matches_count == 1


@pytest.mark.asyncio
async def test_get_season_statistics_no_matches(service, mock_db_manager):
    """Test season statistics with no matches returns null values."""
    team_name = "New Team"
    league_id = uuid4()
    reference_date = datetime(2024, 1, 1)
    
    # Mock database session
    mock_session = AsyncMock()
    mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
    
    # Mock empty query results
    empty_result = MagicMock()
    empty_result.scalars.return_value.all.return_value = []
    mock_session.execute.side_effect = [empty_result, empty_result]
    
    # Execute
    stats = await service.get_season_statistics(team_name, league_id, reference_date)
    
    # Verify all stats are None
    assert stats.avg_home_goals_scored is None
    assert stats.avg_home_xg is None
    assert stats.home_matches_count == 0
    assert stats.away_matches_count == 0


@pytest.mark.asyncio
async def test_get_recent_form_with_5_matches(service, mock_db_manager):
    """Test recent form calculation with exactly 5 matches."""
    team_name = "Team A"
    league_id = uuid4()
    reference_date = datetime(2024, 1, 1)
    
    # Mock 5 matches (3 home, 2 away)
    matches = []
    for i in range(3):
        match = MagicMock()
        match.home_team = team_name
        match.home_goals = 2
        match.away_goals = 1
        match.home_xg = 1.5
        match.away_xg = 1.0
        matches.append(match)
    
    for i in range(2):
        match = MagicMock()
        match.away_team = team_name
        match.away_goals = 1
        match.home_goals = 1
        match.away_xg = 1.2
        match.home_xg = 1.1
        matches.append(match)
    
    # Mock database session
    mock_session = AsyncMock()
    mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
    
    result = MagicMock()
    result.scalars.return_value.all.return_value = matches
    mock_session.execute.return_value = result
    
    # Execute
    form = await service.get_recent_form(team_name, league_id, reference_date)
    
    # Verify
    assert form.team_name == team_name
    assert form.matches_count == 5
    # (3*2 + 2*1) / 5 = 1.6
    assert form.last5_goals_scored == 1.6
    # (3*1 + 2*1) / 5 = 1.0
    assert form.last5_goals_conceded == 1.0


@pytest.mark.asyncio
async def test_get_recent_form_with_less_than_5_matches(service, mock_db_manager):
    """Test recent form with fewer than 5 matches."""
    team_name = "New Team"
    league_id = uuid4()
    reference_date = datetime(2024, 1, 1)
    
    # Mock 2 matches
    matches = []
    for i in range(2):
        match = MagicMock()
        match.home_team = team_name
        match.home_goals = 2
        match.away_goals = 1
        match.home_xg = 1.5
        match.away_xg = 1.0
        matches.append(match)
    
    # Mock database session
    mock_session = AsyncMock()
    mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
    
    result = MagicMock()
    result.scalars.return_value.all.return_value = matches
    mock_session.execute.return_value = result
    
    # Execute
    form = await service.get_recent_form(team_name, league_id, reference_date)
    
    # Verify uses all available matches
    assert form.matches_count == 2
    assert form.last5_goals_scored == 2.0


@pytest.mark.asyncio
async def test_get_recent_form_no_matches(service, mock_db_manager):
    """Test recent form with no matches returns null values."""
    team_name = "Brand New Team"
    league_id = uuid4()
    reference_date = datetime(2024, 1, 1)
    
    # Mock database session
    mock_session = AsyncMock()
    mock_db_manager._get_session.return_value.__aenter__.return_value = mock_session
    
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    mock_session.execute.return_value = result
    
    # Execute
    form = await service.get_recent_form(team_name, league_id, reference_date)
    
    # Verify
    assert form.matches_count == 0
    assert form.last5_goals_scored is None
    assert form.last5_xg is None
