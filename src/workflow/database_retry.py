"""
Database retry logic with exponential backoff.

Provides wrapper functions for database operations with automatic retry
on transient failures.

Requirements: 10.3
"""

import asyncio
import logging
from typing import TypeVar, Callable, Any, Optional
from functools import wraps

from sqlalchemy.exc import OperationalError, DBAPIError, TimeoutError as SQLTimeoutError


logger = logging.getLogger(__name__)

T = TypeVar('T')


class DatabaseRetryError(Exception):
    """Raised when database operation fails after all retries."""
    pass


async def execute_with_retry(
    operation: Callable[..., T],
    *args: Any,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    operation_name: str = "database operation",
    **kwargs: Any
) -> T:
    """
    Execute database operation with exponential backoff retry logic.
    
    Retries on transient database errors (connection failures, timeouts).
    Uses exponential backoff: delay = min(base_delay * (2 ** attempt), max_delay)
    
    Args:
        operation: Async callable to execute
        *args: Positional arguments for operation
        max_retries: Maximum number of retry attempts (default: 3)
        base_delay: Base delay in seconds for exponential backoff (default: 1.0)
        max_delay: Maximum delay in seconds (default: 30.0)
        operation_name: Description of operation for logging
        **kwargs: Keyword arguments for operation
    
    Returns:
        Result of the operation
    
    Raises:
        DatabaseRetryError: If operation fails after all retries
    
    Requirements: 10.3
    
    Example:
        >>> async def fetch_data():
        ...     async with db.session() as session:
        ...         return await session.execute(query)
        >>> result = await execute_with_retry(fetch_data, operation_name="fetch matches")
    """
    last_exception = None
    
    for attempt in range(max_retries):
        try:
            # Execute the operation
            if asyncio.iscoroutinefunction(operation):
                result = await operation(*args, **kwargs)
            else:
                result = operation(*args, **kwargs)
            
            # Success - log if this was a retry
            if attempt > 0:
                logger.info(
                    f"{operation_name} succeeded on attempt {attempt + 1}/{max_retries}"
                )
            
            return result
            
        except (OperationalError, DBAPIError, SQLTimeoutError, ConnectionError) as e:
            last_exception = e
            
            # Check if this is a transient error
            if not _is_transient_error(e):
                logger.error(f"{operation_name} failed with non-transient error: {e}")
                raise DatabaseRetryError(
                    f"{operation_name} failed: {str(e)}"
                ) from e
            
            # Calculate delay with exponential backoff
            if attempt < max_retries - 1:
                delay = min(base_delay * (2 ** attempt), max_delay)
                
                logger.warning(
                    f"{operation_name} failed (attempt {attempt + 1}/{max_retries}): {e}. "
                    f"Retrying in {delay:.1f}s..."
                )
                
                await asyncio.sleep(delay)
            else:
                # Final attempt failed
                logger.critical(
                    f"{operation_name} failed after {max_retries} attempts: {e}"
                )
    
    # All retries exhausted
    raise DatabaseRetryError(
        f"{operation_name} failed after {max_retries} attempts. "
        f"Last error: {str(last_exception)}"
    ) from last_exception


def _is_transient_error(error: Exception) -> bool:
    """
    Determine if a database error is transient and should be retried.
    
    Args:
        error: Exception to check
    
    Returns:
        True if error is transient, False otherwise
    """
    error_str = str(error).lower()
    
    # Transient error patterns
    transient_patterns = [
        'connection',
        'timeout',
        'deadlock',
        'lock wait timeout',
        'too many connections',
        'server has gone away',
        'lost connection',
        'can\'t connect',
        'unable to connect',
        'connection refused',
        'connection reset',
        'broken pipe',
        'network',
        'temporary failure'
    ]
    
    return any(pattern in error_str for pattern in transient_patterns)


def with_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    operation_name: Optional[str] = None
):
    """
    Decorator for database operations with automatic retry logic.
    
    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Base delay in seconds for exponential backoff
        max_delay: Maximum delay in seconds
        operation_name: Optional operation name for logging (defaults to function name)
    
    Returns:
        Decorated function with retry logic
    
    Example:
        >>> @with_retry(max_retries=3, operation_name="fetch user data")
        ... async def fetch_user(user_id: int):
        ...     async with db.session() as session:
        ...         return await session.execute(query)
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> T:
            op_name = operation_name or func.__name__
            return await execute_with_retry(
                func,
                *args,
                max_retries=max_retries,
                base_delay=base_delay,
                max_delay=max_delay,
                operation_name=op_name,
                **kwargs
            )
        return wrapper
    return decorator


class RetryConfig:
    """
    Configuration for database retry behavior.
    
    Can be used to customize retry behavior across the application.
    """
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        enabled: bool = True
    ):
        """
        Initialize retry configuration.
        
        Args:
            max_retries: Maximum number of retry attempts
            base_delay: Base delay in seconds for exponential backoff
            max_delay: Maximum delay in seconds
            enabled: Whether retry logic is enabled
        """
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.enabled = enabled
    
    @classmethod
    def from_dict(cls, config: dict) -> 'RetryConfig':
        """
        Create RetryConfig from dictionary.
        
        Args:
            config: Configuration dictionary
        
        Returns:
            RetryConfig instance
        """
        return cls(
            max_retries=config.get('max_retries', 3),
            base_delay=config.get('base_delay', 1.0),
            max_delay=config.get('max_delay', 30.0),
            enabled=config.get('enabled', True)
        )
    
    def to_dict(self) -> dict:
        """
        Convert RetryConfig to dictionary.
        
        Returns:
            Configuration dictionary
        """
        return {
            'max_retries': self.max_retries,
            'base_delay': self.base_delay,
            'max_delay': self.max_delay,
            'enabled': self.enabled
        }
