"""Configuration Manager for loading and validating system configuration."""

import os
import yaml
from pathlib import Path
from typing import Optional, Dict, Any
from pydantic import ValidationError
from dotenv import load_dotenv

from src.config_models import Configuration, APIConfig, DatabaseConfig, LoggingConfig


class ConfigurationError(Exception):
    """Raised when configuration is invalid or missing required parameters."""
    pass


class ConfigurationManager:
    """Manages loading and validation of system configuration.
    
    Configuration is loaded from YAML file and environment variables.
    Environment variables take priority over file configuration.
    """
    
    _instance: Optional['ConfigurationManager'] = None
    _config: Optional[Configuration] = None
    
    def __new__(cls):
        """Implement singleton pattern."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @classmethod
    def load(cls, config_file: Optional[str] = None) -> 'ConfigurationManager':
        """Load configuration from file and environment variables.
        
        Args:
            config_file: Path to YAML configuration file. If None, looks for
                        'config/config.yaml' in the project root.
        
        Returns:
            ConfigurationManager instance with loaded configuration.
        
        Raises:
            ConfigurationError: If configuration is invalid or missing required parameters.
        """
        instance = cls()
        
        # Load environment variables from .env file
        load_dotenv()
        
        # Load from file
        file_config = instance._load_from_file(config_file)
        
        # Override with environment variables
        merged_config = instance._merge_with_env_vars(file_config)
        
        # Validate configuration
        try:
            instance._config = Configuration(**merged_config)
        except ValidationError as e:
            error_messages = []
            for error in e.errors():
                field = '.'.join(str(loc) for loc in error['loc'])
                message = error['msg']
                error_messages.append(f"{field}: {message}")
            
            raise ConfigurationError(
                f"Configuration validation failed:\n" + "\n".join(error_messages)
            )
        
        return instance
    
    def _load_from_file(self, config_file: Optional[str]) -> Dict[str, Any]:
        """Load configuration from YAML file.
        
        Args:
            config_file: Path to YAML configuration file.
        
        Returns:
            Dictionary with configuration data.
        
        Raises:
            ConfigurationError: If file cannot be read or parsed.
        """
        if config_file is None:
            config_file = 'config/config.yaml'
        
        config_path = Path(config_file)
        
        if not config_path.exists():
            # Return empty dict if file doesn't exist - env vars might provide all config
            return {}
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                return data if data is not None else {}
        except yaml.YAMLError as e:
            raise ConfigurationError(f"Failed to parse YAML configuration file: {e}")
        except Exception as e:
            raise ConfigurationError(f"Failed to read configuration file: {e}")
    
    def _merge_with_env_vars(self, file_config: Dict[str, Any]) -> Dict[str, Any]:
        """Merge file configuration with environment variables.
        
        Environment variables take priority over file configuration.
        
        Environment variable naming convention:
        - API_URL, API_KEY, API_CONNECTION_TIMEOUT, API_READ_TIMEOUT, 
          API_MAX_RETRIES, API_RATE_LIMIT_PER_MINUTE
        - DB_HOST, DB_PORT, DB_DATABASE, DB_USER, DB_PASSWORD,
          DB_MIN_POOL_SIZE, DB_MAX_POOL_SIZE, DB_QUERY_TIMEOUT
        - LOG_LEVEL, LOG_FORMAT, LOG_FILE, LOG_MAX_FILE_SIZE_MB, LOG_BACKUP_COUNT
        
        Args:
            file_config: Configuration loaded from file.
        
        Returns:
            Merged configuration dictionary.
        """
        # Start with file config
        merged = {
            'api': file_config.get('api', {}),
            'database': file_config.get('database', {}),
            'logging': file_config.get('logging', {})
        }
        
        # API configuration from environment
        if os.getenv('API_URL'):
            merged['api']['api_url'] = os.getenv('API_URL')
        if os.getenv('API_KEY'):
            merged['api']['api_key'] = os.getenv('API_KEY')
        if os.getenv('API_CONNECTION_TIMEOUT'):
            merged['api']['connection_timeout'] = int(os.getenv('API_CONNECTION_TIMEOUT'))
        if os.getenv('API_READ_TIMEOUT'):
            merged['api']['read_timeout'] = int(os.getenv('API_READ_TIMEOUT'))
        if os.getenv('API_MAX_RETRIES'):
            merged['api']['max_retries'] = int(os.getenv('API_MAX_RETRIES'))
        if os.getenv('API_RATE_LIMIT_PER_MINUTE'):
            merged['api']['rate_limit_per_minute'] = int(os.getenv('API_RATE_LIMIT_PER_MINUTE'))
        
        # Database configuration from environment
        if os.getenv('DB_HOST'):
            merged['database']['host'] = os.getenv('DB_HOST')
        if os.getenv('DB_PORT'):
            merged['database']['port'] = int(os.getenv('DB_PORT'))
        if os.getenv('DB_DATABASE'):
            merged['database']['database'] = os.getenv('DB_DATABASE')
        if os.getenv('DB_USER'):
            merged['database']['user'] = os.getenv('DB_USER')
        if os.getenv('DB_PASSWORD'):
            merged['database']['password'] = os.getenv('DB_PASSWORD')
        if os.getenv('DB_MIN_POOL_SIZE'):
            merged['database']['min_pool_size'] = int(os.getenv('DB_MIN_POOL_SIZE'))
        if os.getenv('DB_MAX_POOL_SIZE'):
            merged['database']['max_pool_size'] = int(os.getenv('DB_MAX_POOL_SIZE'))
        if os.getenv('DB_QUERY_TIMEOUT'):
            merged['database']['query_timeout'] = int(os.getenv('DB_QUERY_TIMEOUT'))
        
        # Logging configuration from environment
        if os.getenv('LOG_LEVEL'):
            merged['logging']['level'] = os.getenv('LOG_LEVEL')
        if os.getenv('LOG_FORMAT'):
            merged['logging']['format'] = os.getenv('LOG_FORMAT')
        if os.getenv('LOG_FILE'):
            merged['logging']['log_file'] = os.getenv('LOG_FILE')
        if os.getenv('LOG_MAX_FILE_SIZE_MB'):
            merged['logging']['max_file_size_mb'] = int(os.getenv('LOG_MAX_FILE_SIZE_MB'))
        if os.getenv('LOG_BACKUP_COUNT'):
            merged['logging']['backup_count'] = int(os.getenv('LOG_BACKUP_COUNT'))
        
        return merged
    
    def get_api_config(self) -> APIConfig:
        """Get API configuration.
        
        Returns:
            APIConfig instance.
        
        Raises:
            ConfigurationError: If configuration has not been loaded.
        """
        if self._config is None:
            raise ConfigurationError("Configuration has not been loaded. Call load() first.")
        return self._config.api
    
    def get_database_config(self) -> DatabaseConfig:
        """Get database configuration.
        
        Returns:
            DatabaseConfig instance.
        
        Raises:
            ConfigurationError: If configuration has not been loaded.
        """
        if self._config is None:
            raise ConfigurationError("Configuration has not been loaded. Call load() first.")
        return self._config.database
    
    def get_logging_config(self) -> LoggingConfig:
        """Get logging configuration.
        
        Returns:
            LoggingConfig instance.
        
        Raises:
            ConfigurationError: If configuration has not been loaded.
        """
        if self._config is None:
            raise ConfigurationError("Configuration has not been loaded. Call load() first.")
        return self._config.logging
    
    @property
    def config(self) -> Configuration:
        """Get complete configuration.
        
        Returns:
            Configuration instance.
        
        Raises:
            ConfigurationError: If configuration has not been loaded.
        """
        if self._config is None:
            raise ConfigurationError("Configuration has not been loaded. Call load() first.")
        return self._config
