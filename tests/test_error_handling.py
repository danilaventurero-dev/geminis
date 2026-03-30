"""
Unit tests for error handling utilities.

These tests verify retry logic with exponential backoff, circuit breaker pattern,
and error logging with stack traces.

Requirements: 3.5, 6.1, 6.4
"""

import pytest
import asyncio
import time
from unittest.mock import AsyncMock, patch, MagicMock

from src.error_handling import (
    retry_with_backoff,
    CircuitBreaker,
    CircuitState,
    CircuitBreakerError,
    log_error_with_context,
)


class TestRetryWithBackoff:
    """Test retry decorator with exponential backoff."""
    
    @pytest.mark.asyncio
    async def test_retry_succeeds_on_first_attempt(self):
        """Test that function succeeds without retry if no error."""
        call_count = 0
        
        @retry_with_backoff(max_retries=3)
        async def successful_function():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = await successful_function()
        
        assert result == "success"
        assert call_count == 1
    
    @pytest.mark.asyncio
    async def test_retry_succeeds_after_failures(self):
        """Test that function retries and eventually succeeds."""
        call_count = 0
        
        @retry_with_backoff(max_retries=5, base_delay=0.1)
        async def failing_then_success():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary error")
            return "success"
        
        result = await failing_then_success()
        
        assert result == "success"
        assert call_count == 3
    
    @pytest.mark.asyncio
    async def test_retry_exhausted_raises_exception(self):
        """Test that exception is raised when retries are exhausted."""
        @retry_with_backoff(max_retries=3, base_delay=0.1)
        async def always_failing():
            raise ValueError("Permanent error")
        
        with pytest.raises(ValueError) as exc_info:
            await always_failing()
        
        assert "Permanent error" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_retry_with_exponential_backoff(self):
        """Test that delays follow exponential backoff pattern."""
        call_times = []
        
        @retry_with_backoff(max_retries=4, base_delay=0.1, jitter=False)
        async def failing_function():
            call_times.append(time.time())
            raise ValueError("Error")
        
        with pytest.raises(ValueError):
            await failing_function()
        
        # Check that delays increase exponentially
        assert len(call_times) == 4
        
        # Calculate delays between calls
        delays = [call_times[i+1] - call_times[i] for i in range(len(call_times) - 1)]
        
        # Delays should be approximately: 0.1s, 0.2s, 0.4s
        assert delays[0] >= 0.08  # 0.1s with tolerance
        assert delays[1] >= 0.15  # 0.2s with tolerance
        assert delays[2] >= 0.3   # 0.4s with tolerance
    
    @pytest.mark.asyncio
    async def test_retry_only_on_specified_exceptions(self):
        """Test that retry only happens for specified exception types."""
        call_count = 0
        
        @retry_with_backoff(max_retries=3, base_delay=0.1, exceptions=(ValueError,))
        async def function_with_type_error():
            nonlocal call_count
            call_count += 1
            raise TypeError("Wrong type")
        
        # Should not retry on TypeError
        with pytest.raises(TypeError):
            await function_with_type_error()
        
        # Should only be called once (no retries)
        assert call_count == 1


class TestCircuitBreaker:
    """Test circuit breaker pattern."""
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_starts_closed(self):
        """Test that circuit breaker starts in CLOSED state."""
        cb = CircuitBreaker()
        
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_allows_calls_when_closed(self):
        """Test that calls pass through when circuit is closed."""
        cb = CircuitBreaker()
        
        async def successful_call():
            return "success"
        
        result = await cb.call(successful_call)
        
        assert result == "success"
        assert cb.state == CircuitState.CLOSED
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_failures(self):
        """Test that circuit opens after threshold failures."""
        cb = CircuitBreaker(failure_threshold=3)
        
        async def failing_call():
            raise ValueError("Error")
        
        # Make 3 failing calls
        for _ in range(3):
            with pytest.raises(ValueError):
                await cb.call(failing_call)
        
        # Circuit should now be OPEN
        assert cb.state == CircuitState.OPEN
        assert cb.failure_count == 3
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_rejects_when_open(self):
        """Test that calls are rejected when circuit is open."""
        cb = CircuitBreaker(failure_threshold=2)
        
        async def failing_call():
            raise ValueError("Error")
        
        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(failing_call)
        
        assert cb.state == CircuitState.OPEN
        
        # Next call should be rejected immediately
        async def any_call():
            return "success"
        
        with pytest.raises(CircuitBreakerError):
            await cb.call(any_call)
        
        assert cb.total_rejected > 0
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_transitions_to_half_open(self):
        """Test that circuit transitions to HALF_OPEN after timeout."""
        cb = CircuitBreaker(failure_threshold=2, timeout=0.5)
        
        async def failing_call():
            raise ValueError("Error")
        
        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(failing_call)
        
        assert cb.state == CircuitState.OPEN
        
        # Wait for timeout
        await asyncio.sleep(0.6)
        
        # Next call should transition to HALF_OPEN
        async def successful_call():
            return "success"
        
        result = await cb.call(successful_call)
        
        assert result == "success"
        # After one success, still in HALF_OPEN (needs 2 successes by default)
        assert cb.state == CircuitState.HALF_OPEN
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_closes_after_successes(self):
        """Test that circuit closes after threshold successes in HALF_OPEN."""
        cb = CircuitBreaker(failure_threshold=2, success_threshold=2, timeout=0.5)
        
        async def failing_call():
            raise ValueError("Error")
        
        async def successful_call():
            return "success"
        
        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(failing_call)
        
        assert cb.state == CircuitState.OPEN
        
        # Wait for timeout
        await asyncio.sleep(0.6)
        
        # Make 2 successful calls to close the circuit
        await cb.call(successful_call)
        await cb.call(successful_call)
        
        # Circuit should now be CLOSED
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_reopens_on_failure_in_half_open(self):
        """Test that circuit reopens if failure occurs in HALF_OPEN."""
        cb = CircuitBreaker(failure_threshold=2, timeout=0.5)
        
        async def failing_call():
            raise ValueError("Error")
        
        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(failing_call)
        
        assert cb.state == CircuitState.OPEN
        
        # Wait for timeout
        await asyncio.sleep(0.6)
        
        # Fail in HALF_OPEN (need 2 failures to reopen)
        with pytest.raises(ValueError):
            await cb.call(failing_call)
        
        with pytest.raises(ValueError):
            await cb.call(failing_call)
        
        # Circuit should be OPEN again
        assert cb.state == CircuitState.OPEN
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_get_status(self):
        """Test that get_status returns correct information."""
        cb = CircuitBreaker(name="test_cb")
        
        async def successful_call():
            return "success"
        
        await cb.call(successful_call)
        
        status = cb.get_status()
        
        assert status['name'] == "test_cb"
        assert status['state'] == CircuitState.CLOSED.value
        assert status['total_calls'] == 1
        assert status['total_successes'] == 1
        assert 'failure_threshold' in status
        assert 'success_threshold' in status
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_reset(self):
        """Test that reset clears circuit breaker state."""
        cb = CircuitBreaker(failure_threshold=2)
        
        async def failing_call():
            raise ValueError("Error")
        
        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(failing_call)
        
        assert cb.state == CircuitState.OPEN
        
        # Reset
        cb.reset()
        
        # Should be back to CLOSED with cleared metrics
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0
        assert cb.total_calls == 0


class TestErrorLogging:
    """Test error logging with stack trace."""
    
    def test_log_error_with_context_includes_stack_trace(self):
        """Test that error logging includes stack trace."""
        with patch('src.error_handling.logger') as mock_logger:
            try:
                raise ValueError("Test error")
            except ValueError as e:
                log_error_with_context(e, {'operation': 'test', 'user_id': 123})
            
            # Verify logger.error was called
            assert mock_logger.error.called
            
            # Check that the call includes stack trace
            call_kwargs = mock_logger.error.call_args[1]
            assert 'stack_trace' in call_kwargs
            assert 'error' in call_kwargs
            assert 'error_type' in call_kwargs
            assert call_kwargs['error_type'] == 'ValueError'
    
    def test_log_error_with_context_includes_context(self):
        """Test that error logging includes provided context."""
        with patch('src.error_handling.logger') as mock_logger:
            try:
                raise ValueError("Test error")
            except ValueError as e:
                context = {'operation': 'fetch_data', 'user_id': 123, 'retry_count': 3}
                log_error_with_context(e, context)
            
            # Check that context is included in the log
            call_kwargs = mock_logger.error.call_args[1]
            assert call_kwargs['operation'] == 'fetch_data'
            assert call_kwargs['user_id'] == 123
            assert call_kwargs['retry_count'] == 3
