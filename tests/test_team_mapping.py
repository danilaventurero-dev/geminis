
import pytest
import asyncio
from uuid import UUID
from unittest.mock import MagicMock, AsyncMock
from src.application.league_activation.use_cases import ActivateLeagueUseCase
from src.name_normalizer import normalize_name

class MockLeaguePort:
    async def get_league_info(self, external_id):
        return {"name": "Test League", "country": "Test Country", "type": "League"}
    
    async def get_fixtures(self, league_id, season):
        return [
            {
                "fixture": {"id": 1, "status": {"short": "FT"}, "date": "2023-01-01T00:00:00Z"},
                "teams": {
                    "home": {"id": 101, "name": "Real Madrid"},
                    "away": {"id": 102, "name": "FC Barcelona"}
                },
                "goals": {"home": 1, "away": 0}
            }
        ]

class MockLeagueRepo:
    def __init__(self):
        self.team_mappings = {}
        self.leagues = {}
        self.matches = {}

    async def find_by_external_id(self, external_id, season):
        return self.leagues.get((external_id, season))

    async def create(self, data):
        lid = "test-league-uuid"
        self.leagues[(data["external_id"], data["season"])] = {"id": lid, **data}
        return lid

    async def get_team_mapping(self, external_id):
        return self.team_mappings.get(external_id)

    async def create_team_mapping(self, team_data):
        self.team_mappings[team_data["external_id"]] = team_data
        return team_data["internal_team_id"]

    async def create_match(self, match_data):
        mid = "test-match-uuid"
        self.matches[match_data["external_id"]] = match_data
        return mid

    async def get_match_by_external_id(self, external_id):
        return {"id": "test-match-uuid"} if external_id in self.matches else None

    async def update_match(self, match_id, data):
        pass

    async def get_all_league_ids(self):
        return set()

@pytest.mark.asyncio
async def test_team_mapping_uniqueness_across_seasons():
    """
    Test that importing the same team (same external_id) in different seasons 
    with slightly different names does NOT create duplicate internal_team_ids.
    """
    port = MockLeaguePort()
    repo = MockLeagueRepo()
    use_case = ActivateLeagueUseCase(port, repo)

    # Season 1: Import team with "Real Madrid"
    await use_case.execute(external_id=1, season=2023)
    first_mapping = await repo.get_team_mapping("101")
    first_id = first_mapping["internal_team_id"]

    # Season 2: Import team with "Real Madrid CF" (Same external_id 101)
    # We simulate the API returning a different name for the same ID
    port.get_fixtures = AsyncMock(return_value=[
        {
            "fixture": {"id": 2, "status": {"short": "FT"}, "date": "2024-01-01T00:00:00Z"},
            "teams": {
                "home": {"id": 101, "name": "Real Madrid CF"},
                "away": {"id": 102, "name": "FC Barcelona"}
            },
            "goals": {"home": 2, "away": 1}
        }
    ])
    
    await use_case.execute(external_id=1, season=2024)
    second_mapping = await repo.get_team_mapping("101")
    second_id = second_mapping["internal_team_id"]

    assert first_id == second_id, "Should use the same internal_team_id for the same external_id across seasons"
