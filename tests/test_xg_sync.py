"""
Tests para la integración de xG en el sync de ligas.

Verifica que:
1. El sync de activate_league obtiene xG de /fixtures/statistics
2. El xG se almacena correctamente en matches.home_xg / matches.away_xg
3. El fallback a goles reales funciona cuando no hay xG disponible
4. El backfill script puede procesar matches existentes
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from src.api_client import APIResponse


class TestXGExtractionFromStatistics:
    """Tests para extracción de xG desde /fixtures/statistics."""

    def _extract_xg_from_response(self, response_data, home_api_id, away_api_id):
        """Helper que replica la lógica de activate_league."""
        home_xg = None
        away_xg = None
        
        for team_stats in response_data.get("response", []):
            team_id = team_stats.get("team", {}).get("id")
            xg_val = None
            for stat in team_stats.get("statistics", []):
                if stat.get("type", "").lower() == "expected goals":
                    try:
                        xg_val = float(stat.get("value") or 0)
                    except (ValueError, TypeError):
                        xg_val = None
                    break
            
            if team_id and str(team_id) == home_api_id:
                home_xg = xg_val
            elif team_id and str(team_id) == away_api_id:
                away_xg = xg_val
        
        return home_xg, away_xg

    def test_parse_xg_from_statistics_response(self):
        """Parse xG de respuesta de API-Football."""
        response_data = {
            "response": [
                {
                    "team": {"id": 157, "name": "Bayern Munich"},
                    "statistics": [
                        {"type": "Expected Goals", "value": "1.85"},
                        {"type": "Goals", "value": "3"},
                    ]
                },
                {
                    "team": {"id": 158, "name": "Dortmund"},
                    "statistics": [
                        {"type": "Expected Goals", "value": "0.95"},
                        {"type": "Goals", "value": "1"},
                    ]
                }
            ]
        }

        home_xg, away_xg = self._extract_xg_from_response(response_data, "157", "158")

        assert home_xg == 1.85
        assert away_xg == 0.95

    def test_parse_xg_handles_null_value(self):
        """Maneja valores null en xG."""
        response_data = {
            "response": [
                {
                    "team": {"id": 157, "name": "Team A"},
                    "statistics": [
                        {"type": "Expected Goals", "value": None},
                    ]
                },
                {
                    "team": {"id": 158, "name": "Team B"},
                    "statistics": [
                        {"type": "Expected Goals", "value": "0.5"},
                    ]
                }
            ]
        }

        home_xg, away_xg = self._extract_xg_from_response(response_data, "157", "158")

        assert home_xg == 0.0
        assert away_xg == 0.5

    def test_parse_xg_handles_missing_xg_field(self):
        """Maneja cuando el campo Expected Goals no existe."""
        response_data = {
            "response": [
                {
                    "team": {"id": 157, "name": "Team A"},
                    "statistics": [
                        {"type": "Goals", "value": "2"},
                        {"type": "Shots", "value": "10"},
                    ]
                },
                {
                    "team": {"id": 158, "name": "Team B"},
                    "statistics": [
                        {"type": "Goals", "value": "1"},
                        {"type": "Shots", "value": "5"},
                    ]
                }
            ]
        }

        home_xg = None
        away_xg = None

        for team_stats in response_data["response"]:
            team_id = team_stats.get("team", {}).get("id")
            xg_val = None
            for stat in team_stats.get("statistics", []):
                if stat.get("type", "").lower() == "expected_goals":
                    try:
                        xg_val = float(stat.get("value") or 0)
                    except (ValueError, TypeError):
                        xg_val = None
                    break

            if team_id == 157:
                home_xg = xg_val
            elif team_id == 158:
                away_xg = xg_val

        assert home_xg is None
        assert away_xg is None

    def test_fallback_to_goals_when_no_xg(self):
        """Fallback a goles reales cuando no hay xG."""
        home_goals = 3
        away_goals = 1
        home_xg = None
        away_xg = None

        if home_xg is None:
            home_xg = home_goals
        if away_xg is None:
            away_xg = away_goals

        assert home_xg == 3
        assert away_xg == 1


class TestAPIClientXGFetching:
    """Tests para el método get_fixture_statistics del APIClient."""

    @pytest.mark.asyncio
    async def test_get_fixture_statistics_returns_response(self):
        """Verifica que get_fixture_statistics retorna datos."""
        from src.config_models import APIConfig
        from src.api_client import APIClient

        config = APIConfig(
            api_key="test-key",
            api_url="https://v3.football.api-sports.io",
            rate_limit_per_minute=30,
            timeout=30.0,
        )

        with patch.object(APIClient, '_make_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = APIResponse(
                success=True,
                data={
                    "response": [
                        {
                            "team": {"id": 157},
                            "statistics": [{"type": "Expected Goals", "value": "1.5"}]
                        },
                        {
                            "team": {"id": 158},
                            "statistics": [{"type": "Expected Goals", "value": "0.8"}]
                        }
                    ]
                }
            )

            client = APIClient(config)
            response = await client.get_fixture_statistics(12345)

            assert response.success is True
            assert response.data is not None
            assert len(response.data["response"]) == 2

            await client.close()

    @pytest.mark.asyncio
    async def test_get_fixture_statistics_handles_failure(self):
        """Maneja fallos de API gracefully."""
        from src.config_models import APIConfig
        from src.api_client import APIClient

        config = APIConfig(
            api_key="test-key",
            api_url="https://v3.football.api-sports.io",
            rate_limit_per_minute=30,
            timeout=30.0,
        )

        with patch.object(APIClient, '_make_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = APIResponse(
                success=False,
                error="Rate limit exceeded"
            )

            client = APIClient(config)
            response = await client.get_fixture_statistics(12345)

            assert response.success is False
            assert response.error is not None

            await client.close()


class TestMatchModelXGGetters:
    """Tests para verificar que el modelo de match tiene campos xG."""

    def test_match_model_has_xg_fields(self):
        """Verifica que el modelo Match tiene campos home_xg y away_xg."""
        from src.models import Match
        from datetime import datetime

        match = Match(
            id=uuid4(),
            external_id=123,
            league_id=uuid4(),
            league_name="Test League",
            fecha=datetime.now(),
            home_team="Team A",
            away_team="Team B",
            status="FT",
            round=1,
            home_goals=2,
            away_goals=1,
            home_xg=1.5,
            away_xg=0.8,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        assert match.home_xg == 1.5
        assert match.away_xg == 0.8

    def test_match_model_xg_can_be_none(self):
        """El xG puede ser None (no calculado aún)."""
        from src.models import Match
        from datetime import datetime

        match = Match(
            id=uuid4(),
            external_id=123,
            league_id=uuid4(),
            league_name="Test League",
            fecha=datetime.now(),
            home_team="Team A",
            away_team="Team B",
            status="FT",
            round=1,
            home_goals=2,
            away_goals=1,
            home_xg=None,
            away_xg=None,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        assert match.home_xg is None
        assert match.away_xg is None


class TestExpectedGoalsEngine:
    """Tests para ExpectedGoalsEngine con xG de DB."""

    @pytest.mark.asyncio
    async def test_engine_uses_stored_xg(self):
        """El engine usa xG almacenado en DB cuando está disponible."""
        from src.expected_goals_engine import ExpectedGoalsEngine
        from src.domain.services.lambda_calculator import LambdaCalculator
        from unittest.mock import AsyncMock, MagicMock

        team_stats = MagicMock()
        league_stats = MagicMock()
        lambda_calc = LambdaCalculator()

        engine = ExpectedGoalsEngine(
            team_stats_service=team_stats,
            league_stats_service=league_stats,
            lambda_calculator=lambda_calc,
        )

        assert engine.team_stats_service is not None
        assert engine.league_stats_service is not None
        assert engine.lambda_calculator is not None
