import pytest
from datetime import date, datetime
from uuid import uuid4
from unittest.mock import AsyncMock

from src.application.match_day.use_cases import (
    GetMatchDayUseCase,
    MatchDayMatch,
)


class TestGetMatchDayUseCase:
    @pytest.mark.asyncio
    async def test_groups_matches_by_league_and_sorts_by_kickoff(self):
        repo = AsyncMock()
        league_a = uuid4()
        league_b = uuid4()

        repo.get_matches_for_date = AsyncMock(return_value=[
            MatchDayMatch(
                match_id=uuid4(),
                league_id=league_b,
                league_name="League B",
                country="Chile",
                season=2025,
                home_team="B Home 2",
                away_team="B Away 2",
                kickoff_time=datetime(2025, 4, 10, 18, 0),
                status="NS",
                round=2,
                home_goals=None,
                away_goals=None,
                home_team_id=None,
                away_team_id=None,
            ),
            MatchDayMatch(
                match_id=uuid4(),
                league_id=league_a,
                league_name="League A",
                country="Chile",
                season=2025,
                home_team="A Home",
                away_team="A Away",
                kickoff_time=datetime(2025, 4, 10, 15, 0),
                status="FT",
                round=3,
                home_goals=1,
                away_goals=0,
                home_team_id=None,
                away_team_id=None,
            ),
            MatchDayMatch(
                match_id=uuid4(),
                league_id=league_b,
                league_name="League B",
                country="Chile",
                season=2025,
                home_team="B Home 1",
                away_team="B Away 1",
                kickoff_time=datetime(2025, 4, 10, 16, 0),
                status="NS",
                round=2,
                home_goals=None,
                away_goals=None,
                home_team_id=None,
                away_team_id=None,
            ),
        ])

        use_case = GetMatchDayUseCase(repo)
        schedule = await use_case.execute(date(2025, 4, 10))

        assert schedule.target_date == date(2025, 4, 10)
        assert schedule.total_matches == 3
        assert [league.league_name for league in schedule.leagues] == ["League A", "League B"]
        assert [m.home_team for m in schedule.leagues[1].matches] == ["B Home 1", "B Home 2"]

    @pytest.mark.asyncio
    async def test_defaults_to_today_when_date_missing(self, monkeypatch):
        repo = AsyncMock()
        repo.get_matches_for_date = AsyncMock(return_value=[])

        fixed_today = date(2025, 4, 10)
        monkeypatch.setattr("src.application.match_day.use_cases.get_chile_today", lambda: fixed_today)

        use_case = GetMatchDayUseCase(repo)
        schedule = await use_case.execute()

        assert schedule.target_date == fixed_today
        repo.get_matches_for_date.assert_awaited_once_with(fixed_today)
