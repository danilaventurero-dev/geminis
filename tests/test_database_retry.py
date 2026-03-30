"""
Unit tests for database retry logic with exponential backoff.

Tests retry behavior, exponential backoff, and error handling.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.exc import OperationalError, DBAPIError

from src.workflow.database_retry import (
    execute_with_retry,
    with_retry,
    DatabaseRetryError,
    RetryConfig,
    _is_transient_error
)


class TestExecuteWithRetry:
    """Test execute_with_retry function."""
    
    @pytest.mark.asyncio
    async def test_success_on_first_attempt(self):
        """Test successful operation on first attempt."""
        async def successful_operation():
            return "success"
        
        result = await execute_with_retry(
            successful_operation,
            operation_name="test operation"
        )
        
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_success_after_retry(self):
        """Test successful operation after transient failure."""
        call_count = 0
        
        async def flaky_operation():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise OperationalError("Connection failed", None, None)
            return "success"
        
        result = await execute_with_retry(
            flaky_operation,
            max_retries=3,
            base_delay=0.01,  # Fast for testing
            operation_name="flaky operation"
        )
        
        assert result == "success"
        assert call_count == 2
    
    @pytest.mark.asyncio
    async def test_failure_after_max_retries(self):
        """Test failure after exhausting all retries."""
        async def failing_operation():
            raise OperationalError("Connection failed", None, None)
        
        with pytest.raises(DatabaseRetryError) as exc_info:
            await execute_with_retry(
                failing_operation,
                max_retries=3,
                base_delay=0.01,
                operation_name="failing operation"
            )
        
        assert "failed after 3 attempts" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_exponential_backoff(self):
        """Test exponential backoff delay calculation."""
        call_times = []
        
        async def failing_operation():
            call_times.append(asyncio.get_event_loop().time())
            raise OperationalError("Connection failed", None, None)
        
        with pytest.raises(DatabaseRetryError):
            await execute_with_retry(
                failing_operation,
                max_retries=3,
                base_delay=0.1,
                max_delay=1.0,
                operation_name="test"
            )
        
        # Verify delays increase exponentially
        assert len(call_times) == 3
        
        # First retry: ~0.1s delay (2^0 * 0.1)
        delay1 = call_times[1] - call_times[0]
        assert 0.08 < delay1 < 0.15
        
        # Second retry: ~0.2s delay (2^1 * 0.1)
        delay2 = call_times[2] - call_times[1]
        assert 0.18 < delay2 < 0.25
    
    @pytest.mark.asyncio
    async def test_max_delay_cap(self):
        """Test that delay is capped at max_delay."""
        call_times = []
        
        async def failing_operation():
            call_times.append(asyncio.get_event_loop().time())
            raise OperationalError("Connection failed", None, None)
        
        with pytest.raises(DatabaseRetryError):
            await execute_with_retry(
                failing_operation,
                max_retries=5,
                base_delay=10.0,
                max_delay=0.2,  # Cap at 0.2s
                operation_name="test"
            )
        
        # All delays should be capped at max_delay
        for i in range(1, len(call_times)):
            delay = call_times[i] - call_times[i-1]
            assert delay <= 0.25  # Allow small margin
    
    @pytest.mark.asyncio
    async def test_non_transient_error_no_retry(self):
        """Test that non-transient errors are not retried."""
        call_count = 0
        
        async def operation_with_non_transient_error():
            nonlocal call_count
            call_count += 1
            # Simulate non-transient error (e.g., syntax error)
            raise OperationalError("Syntax error in SQL", None, None)
        
        with pytest.raises(DatabaseRetryError):
            await execute_with_retry(
                operation_with_non_transient_error,
                max_retries=3,
                base_delay=0.01,
                operation_name="test"
            )
        
        # Should only be called once (no retries for non-transient errors)
        assert call_count == 1
    
    @pytest.mark.asyncio
    async def test_with_args_and_kwargs(self):
        """Test operation with arguments."""
        async def operation_with_args(x, y, z=0):
            return x + y + z
        
        result = await execute_with_retry(
            operation_with_args,
            10, 20,
            z=5,
            operation_name="test"
        )
        
        assert result == 35


class TestIsTransientError:
    """Test _is_transient_error function."""
    
    def test_connection_errors(self):
        """Test detection of connection errors."""
        errors = [
            OperationalError("Connection refused", None, None),
            OperationalError("Lost connection to MySQL server", None, None),
            OperationalError("Can't connect to database", None, None),
            OperationalError("Connection reset by peer", None, None),
        ]
        
        for error in errors:
            assert _is_transient_error(error) is True
    
    def test_timeout_errors(self):
        """Test detection of timeout errors."""
        errors = [
            OperationalError("Connection timeout", None, None),
            OperationalError("Lock wait timeout exceeded", None, None),
        ]
        
        for error in errors:
            assert _is_transient_error(error) is True
    
    def test_deadlock_errors(self):
        """Test detection of deadlock errors."""
        error = OperationalError("Deadlock found when trying to get lock", None, None)
        assert _is_transient_error(error) is True
    
    def test_non_transient_errors(self):
        """Test detection of non-transient errors."""
        errors = [
            OperationalError("Syntax error in SQL statement", None, None),
            OperationalError("Table does not exist", None, None),
            OperationalError("Column not found", None, None),
        ]
        
        for error in errors:
            assert _is_transient_error(error) is False


class TestWithRetryDecorator:
    """Test with_retry decorator."""
    
    @pytest.mark.asyncio
    async def test_decorator_success(self):
        """Test decorator on successful operation."""
        @with_retry(max_retries=3, base_delay=0.01)
        async def successful_operation():
            return "success"
        
        result = await successful_operation()
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_decorator_with_retry(self):
        """Test decorator with retry."""
        call_count = 0
        
        @with_retry(max_retries=3, base_delay=0.01)
        async def flaky_operation():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise OperationalError("Connection failed", None, None)
            return "success"
        
        result = await flaky_operation()
        assert result == "success"
        assert call_count == 2
    
    @pytest.mark.asyncio
    async def test_decorator_with_custom_operation_name(self):
        """Test decorator with custom operation name."""
        @with_retry(max_retries=3, base_delay=0.01, operation_name="custom operation")
        async def operation():
            return "success"
        
        result = await operation()
        assert result == "success"


class TestRetryConfig:
    """Test RetryConfig class."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = RetryConfig()
        
        assert config.max_retries == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 30.0
        assert config.enabled is True
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = RetryConfig(
            max_retries=5,
            base_delay=2.0,
            max_delay=60.0,
            enabled=False
        )
        
        assert config.max_retries == 5
        assert config.base_delay == 2.0
        assert config.max_delay == 60.0
        assert config.enabled is False
    
    def test_from_dict(self):
        """Test creating config from dictionary."""
        config_dict = {
            'max_retries': 5,
            'base_delay': 2.0,
            'max_delay': 60.0,
            'enabled': False
        }
        
        config = RetryConfig.from_dict(config_dict)
        
        assert config.max_retries == 5
        assert config.base_delay == 2.0
        assert config.max_delay == 60.0
        assert config.enabled is False
    
    def test_from_dict_with_defaults(self):
        """Test creating config from partial dictionary."""
        config_dict = {'max_retries': 5}
        
        config = RetryConfig.from_dict(config_dict)
        
        assert config.max_retries == 5
        assert config.base_delay == 1.0  # Default
        assert config.max_delay == 30.0  # Default
        assert config.enabled is True  # Default
    
    def test_to_dict(self):
        """Test converting config to dictionary."""
        config = RetryConfig(
            max_retries=5,
            base_delay=2.0,
            max_delay=60.0,
            enabled=False
        )
        
        config_dict = config.to_dict()
        
        assert config_dict == {
            'max_retries': 5,
            'base_delay': 2.0,
            'max_delay': 60.0,
            'enabled': False
        }
