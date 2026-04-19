import pytest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from src.presentation.api.league_api import (
    LeagueService, 
    APIFootballLeaguePort, 
    DatabaseLeagueRepository, 
    AvailableLeague
)

@pytest.fixture
def mock_api_port():
    port = Mock(spec=APIFootballLeaguePort)
    port.get_leagues_by_country = AsyncMock()
    return port

@pytest.fixture
def mock_db_repo():
    repo = Mock(spec=DatabaseLeagueRepository)
    repo.get_all_league_ids = AsyncMock()
    # Add mock for the db manager and session
    mock_db = Mock()
    mock_session = AsyncMock()
    mock_db._get_session = Mock(return_value=AsyncMock(
        __aenter__=AsyncMock(return_value=mock_session),
        __aexit__=AsyncMock()
    ))
    repo.db = mock_db
    repo.session_mock = mock_session # Store for easy access in tests
    return repo

@pytest.fixture
def league_service(mock_api_port, mock_db_repo):
    return LeagueService(
        league_port=mock_api_port,
        league_repo=mock_db_repo
    )

@pytest.mark.asyncio
async def test_get_leagues_by_country_db_first_success(league_service, mock_api_port, mock_db_repo):
    """
    Test that the system prioritizes DB results and 
    only calls API if required.
    """
    # Arrange
    country = "Spain"
    
    # Mock DB result
    # Note: we use a mock for the result object’s fetchall method
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        (123, "La Liga", "Spain", 2026, "League", 1)
    ]
    mock_db_repo.session_mock.execute.return_value = mock_result
    
    # Mock API response if it were called
    mock_api_port.get_leagues_by_country.return_value = [
        {"external_id": 789, "name": "Segunda", "country": "Spain", "season": 2026, "league_type": "League"},
    ]

    # Act
    results = await league_service.get_leagues_by_country(country)

    # Assert
    assert len(results) == 1
    assert results[0].external_id == 123
    assert results[0].exists_in_db is True
    # API should NOT be called if DB results are found
    mock_api_port.get_leagues_by_country.assert_not_called()

@pytest.mark.asyncio
async def test_get_leagues_by_country_empty_api_and_db(league_service, mock_api_port, mock_db_repo):
    """Test empty state when neither API nor DB has leagues for the country."""
    # Arrange
    country = "Atlantida"
    mock_db_repo.session_mock.execute.return_value.fetchall = AsyncMock(return_value=[])
    mock_api_port.get_leagues_by_country.return_value = []

    # Act
    results = await league_service.get_leagues_by_country(country)

    # Assert
    assert results == []
