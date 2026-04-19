import pytest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from src.presentation.api.league_api import (
    LeagueService, 
    APIFootballLeaguePort, 
    DatabaseLeagueRepository,
    LeagueStatusResponse
)

@pytest.fixture
def mock_api_port():
    port = Mock(spec=APIFootballLeaguePort)
    return port

@pytest.fixture
def mock_db_repo():
    repo = Mock(spec=DatabaseLeagueRepository)
    # Setup mock for the db session
    mock_db = Mock()
    mock_session = AsyncMock()
    mock_db._get_session = Mock(return_value=AsyncMock(
        __aenter__=AsyncMock(return_value=mock_session),
        __aexit__=AsyncMock()
    ))
    repo.db = mock_db
    repo.session_mock = mock_session
    return repo

@pytest.fixture
def league_service(mock_api_port, mock_db_repo):
    return LeagueService(
        league_port=mock_api_port,
        league_repo=mock_db_repo
    )

@pytest.mark.asyncio
async def test_get_synchronized_leagues_success(league_service, mock_api_port, mock_db_repo):
    """Test that get_synchronized_leagues returns data from DB and does not call API."""
    # Arrange
    mock_league_id = uuid4()
    # Mocking the query result: id, ext_id, name, country, season, type, comp, team, imp, total, finished, active
    mock_row = (mock_league_id, 123, "Test League", "Spain", 2026, "League", "Comp", "Team", "High", 100, 50, True)
    
    mock_result = Mock()
    mock_result.fetchall.return_value = [mock_row]
    mock_db_repo.session_mock.execute.return_value = mock_result

    # Act
    results = await league_service.get_synchronized_leagues()

    # Assert
    assert len(results) == 1
    assert results[0].league_id == str(mock_league_id)
    assert results[0].name == "Test League"
    assert results[0].status_label == "Sincronizada"
    # Critical Check: API Port must not be called
    mock_api_port.get_leagues_by_country.assert_not_called()

@pytest.mark.asyncio
async def test_get_synchronized_leagues_empty(league_service, mock_api_port, mock_db_repo):
    """Test that it returns an empty list when no leagues are in DB."""
    # Arrange
    mock_result = Mock()
    mock_result.fetchall.return_value = []
    mock_db_repo.session_mock.execute.return_value = mock_result

    # Act
    results = await league_service.get_synchronized_leagues()

    # Assert
    assert results == []
    mock_api_port.get_leagues_by_country.assert_not_called()
