"""
Property-based tests for DataMapper.

These tests verify universal properties of data transformation using Hypothesis
to generate a wide range of test inputs.

Feature: sports-betting-api-integration
Requirements: 5.1, 5.2, 5.3, 5.4
"""

import pytest
from datetime import datetime, timezone
from hypothesis import given, settings, strategies as st, assume
import re

from src.data_mapper import DataMapper, DataMapperError


# Strategies for generating test data
valid_name_strategy = st.text(
    min_size=1,
    max_size=100,
    alphabet=st.characters(blacklist_categories=('Cs', 'Cc'))
).filter(lambda x: x.strip())  # Ensure not just whitespace

iso8601_date_strategy = st.datetimes(
    min_value=datetime(2000, 1, 1),
    max_value=datetime(2030, 12, 31),
    timezones=st.just(timezone.utc)
).map(lambda dt: dt.isoformat())


class TestFieldExtractionAndValidation:
    """
    Property 9: Data Transformation Field Extraction and Validation
    
    **Validates: Requirements 5.1, 5.4**
    
    For any API response, the Data Mapper must extract all required fields and
    validate that all mandatory fields are present before returning the transformed
    entity, rejecting any response missing required fields.
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        league_id=st.integers(min_value=1, max_value=999999),
        name=valid_name_strategy,
        country=valid_name_strategy,
        season=st.integers(min_value=2000, max_value=2030),
    )
    def test_property_9_league_field_extraction(self, league_id, name, country, season):
        """
        Feature: sports-betting-api-integration, Property 9: Data Transformation Field Extraction and Validation
        
        Test that all required league fields are extracted and validated.
        """
        mapper = DataMapper()
        api_data = {
            'league': {
                'id': league_id,
                'name': name,
                'country': country,
                'season': season
            }
        }
        
        league = mapper.map_league(api_data)
        
        # Verify all required fields are present and extracted
        assert league.external_id == league_id
        assert league.name is not None and len(league.name) > 0
        assert league.country is not None and len(league.country) > 0
        assert league.season == season
        assert league.id is not None
        assert league.created_at is not None
        assert league.updated_at is not None
    
    @settings(max_examples=100, deadline=None)
    @given(
        fixture_id=st.integers(min_value=1, max_value=999999),
        date_str=iso8601_date_strategy,
        home_team=valid_name_strategy,
        away_team=valid_name_strategy,
        league_name=valid_name_strategy,
        status=st.sampled_from(['NS', 'LIVE', 'FT', 'CANC', 'POSTP']),
    )
    def test_property_9_match_field_extraction(
        self, fixture_id, date_str, home_team, away_team, league_name, status
    ):
        """
        Feature: sports-betting-api-integration, Property 9: Data Transformation Field Extraction and Validation
        
        Test that all required match fields are extracted and validated.
        """
        mapper = DataMapper()
        api_data = {
            'fixture': {
                'id': fixture_id,
                'date': date_str,
                'status': {'short': status}
            },
            'league': {
                'id': 39,
                'name': league_name
            },
            'teams': {
                'home': {'id': 33, 'name': home_team},
                'away': {'id': 34, 'name': away_team}
            }
        }
        
        match = mapper.map_match(api_data)
        
        # Verify all required fields are present and extracted
        assert match.external_id == fixture_id
        assert match.home_team is not None and len(match.home_team) > 0
        assert match.away_team is not None and len(match.away_team) > 0
        assert match.league_name is not None and len(match.league_name) > 0
        assert match.status == status
        assert match.fecha is not None
        assert match.id is not None
    
    @settings(max_examples=50, deadline=None)
    @given(
        league_id=st.integers(min_value=1, max_value=999999),
        name=valid_name_strategy,
        country=valid_name_strategy,
        # Intentionally omit season
    )
    def test_property_9_rejects_missing_required_field(self, league_id, name, country):
        """
        Feature: sports-betting-api-integration, Property 9: Data Transformation Field Extraction and Validation
        
        Test that transformation is rejected when required field is missing.
        """
        mapper = DataMapper()
        api_data = {
            'league': {
                'id': league_id,
                'name': name,
                'country': country,
                # Missing 'season'
            }
        }
        
        # Should raise DataMapperError due to missing required field
        with pytest.raises(DataMapperError):
            mapper.map_league(api_data)


class TestNameNormalization:
    """
    Property 10: Name Normalization
    
    **Validates: Requirements 5.2**
    
    For any team or player name containing extra whitespace or inconsistent
    capitalization, the Data Mapper must normalize it to a standard format
    (single spaces, consistent capitalization).
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        name=st.text(min_size=1, max_size=100, alphabet=st.characters(whitelist_categories=('L', 'Zs')))
    )
    def test_property_10_name_normalization(self, name):
        """
        Feature: sports-betting-api-integration, Property 10: Name Normalization
        
        Test that names are normalized to remove extra whitespace and apply consistent capitalization.
        """
        mapper = DataMapper()
        # Skip if name is only whitespace
        assume(name.strip())
        
        normalized = mapper._normalize_name(name)
        
        # Property 1: No leading or trailing whitespace
        assert normalized == normalized.strip()
        
        # Property 2: No multiple consecutive spaces
        assert '  ' not in normalized
        assert '\t' not in normalized
        assert '\n' not in normalized
        
        # Property 3: Result is not empty if input had non-whitespace characters
        if name.strip():
            assert len(normalized) > 0
        
        # Property 4: Title case is applied (first letter of each word is uppercase)
        words = normalized.split()
        for word in words:
            if len(word) > 0 and word[0].isalpha():
                # Check if the character has an uppercase form
                if word[0].upper() != word[0].lower():
                    assert word[0].isupper(), f"First letter of '{word}' should be uppercase"
    
    @settings(max_examples=100, deadline=None)
    @given(
        base_name=st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L',))),
        extra_spaces=st.integers(min_value=1, max_value=5),
    )
    def test_property_10_multiple_spaces_normalized(self, base_name, extra_spaces):
        """
        Feature: sports-betting-api-integration, Property 10: Name Normalization
        
        Test that multiple spaces are reduced to single space.
        """
        mapper = DataMapper()
        assume(base_name.strip())
        
        # Create name with multiple spaces
        name_with_spaces = base_name + (' ' * extra_spaces) + base_name
        
        normalized = mapper._normalize_name(name_with_spaces)
        
        # Should have exactly one space between the two parts
        assert '  ' not in normalized
        parts = normalized.split()
        assert len(parts) == 2


class TestISO8601DateConversion:
    """
    Property 11: ISO 8601 Date Conversion
    
    **Validates: Requirements 5.3**
    
    For any date or datetime value in the API response, the Data Mapper must
    convert it to ISO 8601 format (YYYY-MM-DDTHH:MM:SSZ in UTC).
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        dt=st.datetimes(
            min_value=datetime(2000, 1, 1),
            max_value=datetime(2030, 12, 31),
            timezones=st.just(timezone.utc)
        )
    )
    def test_property_11_iso8601_conversion(self, dt):
        """
        Feature: sports-betting-api-integration, Property 11: ISO 8601 Date Conversion
        
        Test that dates are converted to ISO 8601 format in UTC.
        """
        mapper = DataMapper()
        # Convert datetime to ISO string
        iso_string = dt.isoformat()
        
        # Parse it back
        parsed = mapper._parse_iso8601_date(iso_string)
        
        # Property 1: Result is a datetime object
        assert isinstance(parsed, datetime)
        
        # Property 2: Result has UTC timezone
        assert parsed.tzinfo == timezone.utc
        
        # Property 3: Date components match (allowing for timezone conversion)
        assert parsed.year == dt.year
        assert parsed.month == dt.month
        assert parsed.day == dt.day
    
    @settings(max_examples=100, deadline=None)
    @given(
        year=st.integers(min_value=2000, max_value=2030),
        month=st.integers(min_value=1, max_value=12),
        day=st.integers(min_value=1, max_value=28),  # Safe for all months
        hour=st.integers(min_value=0, max_value=23),
        minute=st.integers(min_value=0, max_value=59),
        second=st.integers(min_value=0, max_value=59),
    )
    def test_property_11_iso8601_format_validation(
        self, year, month, day, hour, minute, second
    ):
        """
        Feature: sports-betting-api-integration, Property 11: ISO 8601 Date Conversion
        
        Test that various ISO 8601 formats are correctly parsed.
        """
        mapper = DataMapper()
        # Create ISO 8601 string
        iso_string = f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{second:02d}+00:00"
        
        parsed = mapper._parse_iso8601_date(iso_string)
        
        # Verify all components
        assert parsed.year == year
        assert parsed.month == month
        assert parsed.day == day
        assert parsed.hour == hour
        assert parsed.minute == minute
        assert parsed.second == second
        assert parsed.tzinfo == timezone.utc
    
    @settings(max_examples=50, deadline=None)
    @given(
        dt=st.datetimes(
            min_value=datetime(2000, 1, 1),
            max_value=datetime(2030, 12, 31),
            timezones=st.just(timezone.utc)
        )
    )
    def test_property_11_z_suffix_handling(self, dt):
        """
        Feature: sports-betting-api-integration, Property 11: ISO 8601 Date Conversion
        
        Test that Z suffix (Zulu time) is correctly handled.
        """
        mapper = DataMapper()
        # Create ISO string with Z suffix
        iso_string = dt.strftime('%Y-%m-%dT%H:%M:%S') + 'Z'
        
        parsed = mapper._parse_iso8601_date(iso_string)
        
        # Should be in UTC
        assert parsed.tzinfo == timezone.utc
        assert parsed.year == dt.year
        assert parsed.month == dt.month
        assert parsed.day == dt.day


class TestUniqueIdentifierAssignment:
    """
    Property 12: Unique Identifier Assignment
    
    **Validates: Requirements 5.6**
    
    For any set of entities transformed in a single operation, each entity must
    be assigned a unique UUID identifier with no duplicates within the set.
    """
    
    @settings(max_examples=50, deadline=None)
    @given(
        count=st.integers(min_value=2, max_value=20),
        base_id=st.integers(min_value=1, max_value=999999),
    )
    def test_property_12_unique_identifiers(self, count, base_id):
        """
        Feature: sports-betting-api-integration, Property 12: Unique Identifier Assignment
        
        Test that multiple entities get unique UUIDs.
        """
        mapper = DataMapper()
        leagues = []
        
        for i in range(count):
            api_data = {
                'league': {
                    'id': base_id + i,
                    'name': f'League {i}',
                    'country': 'England',
                    'season': 2023
                }
            }
            league = mapper.map_league(api_data)
            leagues.append(league)
        
        # Extract all UUIDs
        uuids = [league.id for league in leagues]
        
        # Property: All UUIDs are unique
        assert len(uuids) == len(set(uuids)), "All UUIDs should be unique"
        
        # Property: All UUIDs are not None
        assert all(uuid is not None for uuid in uuids)
