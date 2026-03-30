"""Configuration data models using Pydantic for validation."""

from pydantic import BaseModel, Field, field_validator
from typing import Optional


class APIConfig(BaseModel):
    """Configuration for API-Football external API."""
    
    api_url: str = Field(..., description="Base URL for API-Football")
    api_key: str = Field(..., description="Authentication token for API")
    connection_timeout: int = Field(default=5, ge=1, description="Connection timeout in seconds")
    read_timeout: int = Field(default=30, ge=1, description="Read timeout in seconds")
    max_retries: int = Field(default=5, ge=1, le=10, description="Maximum number of retry attempts")
    rate_limit_per_minute: int = Field(default=100, ge=1, description="Maximum requests per minute")
    
    @field_validator('api_url')
    @classmethod
    def validate_api_url(cls, v: str) -> str:
        """Ensure API URL is not empty and uses HTTPS."""
        if not v:
            raise ValueError("API URL cannot be empty")
        if not v.startswith(('http://', 'https://')):
            raise ValueError("API URL must start with http:// or https://")
        return v.rstrip('/')
    
    @field_validator('api_key')
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        """Ensure API key is not empty."""
        if not v or not v.strip():
            raise ValueError("API key cannot be empty")
        return v.strip()


class DatabaseConfig(BaseModel):
    """Configuration for PostgreSQL database."""
    
    host: str = Field(..., description="Database host")
    port: int = Field(default=5432, ge=1, le=65535, description="Database port")
    database: str = Field(..., description="Database name")
    user: str = Field(..., description="Database user")
    password: str = Field(..., description="Database password")
    min_pool_size: int = Field(default=5, ge=1, description="Minimum connection pool size")
    max_pool_size: int = Field(default=20, ge=1, description="Maximum connection pool size")
    query_timeout: int = Field(default=30, ge=1, description="Query timeout in seconds")
    
    @field_validator('host')
    @classmethod
    def validate_host(cls, v: str) -> str:
        """Ensure host is not empty."""
        if not v or not v.strip():
            raise ValueError("Database host cannot be empty")
        return v.strip()
    
    @field_validator('database', 'user')
    @classmethod
    def validate_not_empty(cls, v: str) -> str:
        """Ensure field is not empty."""
        if not v or not v.strip():
            raise ValueError("Field cannot be empty")
        return v.strip()
    
    @field_validator('max_pool_size')
    @classmethod
    def validate_pool_sizes(cls, v: int, info) -> int:
        """Ensure max pool size is greater than or equal to min pool size."""
        if 'min_pool_size' in info.data and v < info.data['min_pool_size']:
            raise ValueError("max_pool_size must be >= min_pool_size")
        return v


class LoggingConfig(BaseModel):
    """Configuration for structured logging."""
    
    level: str = Field(default="INFO", description="Logging level")
    format: str = Field(default="json", description="Log format (json or console)")
    log_file: Optional[str] = Field(default=None, description="Path to log file")
    max_file_size_mb: int = Field(default=100, ge=1, description="Maximum log file size in MB")
    backup_count: int = Field(default=5, ge=0, description="Number of backup log files to keep")
    
    @field_validator('level')
    @classmethod
    def validate_level(cls, v: str) -> str:
        """Ensure logging level is valid."""
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(f"Logging level must be one of {valid_levels}")
        return v_upper
    
    @field_validator('format')
    @classmethod
    def validate_format(cls, v: str) -> str:
        """Ensure log format is valid."""
        valid_formats = ['json', 'console']
        v_lower = v.lower()
        if v_lower not in valid_formats:
            raise ValueError(f"Log format must be one of {valid_formats}")
        return v_lower


class Configuration(BaseModel):
    """Complete system configuration."""
    
    api: APIConfig
    database: DatabaseConfig
    logging: LoggingConfig
