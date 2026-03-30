"""
Unit tests for RateLimiter.

These tests verify the token bucket rate limiting algorithm including
request tracking, throttling, and waiting behavior.

Requirements: 3.1, 3.2, 3.3, 3.4
"""

import pytest
import asyncio
import time

from src.rate_limiter import RateLimiter


@pytest.fixture
def rate_limiter():
    """Provide a RateLimiter instance for testing."""
    return RateLimiter(requests_per_minute=60, throttle_threshold=0.9)


@pytest.fixture
def fast_rate_limiter():
    """Provide a RateLimiter with low limit for faster testing."""
    return RateLimiter(requests_per_minute=10, throttle_threshold=0.9)


class TestRateLimiterInitialization:
    """Test RateLimiter initialization."""
    
    def test_init_sets_parameters(self):
        """Test that initialization sets correct parameters."""
        limiter = RateLimiter(requests_per_minute=100, throttle_threshold=0.8)
        
        assert limiter.requests_per_minute == 100
        assert limiter.throttle_threshold == 0.8
        assert limiter.throttle_limit == 80
        assert limiter.max_tokens == 100.0
        assert limiter.tokens == 100.0
    
    def test_init_default_throttle_threshold(self):
        """Test that default throttle threshold is 0.9."""
        limiter = RateLimiter(requests_per_minute=100)
        
        assert limiter.throttle_threshold == 0.9
        assert limiter.throttle_limit == 90


class TestRequestTracking:
    """Test request count tracking."""
    
    @pytest.mark.asyncio
    async def test_tracks_total_requests(self, fast_rate_limiter):
        """Test that total requests are tracked correctly."""
        initial_count = fast_rate_limiter.total_requests
        
        # Make 3 requests
        for _ in range(3):
            await fast_rate_limiter.check_and_wait()
        
        assert fast_rate_limiter.total_requests == initial_count + 3
    
    @pytest.mark.asyncio
    async def test_tokens_decrease_with_requests(self, fast_rate_limiter):
        """Test that tokens decrease as requests are made."""
        initial_tokens = fast_rate_limiter.tokens
        
        await fast_rate_limiter.check_and_wait()
        
        assert fast_rate_limiter.tokens < initial_tokens
        assert fast_rate_limiter.tokens == initial_tokens - 1.0


class TestThrottling:
    """Test throttling behavior at 90% of limit."""
    
    @pytest.mark.asyncio
    async def test_throttles_at_90_percent(self, fast_rate_limiter):
        """Test that requests are throttled when reaching 90% of limit."""
        # Make requests up to throttle limit (9 out of 10)
        for _ in range(9):
            await fast_rate_limiter.check_and_wait()
        
        # Next request should be throttled
        start_time = time.time()
        await fast_rate_limiter.check_and_wait()
        elapsed = time.time() - start_time
        
        # Should have added a delay (throttle_delay = 0.5s)
        assert elapsed >= 0.4  # Allow some tolerance
        assert fast_rate_limiter.throttled_requests > 0
    
    @pytest.mark.asyncio
    async def test_no_throttle_below_threshold(self, fast_rate_limiter):
        """Test that requests are not throttled below 90% threshold."""
        # Make requests below throttle limit (5 out of 10)
        for _ in range(5):
            await fast_rate_limiter.check_and_wait()
        
        # Next request should not be throttled
        start_time = time.time()
        await fast_rate_limiter.check_and_wait()
        elapsed = time.time() - start_time
        
        # Should be very fast (no throttle delay)
        assert elapsed < 0.1
        assert fast_rate_limiter.throttled_requests == 0


class TestRateLimitExceeded:
    """Test behavior when rate limit is exceeded."""
    
    @pytest.mark.asyncio
    async def test_waits_when_limit_exceeded(self, fast_rate_limiter):
        """Test that requests wait when rate limit is exceeded."""
        # Exhaust all tokens
        for _ in range(10):
            await fast_rate_limiter.check_and_wait()
        
        # Next request should wait
        start_time = time.time()
        await fast_rate_limiter.check_and_wait()
        elapsed = time.time() - start_time
        
        # Should have waited for tokens to refill
        assert elapsed > 0.1  # Should wait some time
        assert fast_rate_limiter.waited_requests > 0
    
    @pytest.mark.asyncio
    async def test_tokens_refill_over_time(self, fast_rate_limiter):
        """Test that tokens refill over time."""
        # Exhaust some tokens
        for _ in range(5):
            await fast_rate_limiter.check_and_wait()
        
        tokens_after_requests = fast_rate_limiter.tokens
        
        # Wait for tokens to refill
        await asyncio.sleep(1.0)
        
        # Refill tokens
        fast_rate_limiter._refill_tokens()
        
        # Should have more tokens now
        assert fast_rate_limiter.tokens > tokens_after_requests


class TestRateLimiterStatus:
    """Test rate limiter status reporting."""
    
    @pytest.mark.asyncio
    async def test_get_status_returns_correct_info(self, fast_rate_limiter):
        """Test that get_status returns correct information."""
        # Make some requests
        for _ in range(5):
            await fast_rate_limiter.check_and_wait()
        
        status = fast_rate_limiter.get_status()
        
        assert 'requests_per_minute' in status
        assert 'current_count' in status
        assert 'throttle_limit' in status
        assert 'tokens_available' in status
        assert 'total_requests' in status
        assert 'throttled_requests' in status
        assert 'waited_requests' in status
        assert 'utilization_percent' in status
        
        assert status['requests_per_minute'] == 10
        assert status['total_requests'] == 5
    
    @pytest.mark.asyncio
    async def test_utilization_percent_calculation(self, fast_rate_limiter):
        """Test that utilization percentage is calculated correctly."""
        # Make 5 out of 10 requests
        for _ in range(5):
            await fast_rate_limiter.check_and_wait()
        
        status = fast_rate_limiter.get_status()
        
        # Should be around 50% utilization
        assert 40 <= status['utilization_percent'] <= 60


class TestRateLimiterReset:
    """Test rate limiter reset functionality."""
    
    @pytest.mark.asyncio
    async def test_reset_clears_state(self, fast_rate_limiter):
        """Test that reset clears all state."""
        # Make some requests
        for _ in range(5):
            await fast_rate_limiter.check_and_wait()
        
        # Reset
        fast_rate_limiter.reset()
        
        # State should be cleared
        assert fast_rate_limiter.tokens == fast_rate_limiter.max_tokens
        assert fast_rate_limiter.total_requests == 0
        assert fast_rate_limiter.throttled_requests == 0
        assert fast_rate_limiter.waited_requests == 0
