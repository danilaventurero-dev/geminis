"""
Tests para use cases de league activation.

RED: Tests que deben fallar hasta implementar los use cases correctamente.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
from datetime import date, timedelta

from src.application.league_activation.use_cases import (
    AvailableLeague,
    TeamMappingInfo,
    LeagueAnalysis,
    LeagueActivationResult,
    ListAvailableLeaguesUseCase,
    AnalyzeLeagueUseCase,
    ActivateLeagueUseCase,
)


class TestAvailableLeague:
    """Tests para AvailableLeague."""

    def test_create_available_league(self):
        """Crear AvailableLeague."""
        league = AvailableLeague(
            external_id=265,
            name="Primera División Chile",
            country="Chile",
            season=2026,
            league_type="League",
            match_count=150,
            exists_in_db=True
        )
        assert league.external_id == 265
        assert league.exists_in_db is True

    def test_available_league_not_in_db(self):
        """Liga nueva no existente en DB."""
        league = AvailableLeague(
            external_id=999,
            name="Nueva Liga",
            country="Test",
            season=2026,
            league_type="League",
            match_count=10,
            exists_in_db=False
        )
        assert league.exists_in_db is False


class TestTeamMappingInfo:
    """Tests para TeamMappingInfo."""

    def test_team_with_mapping(self):
        """Equipo con mapping existente."""
        info = TeamMappingInfo(
            provider_name="Colo-Colo",
            external_id="123",
            has_canonical_team=True,
            canonical_team_id=uuid4()
        )
        assert info.has_canonical_team is True
        assert info.canonical_team_id is not None

    def test_team_without_mapping(self):
        """Equipo sin mapping."""
        info = TeamMappingInfo(
            provider_name="Nuevo Equipo",
            external_id="999",
            has_canonical_team=False,
            canonical_team_id=None
        )
        assert info.has_canonical_team is False
        assert info.canonical_team_id is None


class TestLeagueAnalysis:
    """Tests para LeagueAnalysis."""

    def test_create_complete_analysis(self):
        """Análisis completo de liga."""
        analysis = LeagueAnalysis(
            league_id=uuid4(),
            external_id=265,
            name="Primera División Chile",
            country="Chile",
            season=2026,
            total_teams=20,
            teams_with_mapping=19,
            teams_without_mapping=[
                TeamMappingInfo("Santiago Morning", "456", False, None)
            ],
            total_matches=150,
            finished_matches=150,
            not_started_matches=0,
            matches_with_complete_teams=149,
            is_ready_for_picks=False,
            readiness_level="PARTIAL",
            missing_data=["1 equipos sin mapping"],
            recommendations=["Los mappings se crearán automáticamente al importar"]
        )
        assert analysis.is_ready_for_picks is False
        assert analysis.readiness_level == "PARTIAL"

    def test_analysis_ready_for_picks(self):
        """Liga lista para generar picks."""
        analysis = LeagueAnalysis(
            league_id=uuid4(),
            external_id=72,
            name="Premier League",
            country="England",
            season=2026,
            total_teams=20,
            teams_with_mapping=20,
            teams_without_mapping=[],
            total_matches=380,
            finished_matches=380,
            not_started_matches=0,
            matches_with_complete_teams=380,
            is_ready_for_picks=True,
            readiness_level="READY",
            missing_data=[],
            recommendations=[]
        )
        assert analysis.is_ready_for_picks is True
        assert analysis.readiness_level == "READY"

    def test_analysis_not_found(self):
        """Análisis para liga no encontrada."""
        analysis = LeagueAnalysis(
            league_id=None,
            external_id=999,
            name="No encontrada",
            country="",
            season=2026,
            total_teams=0,
            teams_with_mapping=0,
            teams_without_mapping=[],
            total_matches=0,
            finished_matches=0,
            not_started_matches=0,
            matches_with_complete_teams=0,
            is_ready_for_picks=False,
            readiness_level="NOT_FOUND",
            missing_data=["Liga 999 temporada 2026 no existe en DB"],
            recommendations=["Usar league add para importar la liga"]
        )
        assert analysis.readiness_level == "NOT_FOUND"


class TestLeagueActivationResult:
    """Tests para LeagueActivationResult."""

    def test_activation_success(self):
        """Activación exitosa."""
        result = LeagueActivationResult(
            success=True,
            league_id=uuid4(),
            name="Primera División Chile",
            matches_imported=150,
            matches_updated=0,
            teams_created=2,
            teams_mapped=18,
            errors=[]
        )
        assert result.success is True
        assert result.errors == []

    def test_activation_failure(self):
        """Activación fallida."""
        result = LeagueActivationResult(
            success=False,
            league_id=None,
            name="",
            matches_imported=0,
            matches_updated=0,
            teams_created=0,
            teams_mapped=0,
            errors=["Liga no encontrada en API-Football"]
        )
        assert result.success is False
        assert len(result.errors) > 0


class TestListAvailableLeaguesUseCase:
    """Tests para ListAvailableLeaguesUseCase."""

    @pytest.mark.asyncio
    async def test_execute_returns_empty_when_no_leagues(self):
        """Retorna lista vacía cuando no hay ligas."""
        mock_port = MagicMock()
        mock_repo = MagicMock()
        
        use_case = ListAvailableLeaguesUseCase(mock_port, mock_repo)
        
        mock_port.get_available_leagues = AsyncMock(return_value=[])
        mock_repo.get_all_league_ids = AsyncMock(return_value=set())
        
        result = await use_case.execute("2026-04-11")
        
        assert result == []

    @pytest.mark.asyncio
    async def test_execute_marks_existing_leagues(self):
        """Marca ligas existentes en DB."""
        mock_port = MagicMock()
        mock_repo = MagicMock()
        
        use_case = ListAvailableLeaguesUseCase(mock_port, mock_repo)
        
        # Two leagues from API
        api_leagues = [
            AvailableLeague(1, "League A", "Country A", 2026, "League", 10, False),
            AvailableLeague(2, "League B", "Country B", 2026, "League", 5, False),
        ]
        
        mock_port.get_available_leagues = AsyncMock(return_value=api_leagues)
        
        # Override _get_db_league_ids to return the mock data
        # Note: In production this would be implemented via the repo
        use_case._get_db_league_ids = AsyncMock(return_value={1})
        
        result = await use_case.execute("2026-04-11")
        
        assert len(result) == 2
        assert result[0].exists_in_db is True
        assert result[1].exists_in_db is False


class TestAnalyzeLeagueUseCase:
    """Tests para AnalyzeLeagueUseCase."""

    @pytest.mark.asyncio
    async def test_execute_returns_not_found_when_no_league(self):
        """Retorna NOT_FOUND cuando la liga no existe."""
        mock_port = MagicMock()
        mock_repo = MagicMock()
        
        use_case = AnalyzeLeagueUseCase(mock_port, mock_repo)
        
        mock_repo.find_by_external_id = AsyncMock(return_value=None)
        
        result = await use_case.execute(999, 2026)
        
        assert result.readiness_level == "NOT_FOUND"
        assert "no existe en DB" in result.missing_data[0]

    @pytest.mark.asyncio
    async def test_execute_with_sufficient_data(self):
        """Análisis con datos suficientes."""
        mock_port = MagicMock()
        mock_repo = MagicMock()
        
        use_case = AnalyzeLeagueUseCase(mock_port, mock_repo)
        
        # League exists
        mock_repo.find_by_external_id = AsyncMock(return_value={
            "id": uuid4(),
            "name": "Test League",
            "country": "Test"
        })
        
        # Teams have mapping
        mock_repo.get_teams_with_mapping = AsyncMock(return_value=[
            {"provider_name": "Team A", "external_id": "1", "canonical_team_id": uuid4()},
            {"provider_name": "Team B", "external_id": "2", "canonical_team_id": uuid4()},
        ])
        
        # Good match stats
        mock_repo.get_match_stats = AsyncMock(return_value={
            "total": 100,
            "finished": 100,
            "not_started": 0,
            "complete": 100
        })
        
        result = await use_case.execute(1, 2026)
        
        assert result.teams_with_mapping == 2
        assert result.finished_matches >= 10
        assert result.is_ready_for_picks is True


class TestActivateLeagueUseCase:
    """Tests para ActivateLeagueUseCase."""

    @pytest.mark.asyncio
    async def test_execute_fails_when_league_not_in_api(self):
        """Falla cuando la liga no existe en la API."""
        mock_port = MagicMock()
        mock_repo = MagicMock()
        
        use_case = ActivateLeagueUseCase(mock_port, mock_repo)
        
        mock_port.get_league_info = AsyncMock(return_value=None)
        
        result = await use_case.execute(999, 2026)
        
        assert result.success is False
        assert "no encontrada en API-Football" in result.errors[0]

    @pytest.mark.asyncio
    async def test_execute_reuses_existing_league(self):
        """Reutiliza liga existente."""
        mock_port = MagicMock()
        mock_repo = MagicMock()
        
        use_case = ActivateLeagueUseCase(mock_port, mock_repo)
        
        # League exists in API
        mock_port.get_league_info = AsyncMock(return_value={
            "name": "Existing League",
            "country": "Test",
            "type": "League"
        })
        
        # League exists in DB
        mock_repo.find_by_external_id = AsyncMock(return_value={
            "id": uuid4(),
            "name": "Existing League"
        })
        
        # No fixtures to avoid complexity in this test
        mock_port.get_fixtures = AsyncMock(return_value=[])
        
        result = await use_case.execute(1, 2026)
        
        # Should succeed even without fixtures
        assert result.success is True