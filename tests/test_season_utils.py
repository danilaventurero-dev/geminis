"""Tests for season_utils.get_season_start_date."""

from datetime import datetime

from src.season_utils import get_season_start_date, CALENDAR_LEAGUES


class TestGetSeasonStartDateWithSeasonType:
    """Tests using the new season_type parameter."""

    def test_calendar_returns_jan_1_of_season_minus_1(self):
        result = get_season_start_date(2026, season_type="calendar")
        assert result == datetime(2025, 1, 1)

    def test_cross_year_returns_jul_1_of_season(self):
        result = get_season_start_date(2025, season_type="cross_year")
        assert result == datetime(2025, 7, 1)

    def test_season_type_overrides_league_external_id(self):
        # league_external_id 71 is in CALENDAR_LEAGUES, but season_type='cross_year' should win
        result = get_season_start_date(2025, league_external_id=71, season_type="cross_year")
        assert result == datetime(2025, 7, 1)

    def test_season_type_calendar_overrides_non_calendar_league(self):
        # league_external_id 39 is NOT in CALENDAR_LEAGUES, but season_type='calendar' should win
        result = get_season_start_date(2025, league_external_id=39, season_type="calendar")
        assert result == datetime(2024, 1, 1)


class TestGetSeasonStartDateBackwardCompat:
    """Tests for backward compatibility with league_external_id."""

    def test_calendar_league_by_external_id(self):
        result = get_season_start_date(2026, league_external_id=265)  # Chile
        assert result == datetime(2025, 1, 1)

    def test_cross_year_league_by_external_id(self):
        result = get_season_start_date(2025, league_external_id=39)  # Premier League
        assert result == datetime(2025, 7, 1)

    def test_default_league_external_id_is_cross_year(self):
        # No league_external_id → 0 not in CALENDAR_LEAGUES → cross_year
        result = get_season_start_date(2025)
        assert result == datetime(2025, 7, 1)

    def test_all_calendar_leagues_return_jan_1(self):
        for ext_id in CALENDAR_LEAGUES:
            result = get_season_start_date(2026, league_external_id=ext_id)
            assert result == datetime(2025, 1, 1), f"Failed for external_id={ext_id}"
