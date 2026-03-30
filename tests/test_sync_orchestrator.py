"""
Integration tests for Sync Orchestrator.

These tests verify the synchronization orchestration logic.

Requirements: 2.1, 2.2, 2.5, 4.2, 4.6, 5.1, 6.5
"""

import pytest
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime
from uuid import uuid4

from src.sync_orchestrator import SyncOrchestrator
from src.api_client import APIClient, APIResponse
from src.data_mapper import DataMapper
from src.database_manager import DatabaseManager
from src.models import League, Match
from src.config_models import APIConfig, DatabaseConfig


@pytest.fixture
def api_client():
    """Mock API client."""
    client = Mock(spec=APIClient)
    return client


@pytest.fixture
def data_mapper():
    """Real data mapper instance."""
    return DataMapper()


@pytest.fixture
def database_manager():
    """Mock database manager."""
    manager = Mock(spec=DatabaseManager)
    manager.save_league = AsyncMock()
    manager.save_match = AsyncMock()
    manager.update_match_odds = AsyncMock()
    manager.get_match_by_external_id = AsyncMock()
    manager.get_matches_needing_odds = AsyncMock()
    return manager


@pytest.fixture
def sync_orchestrator(api_client, data_mapper, database_manager):
    """Sync orchestrator instance."""
    return SyncOrchestrator(
        api_client=api_client,
        data_mapper=data_mapper,
        database_manager=database_manager
    )


class TestSyncLeagues:
    """Tests for sync_leagues method."""
    
    @pytest.mark.asyncio
    async def test_sync_leagues_success(self, sync_orchestrator, api_client, database_manager):
        """Test successful league synchronization."""
        # Arrange
        api_response = APIResponse(
            success=True,
            data={
                'response': [
                    {
                        'league': {
                            'id': 39,
                            'name': 'Premier League',
                            'country': 'England'
                        },
                        'seasons': [{'year': 2023}]
                    }
                ]
            },
            status_code=200
        )
        api_client.get_leagues = AsyncMock(return_value=api_response)
        
        # Act
        count = await sync_orchestrator.sync_leagues()
        
        # Assert
        assert count == 1
        assert api_client.get_leagues.called
        assert database_manager.save_league.called
    
    @pytest.mark.asyncio
    async def test_sync_leagues_with_country_filter(self, sync_orchestrator, api_client):
        """Test league synchronization with country filter."""
        # Arrange
        api_response = APIResponse(
            success=True,
            data={'response': []},
            status_code=200
        )
        api_client.get_leagues = AsyncMock(return_value=api_response)
        
        # Act
        await sync_orchestrator.sync_leagues(country="England")
        
        # Assert
        api_client.get_leagues.assert_called_once_with(country="England")
    
    @pytest.mark.asyncio
    async def test_sync_leagues_api_failure(self, sync_orchestrator, api_client):
        """Test league synchronization when API fails."""
        # Arrange
        api_response = APIResponse(
            success=False,
            error="API Error",
            status_code=500
        )
        api_client.get_leagues = AsyncMock(return_value=api_response)
        
        # Act
        count = await sync_orchestrator.sync_leagues()
        
        # Assert
        assert count == 0
    
    @pytest.mark.asyncio
    async def test_sync_leagues_continues_on_individual_error(
        self, sync_orchestrator, api_client, database_manager
    ):
        """Test that sync continues when one league fails."""
        # Arrange
        api_response = APIResponse(
            success=True,
            data={
                'response': [
                    {
                        'league': {
                            'id': 39,
                            'name': 'Premier League',
                            'country': 'England'
                        },
                        'seasons': [{'year': 2023}]
                    },
                    {
                        'league': {
                            'id': 140,
                            'name': 'La Liga',
                            'country': 'Spain'
                        },
                        'seasons': [{'year': 2023}]
                    }
                ]
            },
            status_code=200
        )
        api_client.get_leagues = AsyncMock(return_value=api_response)
        
        # Make first save fail, second succeed
        database_manager.save_league = AsyncMock(
            side_effect=[Exception("DB Error"), None]
        )
        
        # Act
        count = await sync_orchestrator.sync_leagues()
        
        # Assert - should save 1 out of 2
        assert count == 1
        assert database_manager.save_league.call_count == 2


class TestSyncMatches:
    """Tests for sync_matches method."""
    
    @pytest.mark.asyncio
    async def test_sync_matches_success(self, sync_orchestrator, api_client, database_manager):
        """Test successful match synchronization."""
        # Arrange
        api_response = APIResponse(
            success=True,
            data={
                'response': [
                    {
                        'fixture': {
                            'id': 12345,
                            'date': '2023-08-11T19:00:00+00:00',
                            'status': {'short': 'FT'}
                        },
                        'league': {
                            'id': 39,
                            'name': 'Premier League',
                            'season': 2023
                        },
                        'teams': {
                            'home': {'name': 'Manchester United'},
                            'away': {'name': 'Newcastle'}
                        },
                        'goals': {
                            'home': 1,
                            'away': 0
                        }
                    }
                ]
            },
            status_code=200
        )
        api_client.get_fixtures = AsyncMock(return_value=api_response)
        
        # Act
        count = await sync_orchestrator.sync_matches(league_id=39, season=2023)
        
        # Assert
        assert count == 1
        assert api_client.get_fixtures.called
        assert database_manager.save_match.called
    
    @pytest.mark.asyncio
    async def test_sync_matches_with_from_date(self, sync_orchestrator, api_client):
        """Test match synchronization with from_date for incremental updates."""
        # Arrange
        api_response = APIResponse(
            success=True,
            data={'response': []},
            status_code=200
        )
        api_client.get_fixtures = AsyncMock(return_value=api_response)
        
        # Act
        await sync_orchestrator.sync_matches(
            league_id=39,
            season=2023,
            from_date="2023-01-01"
        )
        
        # Assert
        call_kwargs = api_client.get_fixtures.call_args.kwargs
        assert call_kwargs['league_id'] == 39
        assert call_kwargs['season'] == 2023
        assert call_kwargs['from_date'] == "2023-01-01"
    
    @pytest.mark.asyncio
    async def test_sync_matches_api_failure(self, sync_orchestrator, api_client):
        """Test match synchronization when API fails."""
        # Arrange
        api_response = APIResponse(
            success=False,
            error="API Error",
            status_code=500
        )
        api_client.get_fixtures = AsyncMock(return_value=api_response)
        
        # Act
        count = await sync_orchestrator.sync_matches(league_id=39, season=2023)
        
        # Assert
        assert count == 0


class TestSyncOdds:
    """Tests for sync_odds method."""
    
    @pytest.mark.asyncio
    async def test_sync_odds_with_match_ids(
        self, sync_orchestrator, api_client, database_manager
    ):
        """Test odds synchronization with specific match IDs."""
        # Arrange
        match_id = 12345
        match = Match(
            id=uuid4(),
            external_id=match_id,
            league_id=uuid4(),
            league_name="Premier League",
            fecha=datetime.utcnow(),
            home_team="Manchester United",
            away_team="Newcastle",
            status="NS",
            home_goals=None,
            away_goals=None,
            home_xg=None,
            away_xg=None,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        api_response = APIResponse(
            success=True,
            data={
                'response': [
                    {
                        'fixture': {'id': match_id},
                        'bookmakers': [
                            {
                                'name': 'Bet365',
                                'bets': [
                                    {
                                        'name': 'Goals Over/Under',
                                        'values': [
                                            {'value': 'Over 2.5', 'odd': '1.85'},
                                            {'value': 'Under 2.5', 'odd': '2.00'}
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ]
            },
            status_code=200
        )
        
        api_client.get_fixture_odds = AsyncMock(return_value=api_response)
        database_manager.get_match_by_external_id = AsyncMock(return_value=match)
        
        # Act
        count = await sync_orchestrator.sync_odds(match_ids=[match_id])
        
        # Assert
        assert count == 1
        assert api_client.get_fixture_odds.called
        assert database_manager.update_match_odds.called
    
    @pytest.mark.asyncio
    async def test_sync_odds_without_match_ids(
        self, sync_orchestrator, api_client, database_manager
    ):
        """Test odds synchronization without match IDs (queries DB)."""
        # Arrange
        match = Match(
            id=uuid4(),
            external_id=12345,
            league_id=uuid4(),
            league_name="Premier League",
            fecha=datetime.utcnow(),
            home_team="Manchester United",
            away_team="Newcastle",
            status="NS",
            home_goals=None,
            away_goals=None,
            home_xg=None,
            away_xg=None,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        database_manager.get_matches_needing_odds = AsyncMock(return_value=[match])
        
        api_response = APIResponse(
            success=True,
            data={
                'response': [
                    {
                        'fixture': {'id': 12345},
                        'bookmakers': [
                            {
                                'name': 'Bet365',
                                'bets': [
                                    {
                                        'name': 'Goals Over/Under',
                                        'values': [
                                            {'value': 'Over 2.5', 'odd': '1.85'},
                                            {'value': 'Under 2.5', 'odd': '2.00'}
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ]
            },
            status_code=200
        )
        
        api_client.get_fixture_odds = AsyncMock(return_value=api_response)
        database_manager.get_match_by_external_id = AsyncMock(return_value=match)
        
        # Act
        count = await sync_orchestrator.sync_odds()
        
        # Assert
        assert count == 1
        assert database_manager.get_matches_needing_odds.called
    
    @pytest.mark.asyncio
    async def test_sync_odds_no_matches_need_update(
        self, sync_orchestrator, database_manager
    ):
        """Test odds synchronization when no matches need updates."""
        # Arrange
        database_manager.get_matches_needing_odds = AsyncMock(return_value=[])
        
        # Act
        count = await sync_orchestrator.sync_odds()
        
        # Assert
        assert count == 0
