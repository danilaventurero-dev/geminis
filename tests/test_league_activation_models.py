"""
Tests para modelos de league activation.

RED: Tests que deben fallar hasta implementar los modelos.
"""

import pytest
from uuid import uuid4
from src.domain.models.league_activation_models import (
    LeagueTeamForAnalysis,
    MatchForAnalysis,
    LeagueInfo,
)


class TestLeagueTeamForAnalysis:
    """Tests para LeagueTeamForAnalysis."""

    def test_create_team_with_id(self):
        """Crear equipo con ID."""
        team_id = uuid4()
        team = LeagueTeamForAnalysis(
            id=team_id,
            provider_name="Colo-Colo",
            external_id="123",
            canonical_team_id=uuid4(),
            is_new=False
        )
        assert team.provider_name == "Colo-Colo"
        assert team.external_id == "123"
        assert team.canonical_team_id is not None
        assert team.is_new is False

    def test_create_team_without_canonical(self):
        """Crear equipo sin canonical_team_id (sin mapping)."""
        team = LeagueTeamForAnalysis(
            id=uuid4(),
            provider_name="Santiago Morning",
            external_id="456",
            canonical_team_id=None,
            is_new=True
        )
        assert team.canonical_team_id is None
        assert team.is_new is True

    def test_team_is_new_for_fresh_external_id(self):
        """Equipo con external_id nuevo debe marcarse como is_new=True."""
        team = LeagueTeamForAnalysis(
            id=uuid4(),
            provider_name="Nuevo Equipo",
            external_id="999",
            canonical_team_id=None,
            is_new=True
        )
        assert team.is_new is True


class TestMatchForAnalysis:
    """Tests para MatchForAnalysis."""

    def test_create_match_complete(self):
        """Partido con ambos equipos."""
        match = MatchForAnalysis(
            id=uuid4(),
            home_team="Colo-Colo",
            away_team="Universidad Chile",
            home_team_id=uuid4(),
            away_team_id=uuid4(),
            status="NS",
            fecha="2026-04-15"
        )
        assert match.home_team_id is not None
        assert match.away_team_id is not None
        assert match.status == "NS"

    def test_create_match_incomplete(self):
        """Partido sin team IDs (problema de mapping)."""
        match = MatchForAnalysis(
            id=uuid4(),
            home_team="Equipo Sin Mapear",
            away_team="Otro Equipo",
            home_team_id=None,
            away_team_id=None,
            status="NS",
            fecha="2026-04-15"
        )
        assert match.home_team_id is None
        assert match.away_team_id is None

    def test_match_status_values(self):
        """Verificar statuses válidos."""
        statuses = ["NS", "FT", "LIVE", "CANC", "POSTP", "HT", "ET"]
        for status in statuses:
            match = MatchForAnalysis(
                id=uuid4(),
                home_team="Home",
                away_team="Away",
                home_team_id=uuid4(),
                away_team_id=uuid4(),
                status=status,
                fecha="2026-04-15"
            )
            assert match.status == status


class TestLeagueInfo:
    """Tests para LeagueInfo."""

    def test_create_league_info(self):
        """Crear info de liga."""
        league = LeagueInfo(
            id=uuid4(),
            external_id=265,
            name="Primera División Chile",
            country="Chile",
            season=2026,
            league_type="League",
            competition_type="league",
            team_type="club",
            importance="high"
        )
        assert league.external_id == 265
        assert league.name == "Primera División Chile"
        assert league.importance == "high"

    def test_create_league_info_minimal(self):
        """Crear info de liga con campos mínimos."""
        league = LeagueInfo(
            id=uuid4(),
            external_id=1,
            name="Test League",
            country="Test",
            season=2026,
            league_type=None,
            competition_type=None,
            team_type=None,
            importance=None
        )
        assert league.league_type is None
        assert league.competition_type is None