"""Unit tests for ConfigurationManager.

Feature: sports-betting-api-integration
Requirements: 8.1, 8.2, 8.3
"""

import os
import pytest
import tempfile
from pathlib import Path

from src.configuration_manager import ConfigurationManager, ConfigurationError


@pytest.fixture
def temp_config_file():
    """Create a temporary config file for testing."""
    config_content = """
api:
  api_url: "https://api-football-test.com"
  api_key: "test-api-key-from-file"
  connection_timeout: 10
  read_timeout: 60

database:
  host: "db.test.com"
  port: 5433
  database: "test_db"
  user: "test_user"
  password: "test_password"
  min_pool_size: 3
  max_pool_size: 15

logging:
  level: "DEBUG"
  format: "console"
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(config_content)
        temp_path = f.name
    
    yield temp_path
    
    # Cleanup
    Path(temp_path).unlink(missing_ok=True)


@pytest.fixture
def clean_env():
    """Clean environment variables before and after test."""
    # Store original env vars
    original_env = {}
    env_vars = [
        'API_URL', 'API_KEY', 'API_CONNECTION_TIMEOUT', 'API_READ_TIMEOUT',
        'API_MAX_RETRIES', 'API_RATE_LIMIT_PER_MINUTE',
        'DB_HOST', 'DB_PORT', 'DB_DATABASE', 'DB_USER', 'DB_PASSWORD',
        'DB_MIN_POOL_SIZE', 'DB_MAX_POOL_SIZE', 'DB_QUERY_TIMEOUT',
        'LOG_LEVEL', 'LOG_FORMAT', 'LOG_FILE', 'LOG_MAX_FILE_SIZE_MB', 'LOG_BACKUP_COUNT'
    ]
    
    for var in env_vars:
        if var in os.environ:
            original_env[var] = os.environ[var]
            del os.environ[var]
    
    yield
    
    # Restore original env vars
    for var in env_vars:
        if var in os.environ:
            del os.environ[var]
    for var, value in original_env.items():
        os.environ[var] = value
    
    # Reset singleton
    ConfigurationManager._instance = None
    ConfigurationManager._config = None


def test_load_from_yaml_file(temp_config_file, clean_env):
    """Test loading configuration from YAML file.
    
    Requirements: 8.1, 8.2
    """
    manager = ConfigurationManager.load(temp_config_file)
    
    # Verify API config
    api_config = manager.get_api_config()
    assert api_config.api_url == "https://api-football-test.com"
    assert api_config.api_key == "test-api-key-from-file"
    assert api_config.connection_timeout == 10
    assert api_config.read_timeout == 60
    
    # Verify database config
    db_config = manager.get_database_config()
    assert db_config.host == "db.test.com"
    assert db_config.port == 5433
    assert db_config.database == "test_db"
    assert db_config.user == "test_user"
    assert db_config.password == "test_password"
    assert db_config.min_pool_size == 3
    assert db_config.max_pool_size == 15
    
    # Verify logging config
    log_config = manager.get_logging_config()
    assert log_config.level == "DEBUG"
    assert log_config.format == "console"


def test_load_from_environment_variables(clean_env):
    """Test loading configuration from environment variables.
    
    Requirements: 8.1, 8.2
    """
    # Set environment variables
    os.environ['API_URL'] = 'https://api-from-env.com'
    os.environ['API_KEY'] = 'env-api-key-12345'
    os.environ['API_CONNECTION_TIMEOUT'] = '15'
    os.environ['DB_HOST'] = 'env-db-host'
    os.environ['DB_PORT'] = '5434'
    os.environ['DB_DATABASE'] = 'env_database'
    os.environ['DB_USER'] = 'env_user'
    os.environ['DB_PASSWORD'] = 'env_password'
    os.environ['LOG_LEVEL'] = 'WARNING'
    
    manager = ConfigurationManager.load()
    
    # Verify API config from env
    api_config = manager.get_api_config()
    assert api_config.api_url == "https://api-from-env.com"
    assert api_config.api_key == "env-api-key-12345"
    assert api_config.connection_timeout == 15
    
    # Verify database config from env
    db_config = manager.get_database_config()
    assert db_config.host == "env-db-host"
    assert db_config.port == 5434
    assert db_config.database == "env_database"
    assert db_config.user == "env_user"
    assert db_config.password == "env_password"
    
    # Verify logging config from env
    log_config = manager.get_logging_config()
    assert log_config.level == "WARNING"


def test_environment_variables_override_file_config(temp_config_file, clean_env):
    """Test that environment variables override file configuration.
    
    Requirements: 8.1, 8.2, 8.3
    """
    # Set some environment variables
    os.environ['API_KEY'] = 'override-api-key'
    os.environ['DB_HOST'] = 'override-db-host'
    os.environ['LOG_LEVEL'] = 'ERROR'
    
    manager = ConfigurationManager.load(temp_config_file)
    
    # Verify env vars override file values
    api_config = manager.get_api_config()
    assert api_config.api_key == "override-api-key"  # From env
    assert api_config.api_url == "https://api-football-test.com"  # From file
    
    db_config = manager.get_database_config()
    assert db_config.host == "override-db-host"  # From env
    assert db_config.port == 5433  # From file
    
    log_config = manager.get_logging_config()
    assert log_config.level == "ERROR"  # From env
    assert log_config.format == "console"  # From file


def test_failure_with_missing_required_parameter(clean_env):
    """Test that system fails when required parameter is missing.
    
    Requirements: 8.2, 8.3
    """
    # Set only partial configuration (missing required fields)
    os.environ['API_URL'] = 'https://api.example.com'
    # Missing API_KEY
    os.environ['DB_HOST'] = 'localhost'
    # Missing DB_DATABASE, DB_USER, DB_PASSWORD
    
    with pytest.raises(ConfigurationError) as exc_info:
        # Use a non-existent config file to ensure we only use env vars
        ConfigurationManager.load('nonexistent_config.yaml')
    
    # Verify error message mentions validation failure
    assert "validation failed" in str(exc_info.value).lower() or "required" in str(exc_info.value).lower()


def test_failure_with_invalid_yaml(clean_env):
    """Test that system fails gracefully with invalid YAML.
    
    Requirements: 8.2
    """
    # Create invalid YAML file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write("invalid: yaml: content: [[[")
        temp_path = f.name
    
    try:
        with pytest.raises(ConfigurationError) as exc_info:
            ConfigurationManager.load(temp_path)
        
        assert "parse" in str(exc_info.value).lower() or "yaml" in str(exc_info.value).lower()
    finally:
        Path(temp_path).unlink(missing_ok=True)


def test_singleton_pattern(temp_config_file, clean_env):
    """Test that ConfigurationManager implements singleton pattern.
    
    Requirements: 8.1
    """
    manager1 = ConfigurationManager.load(temp_config_file)
    manager2 = ConfigurationManager()
    
    # Both should be the same instance
    assert manager1 is manager2
    
    # Both should have access to the same config
    assert manager1.get_api_config().api_key == manager2.get_api_config().api_key


def test_get_config_before_load_raises_error(clean_env):
    """Test that accessing config before load raises error.
    
    Requirements: 8.2
    """
    manager = ConfigurationManager()
    
    with pytest.raises(ConfigurationError) as exc_info:
        manager.get_api_config()
    
    assert "not been loaded" in str(exc_info.value).lower()


def test_load_with_nonexistent_file_uses_env_vars(clean_env):
    """Test that system can load from env vars when file doesn't exist.
    
    Requirements: 8.1, 8.2
    """
    # Set complete configuration via env vars
    os.environ['API_URL'] = 'https://api.example.com'
    os.environ['API_KEY'] = 'test-key-12345'
    os.environ['DB_HOST'] = 'localhost'
    os.environ['DB_DATABASE'] = 'testdb'
    os.environ['DB_USER'] = 'testuser'
    os.environ['DB_PASSWORD'] = 'testpass'
    
    # Load with non-existent file path
    manager = ConfigurationManager.load('nonexistent/config.yaml')
    
    # Should successfully load from env vars
    api_config = manager.get_api_config()
    assert api_config.api_url == 'https://api.example.com'
    assert api_config.api_key == 'test-key-12345'


def test_default_values_are_applied(clean_env):
    """Test that default values are applied for optional parameters.
    
    Requirements: 8.1, 8.2
    """
    # Set only required parameters
    os.environ['API_URL'] = 'https://api.example.com'
    os.environ['API_KEY'] = 'test-key-12345'
    os.environ['DB_HOST'] = 'localhost'
    os.environ['DB_DATABASE'] = 'testdb'
    os.environ['DB_USER'] = 'testuser'
    os.environ['DB_PASSWORD'] = 'testpass'
    
    manager = ConfigurationManager.load()
    
    # Verify defaults are applied
    api_config = manager.get_api_config()
    assert api_config.connection_timeout == 5  # Default
    assert api_config.read_timeout == 30  # Default
    assert api_config.max_retries == 5  # Default
    
    db_config = manager.get_database_config()
    assert db_config.port == 5432  # Default
    assert db_config.min_pool_size == 5  # Default
    assert db_config.max_pool_size == 20  # Default
    
    log_config = manager.get_logging_config()
    assert log_config.level == "INFO"  # Default
    assert log_config.format == "json"  # Default


def test_config_property_access(temp_config_file, clean_env):
    """Test accessing complete configuration via config property.
    
    Requirements: 8.1
    """
    manager = ConfigurationManager.load(temp_config_file)
    
    # Access via property
    config = manager.config
    
    assert config.api.api_url == "https://api-football-test.com"
    assert config.database.host == "db.test.com"
    assert config.logging.level == "DEBUG"


def test_url_normalization(clean_env):
    """Test that API URL is normalized (trailing slash removed).
    
    Requirements: 8.1
    """
    os.environ['API_URL'] = 'https://api.example.com/'  # With trailing slash
    os.environ['API_KEY'] = 'test-key-12345'
    os.environ['DB_HOST'] = 'localhost'
    os.environ['DB_DATABASE'] = 'testdb'
    os.environ['DB_USER'] = 'testuser'
    os.environ['DB_PASSWORD'] = 'testpass'
    
    manager = ConfigurationManager.load()
    api_config = manager.get_api_config()
    
    # Trailing slash should be removed
    assert api_config.api_url == 'https://api.example.com'
    assert not api_config.api_url.endswith('/')
