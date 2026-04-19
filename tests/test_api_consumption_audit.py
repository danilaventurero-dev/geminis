import pytest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from src.presentation.api.league_api import (
    LeagueService, 
    APIFootballLeaguePort, 
    DatabaseLeagueRepository
)

@pytest.fixture
def mock_api_port():
    port = Mock(spec=APIFootballLeaguePort)
    port.get_leagues_by_country = AsyncMock()
    port.get_available_leagues = AsyncMock()
    return port

@pytest.fixture
def mock_db_repo():
    repo = Mock(spec=DatabaseLeagueRepository)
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
async def test_home_load_zero_api_calls(league_service, mock_api_port, mock_db_repo):
    """
    VERIFICATION: Ensure that getting synchronized leagues
    touches the DB but NEVER the API.
    """
    # Arrange: Setup DB results
    mock_row = (uuid4(), 123, "Test League", "Spain", 2026, "League", "Comp", "Team", "High", 100, 50, True)
    mock_result = Mock()
    mock_result.fetchall.return_value = [mock_row]
    mock_db_repo.session_mock.execute.return_value = mock_result

    # Act: call the service method used by /api/leagues/synchronized
    await league_service.get_synchronized_leagues()

    # Assert: DB was called, but API port was NOT
    assert mock_db_repo.session_mock.execute.called
    mock_api_port.get_available_leagues.assert_not_called()
    mock_api_port.get_leagues_by_country.assert_not_called()

@pytest.mark.asyncio
async def test_discovery_explicitly_calls_api(league_service, mock_api_port, mock_db_repo):
    """
    VERIFICATION: Ensure that discovery explicitly calls the API.
    """
    # Arrange
    country = "Argentina"
    mock_api_port.get_leagues_by_country.return_value = [
        {"external_id": 999, "name": "Liga Profesional", "country": "Argentina", "season": 2026, "league_type": "League"}
    ]
    mock_db_repo.get_all_league_ids.return_value = set()

    # Act
    await league_service.get_leagues_by_country(country)

    # Assert: API port MUST be called for discovery
    mock_api_port.get_leagues_by_country.assert_called_once_with(country)
