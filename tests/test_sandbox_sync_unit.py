"""
Unit tests for SandboxSyncUseCase.

Tests use unittest.mock (AsyncMock) to mock API and DB dependencies.

Requisitos: 1.1, 1.3, 1.4, 2.1, 2.3
"""

import pytest
from unittest.mock import AsyncMock, Mock, patch

from src.api_client import APIClient, APIResponse
from src.application.sync.sandbox_sync_use_case import SandboxSyncUseCase
from src.database_manager import DatabaseManager
from src.infrastructure.database.sandbox_repository import SandboxRepository


@pytest.fixture
def mock_api():
    """Mock API client."""
    return Mock(spec=APIClient)


@pytest.fixture
def mock_db():
    """Mock database manager."""
    return Mock(spec=DatabaseManager)


@pytest.fixture
def mock_sandbox_repo():
    """Mock sandbox repository."""
    repo = Mock(spec=SandboxRepository)
    repo.get_all_league_external_ids = AsyncMock(return_value=set())
    repo.count_sandbox_leagues = AsyncMock(return_value=0)
    repo.set_sandbox_flag = AsyncMock()
    repo.get_league_by_external_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def use_case(mock_api, mock_db, mock_sandbox_repo):
    """SandboxSyncUseCase with mocked dependencies."""
    return SandboxSyncUseCase(
        api=mock_api,
        db=mock_db,
        sandbox_repo=mock_sandbox_repo,
    )


class TestDiscoverCandidates:
    """Tests for discover_candidates()."""

    @pytest.mark.asyncio
    async def test_discover_excludes_known_league(
        self, use_case, mock_api, mock_sandbox_repo
    ):
        """
        Liga ya en DB no aparece como candidata.

        Validates: Requirements 1.1
        """
        # API returns two leagues: id=10 and id=20
        mock_api.get_leagues = AsyncMock(
            return_value=APIResponse(
                success=True,
                data={
                    "response": [
                        {
                            "league": {"id": 10, "name": "Known League", "type": "League"},
                            "country": {"name": "Argentina"},
                            "seasons": [{"year": 2024, "current": True}],
                        },
                        {
                            "league": {"id": 20, "name": "New League", "type": "Cup"},
                            "country": {"name": "Brazil"},
                            "seasons": [{"year": 2024, "current": True}],
                        },
                    ]
                },
                status_code=200,
            )
        )
        # DB already knows league 10
        mock_sandbox_repo.get_all_league_external_ids = AsyncMock(
            return_value={10}
        )

        candidates = await use_case.discover_candidates()

        candidate_ids = {c.external_id for c in candidates}
        assert 10 not in candidate_ids, "Known league should be excluded"
        assert 20 in candidate_ids, "Unknown league should be included"
        assert len(candidates) == 1


class TestActivateLeague:
    """Tests for activate_league()."""

    @pytest.mark.asyncio
    async def test_activate_rejects_friendly(
        self, use_case, mock_api, mock_sandbox_repo
    ):
        """
        Rechazo de liga friendly.

        Validates: Requirements 1.3, 2.1
        """
        mock_sandbox_repo.count_sandbox_leagues = AsyncMock(return_value=0)

        # _fetch_league_info returns a friendly league
        mock_api._make_request = AsyncMock(
            return_value=APIResponse(
                success=True,
                data={
                    "response": [
                        {
                            "league": {"id": 99, "name": "Friendlies", "type": "friendly"},
                            "country": {"name": "World"},
                        }
                    ]
                },
                status_code=200,
            )
        )
        mock_api.get_fixtures = AsyncMock(
            return_value=APIResponse(
                success=True,
                data={"response": [{"fixture": {"status": {"short": "FT"}}}]},
                status_code=200,
            )
        )

        with pytest.raises(ValueError, match="friendly"):
            await use_case.activate_league(league_id=99, season=2024)

        # Ensure sandbox flag was never set
        mock_sandbox_repo.set_sandbox_flag.assert_not_called()

    @pytest.mark.asyncio
    async def test_activate_rejects_zero_ft(
        self, use_case, mock_api, mock_sandbox_repo
    ):
        """
        Rechazo de liga sin fixtures FT.

        Validates: Requirements 1.4, 2.1
        """
        mock_sandbox_repo.count_sandbox_leagues = AsyncMock(return_value=0)

        # _fetch_league_info returns a valid type but 0 FT fixtures
        mock_api._make_request = AsyncMock(
            return_value=APIResponse(
                success=True,
                data={
                    "response": [
                        {
                            "league": {"id": 50, "name": "New Cup", "type": "Cup"},
                            "country": {"name": "Chile"},
                        }
                    ]
                },
                status_code=200,
            )
        )
        # All fixtures are scheduled (NS), none finished (FT)
        mock_api.get_fixtures = AsyncMock(
            return_value=APIResponse(
                success=True,
                data={
                    "response": [
                        {"fixture": {"status": {"short": "NS"}}},
                        {"fixture": {"status": {"short": "NS"}}},
                    ]
                },
                status_code=200,
            )
        )

        with pytest.raises(ValueError, match="0 fixtures finalizados"):
            await use_case.activate_league(league_id=50, season=2024)

        mock_sandbox_repo.set_sandbox_flag.assert_not_called()


class TestDeactivateLeague:
    """Tests for deactivate_league()."""

    @pytest.mark.asyncio
    async def test_deactivate_sets_flag_false(
        self, use_case, mock_sandbox_repo
    ):
        """
        Desactivar pone is_sandbox = false.

        Validates: Requirements 2.3
        """
        mock_sandbox_repo.get_league_by_external_id = AsyncMock(
            return_value={
                "id": "some-uuid",
                "name": "Test League",
                "external_id": 42,
                "country": "Spain",
                "season": 2024,
                "is_sandbox": True,
            }
        )

        await use_case.deactivate_league(league_id=42)

        mock_sandbox_repo.set_sandbox_flag.assert_called_once_with(42, False)
