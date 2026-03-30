"""
Unit tests for data models.

This module contains unit tests that verify specific examples and edge cases
for the League and Match domain models.
"""

from datetime import datetime
from uuid import uuid4
import pytest

from src.models import League, Match


def test_league_instantiation_with_valid_data():
    """
    Test that a League can be instantiated with valid data.
    
    Requirements: 4.1, 4.2
    """
    league_id = uuid4()
    created = datetime(2024, 1, 1, 12, 0, 0)
    updated = datetime(2024, 1, 1, 12, 0, 0)
    
    league = League(
        id=league_id,
        external_id=39,
        name="Premier League",
        country="England",
        season=2023,
        created_at=created,
        updated_at=updated
    )
    
    assert league.id == league_id
    assert league.external_id == 39
    assert league.name == "Premier League"
    assert league.country == "England"
    assert league.season == 2023
    assert league.created_at == created
    assert league.updated_at == updated


def test_match_instantiation_with_all_fields():
    """
    Test that a Match can be instantiated with all fields populated.
    
    Requirements: 4.1, 4.2
    """
    match_id = uuid4()
    league_id = uuid4()
    fecha = datetime(2024, 1, 15, 20, 0, 0)
    created = datetime(2024, 1, 1, 12, 0, 0)
    updated = datetime(2024, 1, 1, 12, 0, 0)
    odds_time = datetime(2024, 1, 15, 19, 0, 0)
    
    match = Match(
        id=match_id,
        external_id=867946,
        league_id=league_id,
        league_name="Premier League",
        fecha=fecha,
        home_team="Manchester United",
        away_team="Newcastle",
        status="FT",
        home_goals=1,
        away_goals=0,
        home_xg=1.5,
        away_xg=0.8,
        odds_over_25=1.85,
        odds_under_25=2.00,
        odds_timestamp=odds_time,
        created_at=created,
        updated_at=updated
    )
    
    assert match.id == match_id
    assert match.external_id == 867946
    assert match.league_id == league_id
    assert match.league_name == "Premier League"
    assert match.fecha == fecha
    assert match.home_team == "Manchester United"
    assert match.away_team == "Newcastle"
    assert match.status == "FT"
    assert match.home_goals == 1
    assert match.away_goals == 0
    assert match.home_xg == 1.5
    assert match.away_xg == 0.8
    assert match.odds_over_25 == 1.85
    assert match.odds_under_25 == 2.00
    assert match.odds_timestamp == odds_time
    assert match.created_at == created
    assert match.updated_at == updated


def test_match_instantiation_with_optional_fields_none():
    """
    Test that a Match can be instantiated with optional fields set to None.
    
    This represents a match that hasn't started yet (no goals, no xG, no odds).
    
    Requirements: 4.1, 4.2
    """
    match_id = uuid4()
    league_id = uuid4()
    fecha = datetime(2024, 1, 20, 15, 0, 0)
    created = datetime(2024, 1, 1, 12, 0, 0)
    updated = datetime(2024, 1, 1, 12, 0, 0)
    
    match = Match(
        id=match_id,
        external_id=867950,
        league_id=league_id,
        league_name="La Liga",
        fecha=fecha,
        home_team="Barcelona",
        away_team="Real Madrid",
        status="NS",  # Not started
        home_goals=None,
        away_goals=None,
        home_xg=None,
        away_xg=None,
        odds_over_25=None,
        odds_under_25=None,
        odds_timestamp=None,
        created_at=created,
        updated_at=updated
    )
    
    assert match.status == "NS"
    assert match.home_goals is None
    assert match.away_goals is None
    assert match.home_xg is None
    assert match.away_xg is None
    assert match.odds_over_25 is None
    assert match.odds_under_25 is None
    assert match.odds_timestamp is None


def test_match_with_different_status_values():
    """
    Test that Match accepts all valid status values.
    
    Requirements: 4.1, 4.2
    """
    valid_statuses = ["NS", "LIVE", "FT", "CANC", "POSTP"]
    
    for status in valid_statuses:
        match = Match(
            id=uuid4(),
            external_id=100 + valid_statuses.index(status),
            league_id=uuid4(),
            league_name="Test League",
            fecha=datetime(2024, 1, 15, 20, 0, 0),
            home_team="Team A",
            away_team="Team B",
            status=status,
            home_goals=None,
            away_goals=None,
            home_xg=None,
            away_xg=None,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        assert match.status == status


def test_league_with_different_seasons():
    """
    Test that League accepts different season values.
    
    Requirements: 4.1, 4.2
    """
    seasons = [2020, 2021, 2022, 2023, 2024]
    
    for season in seasons:
        league = League(
            id=uuid4(),
            external_id=39,
            name="Premier League",
            country="England",
            season=season,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        assert league.season == season


def test_match_with_zero_goals():
    """
    Test that Match correctly handles a 0-0 draw.
    
    Requirements: 4.1, 4.2
    """
    match = Match(
        id=uuid4(),
        external_id=867951,
        league_id=uuid4(),
        league_name="Serie A",
        fecha=datetime(2024, 1, 15, 18, 0, 0),
        home_team="Juventus",
        away_team="Inter Milan",
        status="FT",
        home_goals=0,
        away_goals=0,
        home_xg=0.5,
        away_xg=0.3,
        odds_over_25=1.90,
        odds_under_25=1.95,
        odds_timestamp=datetime(2024, 1, 15, 17, 0, 0),
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
    
    assert match.home_goals == 0
    assert match.away_goals == 0
    assert match.status == "FT"
