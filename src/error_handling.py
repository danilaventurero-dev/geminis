"""
Error handling utilities for the sports betting API integration system.

This module provides retry logic with exponential backoff and circuit breaker
pattern for handling transient errors and protecting against cascading failures.

Requirements: 3.5, 6.1, 6.4, 6.5
"""

import asyncio
import functools
import random
import time
import traceback
from enum import Enum
from typing import Callable, Optional, Type, Tuple

from src.logging_config import get_logger


logger = get_logger(__name__)


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "CLOSED"  # Normal operation
    OPEN = "OPEN"  # Too many failures, reject requests
    HALF_OPEN = "HALF_OPEN"  # Testing if service recovered


class CircuitBreakerError(Exception):
    """Exception raised when circuit breaker is open."""
    pass


def retry_with_backoff(
    max_retries: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 32.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exceptions: Tuple[Type[Exception], ...] = (Exception,)
):
    """
    Decorator for retrying async functions with exponential backoff.
    
    This decorator implements retry logic with exponential backoff and optional jitter
    to prevent thundering herd problems.
    
    Args:
        max_retries: Maximum number of retry attempts (default: 5)
        base_delay: Initial delay in seconds (default: 1.0)
        max_delay: Maximum delay in seconds (default: 32.0)
        exponential_base: Base for exponential backoff (default: 2.0)
        jitter: Whether to add random jitter to delays (default: True)
        exceptions: Tuple of exception types to retry on (default: all exceptions)
    
    Returns:
        Decorated async function with retry logic
    
    Requirements: 3.5, 6.1
    
    Example:
        @retry_with_backoff(max_retries=3, base_delay=1.0)
        async def fetch_data():
            # This will retry up to 3 times with delays: 1s, 2s, 4s
            return await api_call()
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_retries):
                try:
                    result = await func(*args, **kwargs)
                    
                    # Log success if this was a retry
                    if attempt > 0:
                        logger.info(
                            "Retry succeeded",
                            function=func.__name__,
                            attempt=attempt + 1,
                            max_retries=max_retries,
                        )
                    
                    return result
                    
                except exceptions as e:
                    last_exception = e
                    
                    # Don't retry on last attempt
                    if attempt == max_retries - 1:
                        logger.error(
                            "Max retries exhausted",
                            function=func.__name__,
                            max_retries=max_retries,
                            error=str(e),
                            error_type=type(e).__name__,
                        )
                        break
                    
                    # Calculate delay with exponential backoff
                    delay = min(base_delay * (exponential_base ** attempt), max_delay)
                    
                    # Add jitter to prevent thundering herd
                    if jitter:
                        delay = delay * (0.5 + random.random() * 0.5)
                    
                    logger.warning(
                        "Retrying after error",
                        function=func.__name__,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=delay,
                        error=str(e),
                        error_type=type(e).__name__,
                    )
                    
                    await asyncio.sleep(delay)
            
            # All retries exhausted, raise the last exception
            raise last_exception
        
        return wrapper
    return decorator


class CircuitBreaker:
    """
    Circuit breaker pattern implementation.
    
    This class implements the circuit breaker pattern to prevent cascading failures
    when a service is experiencing issues. It has three states:
    - CLOSED: Normal operation, requests pass through
    - OPEN: Too many failures, requests are rejected immediately
    - HALF_OPEN: Testing if service recovered, limited requests allowed
    
    Requirements: 6.1, 6.5
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        success_threshold: int = 2,
        timeout: float = 60.0,
        name: str = "circuit_breaker"
    ):
        """
        Initialize the circuit breaker.
        
        Args:
            failure_threshold: Number of consecutive failures to open circuit (default: 5)
            success_threshold: Number of consecutive successes to close circuit from half-open (default: 2)
            timeout: Seconds to wait before transitioning from open to half-open (default: 60.0)
            name: Name for logging purposes (default: "circuit_breaker")
        
        Requirements: 6.1, 6.5
        """
        self.failure_threshold = failure_threshold
        self.success_threshold = success_threshold
        self.timeout = timeout
        self.name = name
        
        # State
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[float] = None
        
        # Metrics
        self.total_calls = 0
        self.total_failures = 0
        self.total_successes = 0
        self.total_rejected = 0
        
        logger.info(
            "CircuitBreaker initialized",
            name=name,
            failure_threshold=failure_threshold,
            success_threshold=success_threshold,
            timeout=timeout,
        )
    
    def _should_attempt_reset(self) -> bool:
        """
        Check if enough time has passed to attempt reset from OPEN to HALF_OPEN.
        
        Returns:
            True if timeout has elapsed since last failure
        """
        if self.last_failure_time is None:
            return False
        
        return (time.time() - self.last_failure_time) >= self.timeout
    
    def _transition_to_open(self):
        """Transition circuit to OPEN state."""
        self.state = CircuitState.OPEN
        self.last_failure_time = time.time()
        
        logger.warning(
            "Circuit breaker opened",
            name=self.name,
            failure_count=self.failure_count,
            failure_threshold=self.failure_threshold,
        )
    
    def _transition_to_half_open(self):
        """Transition circuit to HALF_OPEN state."""
        self.state = CircuitState.HALF_OPEN
        self.success_count = 0
        
        logger.info(
            "Circuit breaker half-open",
            name=self.name,
        )
    
    def _transition_to_closed(self):
        """Transition circuit to CLOSED state."""
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        
        logger.info(
            "Circuit breaker closed",
            name=self.name,
        )
    
    async def call(self, func: Callable, *args, **kwargs):
        """
        Execute a function through the circuit breaker.
        
        Args:
            func: Async function to execute
            *args: Positional arguments for the function
            **kwargs: Keyword arguments for the function
        
        Returns:
            Result of the function call
        
        Raises:
            CircuitBreakerError: If circuit is open
            Exception: Any exception raised by the function
        
        Requirements: 6.1, 6.5
        """
        self.total_calls += 1
        
        # Check if we should transition from OPEN to HALF_OPEN
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self._transition_to_half_open()
            else:
                self.total_rejected += 1
                logger.warning(
                    "Circuit breaker rejected call",
                    name=self.name,
                    state=self.state.value,
                )
                raise CircuitBreakerError(f"Circuit breaker '{self.name}' is OPEN")
        
        # Attempt the call
        try:
            result = await func(*args, **kwargs)
            
            # Record success
            self._record_success()
            
            return result
            
        except Exception as e:
            # Record failure
            self._record_failure(e)
            raise
    
    def _record_success(self):
        """Record a successful call."""
        self.total_successes += 1
        self.failure_count = 0
        
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            
            logger.debug(
                "Circuit breaker success in half-open",
                name=self.name,
                success_count=self.success_count,
                success_threshold=self.success_threshold,
            )
            
            # Transition to CLOSED if enough successes
            if self.success_count >= self.success_threshold:
                self._transition_to_closed()
    
    def _record_failure(self, exception: Exception):
        """Record a failed call."""
        self.total_failures += 1
        self.failure_count += 1
        
        logger.warning(
            "Circuit breaker recorded failure",
            name=self.name,
            state=self.state.value,
            failure_count=self.failure_count,
            failure_threshold=self.failure_threshold,
            error=str(exception),
            error_type=type(exception).__name__,
        )
        
        # Transition to OPEN if too many failures
        if self.state == CircuitState.CLOSED or self.state == CircuitState.HALF_OPEN:
            if self.failure_count >= self.failure_threshold:
                self._transition_to_open()
    
    def get_status(self) -> dict:
        """
        Get current circuit breaker status.
        
        Returns:
            Dict with current status and metrics
        """
        return {
            'name': self.name,
            'state': self.state.value,
            'failure_count': self.failure_count,
            'success_count': self.success_count,
            'failure_threshold': self.failure_threshold,
            'success_threshold': self.success_threshold,
            'total_calls': self.total_calls,
            'total_failures': self.total_failures,
            'total_successes': self.total_successes,
            'total_rejected': self.total_rejected,
        }
    
    def reset(self):
        """Reset the circuit breaker to initial state."""
        self._transition_to_closed()
        self.total_calls = 0
        self.total_failures = 0
        self.total_successes = 0
        self.total_rejected = 0
        
        logger.info("Circuit breaker reset", name=self.name)


def log_error_with_context(error: Exception, context: dict):
    """
    Log an error with full stack trace and context.
    
    This function logs errors with ERROR level including the complete stack trace
    and any additional context information.
    
    Args:
        error: The exception that occurred
        context: Dict with additional context information
    
    Requirements: 6.4
    """
    stack_trace = traceback.format_exc()
    
    logger.error(
        "Error occurred",
        error=str(error),
        error_type=type(error).__name__,
        stack_trace=stack_trace,
        **context
    )
