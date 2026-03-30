"""
Rate Limiter using token bucket algorithm.

This module provides the RateLimiter class which enforces rate limits on API requests
using a token bucket algorithm to prevent exceeding external API rate limits.

Requirements: 3.1, 3.2, 3.3, 3.4
"""

import asyncio
import time
from typing import Optional

from src.logging_config import get_logger


logger = get_logger(__name__)


class RateLimiter:
    """
    Token bucket rate limiter for API requests.
    
    This class implements a token bucket algorithm to enforce rate limits.
    It tracks requests per time window and throttles when approaching the limit.
    
    Requirements: 3.1, 3.2, 3.3, 3.4
    """
    
    def __init__(self, requests_per_minute: int, throttle_threshold: float = 0.9):
        """
        Initialize the rate limiter.
        
        Args:
            requests_per_minute: Maximum number of requests allowed per minute
            throttle_threshold: Percentage of limit at which to start throttling (default: 0.9 = 90%)
        
        Requirements: 3.1, 3.2
        """
        self.requests_per_minute = requests_per_minute
        self.throttle_threshold = throttle_threshold
        self.throttle_limit = int(requests_per_minute * throttle_threshold)
        
        # Token bucket state
        self.tokens = float(requests_per_minute)
        self.max_tokens = float(requests_per_minute)
        self.last_update = time.time()
        self.refill_rate = requests_per_minute / 60.0  # tokens per second
        
        # Metrics
        self.total_requests = 0
        self.throttled_requests = 0
        self.waited_requests = 0
        
        logger.info(
            "RateLimiter initialized",
            requests_per_minute=requests_per_minute,
            throttle_threshold=throttle_threshold,
            throttle_limit=self.throttle_limit,
        )
    
    def _refill_tokens(self):
        """
        Refill tokens based on time elapsed since last update.
        
        This implements the token bucket refill logic.
        """
        now = time.time()
        elapsed = now - self.last_update
        
        # Add tokens based on elapsed time
        tokens_to_add = elapsed * self.refill_rate
        self.tokens = min(self.max_tokens, self.tokens + tokens_to_add)
        self.last_update = now
    
    async def check_and_wait(self) -> None:
        """
        Check rate limit and wait if necessary.
        
        This method:
        1. Tracks the request count
        2. Throttles (adds delay) when 90% of limit is reached
        3. Waits when rate limit is exceeded
        
        Requirements: 3.1, 3.2, 3.3, 3.4
        """
        self._refill_tokens()
        
        # Increment total requests counter
        self.total_requests += 1
        
        # Calculate current request count in the window
        current_count = self.max_tokens - self.tokens + 1  # +1 for current request
        
        # Log metrics
        logger.debug(
            "Rate limit check",
            current_count=int(current_count),
            limit=self.requests_per_minute,
            throttle_limit=self.throttle_limit,
            tokens_available=self.tokens,
            total_requests=self.total_requests,
        )
        
        # Case 1: Rate limit exceeded - must wait
        if self.tokens < 1.0:
            wait_time = (1.0 - self.tokens) / self.refill_rate
            self.waited_requests += 1
            
            logger.warning(
                "Rate limit exceeded, waiting",
                current_count=int(current_count),
                limit=self.requests_per_minute,
                wait_time=wait_time,
                action="wait",
            )
            
            await asyncio.sleep(wait_time)
            self._refill_tokens()
        
        # Case 2: Approaching limit (90%) - throttle
        elif current_count >= self.throttle_limit:
            # Add a small delay to slow down requests
            throttle_delay = 0.5  # 500ms delay
            self.throttled_requests += 1
            
            logger.info(
                "Approaching rate limit, throttling",
                current_count=int(current_count),
                limit=self.requests_per_minute,
                throttle_limit=self.throttle_limit,
                delay=throttle_delay,
                action="throttle",
            )
            
            await asyncio.sleep(throttle_delay)
        
        # Case 3: Within limits - proceed normally
        else:
            logger.debug(
                "Rate limit OK",
                current_count=int(current_count),
                limit=self.requests_per_minute,
                action="allow",
            )
        
        # Consume one token
        self.tokens -= 1.0
    
    def get_status(self) -> dict:
        """
        Get current rate limiter status.
        
        Returns:
            Dict with current status including request counts and limits
        
        Requirements: 3.4
        """
        self._refill_tokens()
        
        current_count = int(self.max_tokens - self.tokens)
        
        status = {
            'requests_per_minute': self.requests_per_minute,
            'current_count': current_count,
            'throttle_limit': self.throttle_limit,
            'tokens_available': self.tokens,
            'total_requests': self.total_requests,
            'throttled_requests': self.throttled_requests,
            'waited_requests': self.waited_requests,
            'utilization_percent': (current_count / self.requests_per_minute) * 100,
        }
        
        logger.debug("Rate limiter status", **status)
        
        return status
    
    def reset(self):
        """
        Reset the rate limiter state.
        
        This is useful for testing or when starting a new time window.
        """
        self.tokens = self.max_tokens
        self.last_update = time.time()
        self.total_requests = 0
        self.throttled_requests = 0
        self.waited_requests = 0
        
        logger.info("Rate limiter reset")
