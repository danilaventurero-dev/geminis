"""
Unit tests for DataMapper.

These tests verify the transformation of API responses to internal domain models,
including normalization, validation, and format conversion.

Requirements: 5.1, 5.2, 5.3, 5.4, 5.5
"""

import pytest
from datetime import datetime, timezone

from src.data_mapper import DataMapper, DataMapperError
from src.models import League, Match


@pytest.fixture
def mapper():
    """Provide a DataMapper instance."""
    return DataMapper()


class TestLeagueMapping:
    """Test league data transformation."""
    
    def test_map_league_with_complete_data(self, mapper):
        """Test transformation with complete API response."""
        api_data = {
            'league': {
                'id': 39,
                'name': 'Premier League',
                'country': 'England',
                'season': 2023
            }
        }
        
        league = mapper.map_league(api_data)
        
        assert league.external_id == 39
        assert league.name == 'Premier League'
        assert league.country == 'England'
        assert league.season == 2023
        assert league.id is not None
        assert league.created_at is not None
        assert league.updated_at is not None
    
    def test_map_league_without_nested_key(self, mapper):
        """Test transformation when data is not nested under 'league' key."""
        api_data = {
            'id': 140,
            'name': 'La Liga',
            'country': 'Spain',
            'season': 2023
        }
        
        league = mapper.map_league(api_data)
        
        assert league.external_id == 140
        assert league.name == 'La Liga'
        assert league.country == 'Spain'
    
    def test_map_league_missing_required_field(self, mapper):
        """Test that missing required field raises error."""
        api_data = {
            'league': {
                'id': 39,
                'name': 'Premier League',
                # Missing 'country' and 'season'
            }
        }
        
        with pytest.raises(DataMapperError) as exc_info:
            mapper.map_league(api_data)
        
        assert 'Missing required fields' in str(exc_info.value)
    
    def test_map_league_normalizes_name(self, mapper):
        """Test that league name is normalized."""
        api_data = {
            'id': 39,
            'name': '  premier   league  ',
            'country': 'england',
            'season': 2023
        }
        
        league = mapper.map_league(api_data)
        
        assert league.name == 'Premier League'
        assert league.country == 'England'


class TestMatchMapping:
    """Test match data transformation."""
    
    def test_map_match_with_complete_data(self, mapper):
        """Test transformation with complete API response."""
        api_data = {
            'fixture': {
                'id': 867946,
                'date': '2023-08-11T19:00:00+00:00',
                'status': {'short': 'FT'}
            },
            'league': {
                'id': 39,
                'name': 'Premier League'
            },
            'teams': {
                'home': {'id': 33, 'name': 'Manchester United'},
                'away': {'id': 34, 'name': 'Newcastle'}
            },
            'goals': {
                'home': 1,
                'away': 0
            },
            'score': {
                'xg': {
                    'home': '1.5',
                    'away': '0.8'
                }
            }
        }
        
        match = mapper.map_match(api_data)
        
        assert match.external_id == 867946
        assert match.home_team == 'Manchester United'
        assert match.away_team == 'Newcastle'
        assert match.status == 'FT'
        assert match.home_goals == 1
        assert match.away_goals == 0
        assert match.home_xg == 1.5
        assert match.away_xg == 0.8
        assert match.league_name == 'Premier League'
    
    def test_map_match_without_goals(self, mapper):
        """Test transformation for match that hasn't started."""
        api_data = {
            'fixture': {
                'id': 867946,
                'date': '2023-08-11T19:00:00+00:00',
                'status': {'short': 'NS'}
            },
            'league': {
                'id': 39,
                'name': 'Premier League'
            },
            'teams': {
                'home': {'id': 33, 'name': 'Manchester United'},
                'away': {'id': 34, 'name': 'Newcastle'}
            }
        }
        
        match = mapper.map_match(api_data)
        
        assert match.status == 'NS'
        assert match.home_goals is None
        assert match.away_goals is None
        assert match.home_xg is None
        assert match.away_xg is None
    
    def test_map_match_missing_required_key(self, mapper):
        """Test that missing required key raises error."""
        api_data = {
            'fixture': {
                'id': 867946,
                'date': '2023-08-11T19:00:00+00:00'
            },
            # Missing 'league' and 'teams'
        }
        
        with pytest.raises(DataMapperError) as exc_info:
            mapper.map_match(api_data)
        
        assert 'Missing required keys' in str(exc_info.value)
    
    def test_map_match_normalizes_team_names(self, mapper):
        """Test that team names are normalized."""
        api_data = {
            'fixture': {
                'id': 867946,
                'date': '2023-08-11T19:00:00+00:00',
                'status': {'short': 'FT'}
            },
            'league': {
                'id': 39,
                'name': 'Premier League'
            },
            'teams': {
                'home': {'id': 33, 'name': '  manchester   united  '},
                'away': {'id': 34, 'name': 'newcastle'}
            }
        }
        
        match = mapper.map_match(api_data)
        
        assert match.home_team == 'Manchester United'
        assert match.away_team == 'Newcastle'
    
    def test_map_match_converts_date_to_utc(self, mapper):
        """Test that date is converted to UTC."""
        api_data = {
            'fixture': {
                'id': 867946,
                'date': '2023-08-11T19:00:00+00:00',
                'status': {'short': 'FT'}
            },
            'league': {
                'id': 39,
                'name': 'Premier League'
            },
            'teams': {
                'home': {'id': 33, 'name': 'Manchester United'},
                'away': {'id': 34, 'name': 'Newcastle'}
            }
        }
        
        match = mapper.map_match(api_data)
        
        assert match.fecha.tzinfo == timezone.utc
        assert match.fecha.year == 2023
        assert match.fecha.month == 8
        assert match.fecha.day == 11


class TestOddsMapping:
    """Test odds data extraction."""
    
    def test_map_odds_with_complete_data(self, mapper):
        """Test extraction of Over/Under 2.5 odds."""
        api_data = {
            'fixture': {'id': 867946},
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
        
        odds = mapper.map_odds(api_data, match_id=867946)
        
        assert odds['odds_over_25'] == 1.85
        assert odds['odds_under_25'] == 2.00
        assert odds['odds_timestamp'] is not None
    
    def test_map_odds_no_bookmakers(self, mapper):
        """Test that missing bookmakers raises error."""
        api_data = {
            'fixture': {'id': 867946},
            'bookmakers': []
        }
        
        with pytest.raises(DataMapperError) as exc_info:
            mapper.map_odds(api_data)
        
        assert 'No bookmakers data found' in str(exc_info.value)
    
    def test_map_odds_missing_over_under(self, mapper):
        """Test that missing Over/Under 2.5 raises error."""
        api_data = {
            'fixture': {'id': 867946},
            'bookmakers': [
                {
                    'name': 'Bet365',
                    'bets': [
                        {
                            'name': 'Match Winner',
                            'values': []
                        }
                    ]
                }
            ]
        }
        
        with pytest.raises(DataMapperError) as exc_info:
            mapper.map_odds(api_data)
        
        assert 'Over/Under 2.5 odds not found' in str(exc_info.value)


class TestNameNormalization:
    """Test name normalization."""
    
    def test_normalize_removes_extra_whitespace(self, mapper):
        """Test that multiple spaces are reduced to single space."""
        result = mapper._normalize_name('  Manchester   United  ')
        assert result == 'Manchester United'
    
    def test_normalize_applies_title_case(self, mapper):
        """Test that title case is applied."""
        result = mapper._normalize_name('manchester united')
        assert result == 'Manchester United'
    
    def test_normalize_handles_tabs_and_newlines(self, mapper):
        """Test that tabs and newlines are normalized."""
        result = mapper._normalize_name('Manchester\t\nUnited')
        assert result == 'Manchester United'
    
    def test_normalize_empty_string(self, mapper):
        """Test that empty string returns empty string."""
        result = mapper._normalize_name('')
        assert result == ''
    
    def test_normalize_only_whitespace(self, mapper):
        """Test that only whitespace returns empty string."""
        result = mapper._normalize_name('   ')
        assert result == ''


class TestDateParsing:
    """Test ISO 8601 date parsing."""
    
    def test_parse_iso8601_with_timezone(self, mapper):
        """Test parsing date with timezone."""
        result = mapper._parse_iso8601_date('2023-08-11T19:00:00+00:00')
        
        assert result.year == 2023
        assert result.month == 8
        assert result.day == 11
        assert result.hour == 19
        assert result.tzinfo == timezone.utc
    
    def test_parse_iso8601_with_z_suffix(self, mapper):
        """Test parsing date with Z suffix."""
        result = mapper._parse_iso8601_date('2023-08-11T19:00:00Z')
        
        assert result.tzinfo == timezone.utc
    
    def test_parse_iso8601_without_timezone(self, mapper):
        """Test parsing date without timezone assumes UTC."""
        result = mapper._parse_iso8601_date('2023-08-11T19:00:00')
        
        assert result.tzinfo == timezone.utc
    
    def test_parse_iso8601_invalid_format(self, mapper):
        """Test that invalid format raises ValueError."""
        with pytest.raises(ValueError) as exc_info:
            mapper._parse_iso8601_date('invalid-date')
        
        assert 'Invalid ISO 8601 date format' in str(exc_info.value)
    
    def test_parse_iso8601_empty_string(self, mapper):
        """Test that empty string raises ValueError."""
        with pytest.raises(ValueError) as exc_info:
            mapper._parse_iso8601_date('')
        
        assert 'Date string is empty' in str(exc_info.value)


class TestFloatParsing:
    """Test float parsing utility."""
    
    def test_parse_float_from_string(self, mapper):
        """Test parsing float from string."""
        result = mapper._parse_float('1.85')
        assert result == 1.85
    
    def test_parse_float_from_int(self, mapper):
        """Test parsing float from int."""
        result = mapper._parse_float(2)
        assert result == 2.0
    
    def test_parse_float_from_float(self, mapper):
        """Test parsing float from float."""
        result = mapper._parse_float(1.85)
        assert result == 1.85
    
    def test_parse_float_from_none(self, mapper):
        """Test that None returns None."""
        result = mapper._parse_float(None)
        assert result is None
    
    def test_parse_float_invalid_string(self, mapper):
        """Test that invalid string returns None."""
        result = mapper._parse_float('invalid')
        assert result is None
