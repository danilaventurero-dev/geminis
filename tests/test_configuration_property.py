"""Property-based tests for Configuration Manager.

Feature: sports-betting-api-integration
"""

import pytest
from hypothesis import given, settings, strategies as st
from pydantic import ValidationError

from src.config_models import APIConfig, DatabaseConfig, LoggingConfig, Configuration


# Strategies for generating valid configuration data
valid_api_url_strategy = st.sampled_from([
    "https://api-football-v1.p.rapidapi.com/v3",
    "http://localhost:8000",
    "https://example.com/api",
])

valid_api_key_strategy = st.text(min_size=10, max_size=100, alphabet=st.characters(
    whitelist_categories=('Lu', 'Ll', 'Nd'),
    whitelist_characters='-_'
))

valid_host_strategy = st.sampled_from([
    "localhost",
    "127.0.0.1",
    "db.example.com",
    "192.168.1.100"
])

valid_database_name_strategy = st.text(
    min_size=1,
    max_size=50,
    alphabet=st.characters(whitelist_categories=('Ll', 'Nd'), whitelist_characters='_')
)

valid_log_level_strategy = st.sampled_from(['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'])
valid_log_format_strategy = st.sampled_from(['json', 'console'])


@settings(max_examples=100)
@given(
    api_url=valid_api_url_strategy,
    api_key=valid_api_key_strategy,
    connection_timeout=st.integers(min_value=1, max_value=60),
    read_timeout=st.integers(min_value=1, max_value=120),
    max_retries=st.integers(min_value=1, max_value=10),
    rate_limit=st.integers(min_value=1, max_value=1000),
    host=valid_host_strategy,
    port=st.integers(min_value=1, max_value=65535),
    database=valid_database_name_strategy,
    user=st.text(min_size=1, max_size=50),
    password=st.text(min_size=1, max_size=100),
    min_pool=st.integers(min_value=1, max_value=10),
    max_pool=st.integers(min_value=10, max_value=50),
    log_level=valid_log_level_strategy,
    log_format=valid_log_format_strategy,
)
def test_property_17_configuration_validation_with_valid_params(
    api_url, api_key, connection_timeout, read_timeout, max_retries, rate_limit,
    host, port, database, user, password, min_pool, max_pool,
    log_level, log_format
):
    """
    Feature: sports-betting-api-integration, Property 17: Configuration Validation
    
    **Validates: Requirements 8.2**
    
    For any configuration with all required parameters present and valid types,
    the system must successfully validate and load the configuration.
    """
    # Create configuration with all valid parameters
    config_data = {
        'api': {
            'api_url': api_url,
            'api_key': api_key,
            'connection_timeout': connection_timeout,
            'read_timeout': read_timeout,
            'max_retries': max_retries,
            'rate_limit_per_minute': rate_limit,
        },
        'database': {
            'host': host,
            'port': port,
            'database': database,
            'user': user,
            'password': password,
            'min_pool_size': min_pool,
            'max_pool_size': max_pool,
        },
        'logging': {
            'level': log_level,
            'format': log_format,
        }
    }
    
    # Configuration should validate successfully
    config = Configuration(**config_data)
    
    # Verify all fields are accessible
    assert config.api.api_url is not None
    assert config.api.api_key is not None
    assert config.database.host is not None
    assert config.database.database is not None
    assert config.logging.level in ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']


@settings(max_examples=100)
@given(
    missing_field=st.sampled_from([
        'api_url', 'api_key', 'host', 'database', 'user', 'password'
    ])
)
def test_property_17_configuration_validation_fails_with_missing_required_param(missing_field):
    """
    Feature: sports-betting-api-integration, Property 17: Configuration Validation
    
    **Validates: Requirements 8.2, 8.3**
    
    For any configuration missing a required parameter, the system must fail
    validation and refuse to start.
    """
    # Create a complete valid configuration
    config_data = {
        'api': {
            'api_url': 'https://api.example.com',
            'api_key': 'test-key-12345',
        },
        'database': {
            'host': 'localhost',
            'database': 'testdb',
            'user': 'testuser',
            'password': 'testpass',
        },
        'logging': {
            'level': 'INFO',
        }
    }
    
    # Remove the specified required field
    if missing_field in ['api_url', 'api_key']:
        del config_data['api'][missing_field]
    elif missing_field in ['host', 'database', 'user', 'password']:
        del config_data['database'][missing_field]
    
    # Configuration validation should fail
    with pytest.raises(ValidationError) as exc_info:
        Configuration(**config_data)
    
    # Verify the error mentions the missing field
    error_str = str(exc_info.value)
    assert missing_field in error_str or 'required' in error_str.lower()


@settings(max_examples=100)
@given(
    invalid_type_field=st.sampled_from([
        ('connection_timeout', 'not-a-number'),
        ('port', 'not-a-number'),
        ('max_retries', -5),
        ('port', 70000),  # Out of valid range
        ('min_pool_size', 0),  # Below minimum
    ])
)
def test_property_17_configuration_validation_fails_with_invalid_types(invalid_type_field):
    """
    Feature: sports-betting-api-integration, Property 17: Configuration Validation
    
    **Validates: Requirements 8.2**
    
    For any configuration with invalid types or values, the system must fail
    validation with a clear error message.
    """
    field_name, invalid_value = invalid_type_field
    
    # Create a base valid configuration
    config_data = {
        'api': {
            'api_url': 'https://api.example.com',
            'api_key': 'test-key-12345',
            'connection_timeout': 5,
            'max_retries': 5,
        },
        'database': {
            'host': 'localhost',
            'port': 5432,
            'database': 'testdb',
            'user': 'testuser',
            'password': 'testpass',
            'min_pool_size': 5,
        },
        'logging': {
            'level': 'INFO',
        }
    }
    
    # Inject the invalid value
    if field_name in ['connection_timeout', 'max_retries']:
        config_data['api'][field_name] = invalid_value
    elif field_name in ['port', 'min_pool_size']:
        config_data['database'][field_name] = invalid_value
    
    # Configuration validation should fail
    with pytest.raises((ValidationError, ValueError, TypeError)):
        Configuration(**config_data)


@settings(max_examples=50)
@given(
    custom_timeout=st.integers(min_value=1, max_value=300)
)
def test_property_17_custom_timeout_configuration(custom_timeout):
    """
    Feature: sports-betting-api-integration, Property 17: Configuration Validation
    
    **Validates: Requirements 8.4**
    
    Where a custom timeout is configured, the system must accept and store
    that value for use instead of the default.
    """
    config_data = {
        'api': {
            'api_url': 'https://api.example.com',
            'api_key': 'test-key-12345',
            'read_timeout': custom_timeout,
        },
        'database': {
            'host': 'localhost',
            'database': 'testdb',
            'user': 'testuser',
            'password': 'testpass',
        },
        'logging': {
            'level': 'INFO',
        }
    }
    
    config = Configuration(**config_data)
    
    # Verify custom timeout is stored correctly
    assert config.api.read_timeout == custom_timeout
    assert config.api.read_timeout != 30  # Not the default unless randomly generated as 30
