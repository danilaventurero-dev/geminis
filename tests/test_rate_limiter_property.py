"""
Property-based tests for RateLimiter.

These tests verify universal properties of rate limiting using Hypothesis
to generate a wide range of test inputs.

Feature: sports-betting-api-integration
Requirements: 3.1, 3.4
"""

import pytest
import asyncio
from hypothesis import given, settings, strategies as st
from unittest.mock import patch

from src.rate_limiter import RateLimiter


class TestRateLimitRequestTracking:
    """
    Property 4: Rate Limit Request Tracking
    
    **Validates: Requirements 3.1**
    
    For any sequence of API requests, the rate limiter must accurately track
    and increment the request count for each request made within the time window.
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        requests_per_minute=st.integers(min_value=10, max_value=100),
        num_requests=st.integers(min_value=1, max_value=20),
    )
    async def test_property_4_request_tracking(self, requests_per_minute, num_requests):
        """
        Feature: sports-betting-api-integration, Property 4: Rate Limit Request Tracking
        
        Test that the rate limiter accurately tracks all requests.
        """
        limiter = RateLimiter(requests_per_minute=requests_per_minute)
        
        initial_count = limiter.total_requests
        
        # Make num_requests requests
        for _ in range(num_requests):
            await limiter.check_and_wait()
        
        # Property: Total requests should be incremented by exactly num_requests
        assert limiter.total_requests == initial_count + num_requests
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        requests_per_minute=st.integers(min_value=10, max_value=100),
        num_requests=st.integers(min_value=1, max_value=20),
    )
    async def test_property_4_tokens_consumed(self, requests_per_minute, num_requests):
        """
        Feature: sports-betting-api-integration, Property 4: Rate Limit Request Tracking
        
        Test that tokens are consumed for each request.
        """
        limiter = RateLimiter(requests_per_minute=requests_per_minute)
        
        initial_tokens = limiter.tokens
        
        # Make num_requests requests (up to available tokens)
        requests_to_make = min(num_requests, int(initial_tokens))
        for _ in range(requests_to_make):
            await limiter.check_and_wait()
        
        # Property: Tokens should decrease by the number of requests made
        # (allowing for some refill during execution)
        tokens_consumed = initial_tokens - limiter.tokens
        assert tokens_consumed >= requests_to_make * 0.8  # Allow 20% tolerance for refill


class TestRateLimitMetricsLogging:
    """
    Property 5: Rate Limit Metrics Logging
    
    **Validates: Requirements 3.4**
    
    For any rate limiting operation (allowing or throttling a request), the system
    must log metrics including current request count, limit threshold, and action taken.
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        requests_per_minute=st.integers(min_value=10, max_value=100),
    )
    async def test_property_5_metrics_logging(self, requests_per_minute):
        """
        Feature: sports-betting-api-integration, Property 5: Rate Limit Metrics Logging
        
        Test that rate limiting operations are logged with metrics.
        """
        limiter = RateLimiter(requests_per_minute=requests_per_minute)
        
        # Mock the logger to capture log calls
        with patch('src.rate_limiter.logger') as mock_logger:
            # Make a request
            await limiter.check_and_wait()
            
            # Property: Logger should be called with metrics
            assert mock_logger.debug.called or mock_logger.info.called or mock_logger.warning.called
            
            # Check that at least one log call includes rate limit metrics
            all_calls = (
                mock_logger.debug.call_args_list +
                mock_logger.info.call_args_list +
                mock_logger.warning.call_args_list
            )
            
            metrics_logged = False
            for call in all_calls:
                if len(call) > 1 and isinstance(call[1], dict):
                    kwargs = call[1]
                    # Check for key metrics
                    if 'current_count' in kwargs or 'limit' in kwargs or 'action' in kwargs:
                        metrics_logged = True
                        break
            
            assert metrics_logged, "Rate limit metrics should be logged"
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        requests_per_minute=st.integers(min_value=10, max_value=100),
    )
    async def test_property_5_status_includes_metrics(self, requests_per_minute):
        """
        Feature: sports-betting-api-integration, Property 5: Rate Limit Metrics Logging
        
        Test that get_status returns comprehensive metrics.
        """
        limiter = RateLimiter(requests_per_minute=requests_per_minute)
        
        # Make some requests
        num_requests = min(5, requests_per_minute)
        for _ in range(num_requests):
            await limiter.check_and_wait()
        
        status = limiter.get_status()
        
        # Property: Status must include all required metrics
        required_metrics = [
            'requests_per_minute',
            'current_count',
            'throttle_limit',
            'tokens_available',
            'total_requests',
            'throttled_requests',
            'waited_requests',
            'utilization_percent',
        ]
        
        for metric in required_metrics:
            assert metric in status, f"Status should include {metric}"
        
        # Property: Metrics should have valid values
        assert status['requests_per_minute'] == requests_per_minute
        assert status['total_requests'] >= num_requests
        assert 0 <= status['utilization_percent'] <= 100
        assert status['throttle_limit'] == int(requests_per_minute * 0.9)


class TestRateLimiterInvariants:
    """Test invariants that should always hold for the rate limiter."""
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        requests_per_minute=st.integers(min_value=10, max_value=100),
        num_requests=st.integers(min_value=1, max_value=10),
    )
    async def test_tokens_never_exceed_max(self, requests_per_minute, num_requests):
        """
        Test that tokens never exceed max_tokens.
        
        This is an invariant that should always hold.
        """
        limiter = RateLimiter(requests_per_minute=requests_per_minute)
        
        for _ in range(num_requests):
            await limiter.check_and_wait()
            
            # Refill tokens
            limiter._refill_tokens()
            
            # Invariant: tokens should never exceed max_tokens
            assert limiter.tokens <= limiter.max_tokens
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        requests_per_minute=st.integers(min_value=10, max_value=100),
        num_requests=st.integers(min_value=1, max_value=10),
    )
    async def test_total_requests_monotonic(self, requests_per_minute, num_requests):
        """
        Test that total_requests counter is monotonically increasing.
        
        This is an invariant that should always hold.
        """
        limiter = RateLimiter(requests_per_minute=requests_per_minute)
        
        previous_count = limiter.total_requests
        
        for _ in range(num_requests):
            await limiter.check_and_wait()
            
            current_count = limiter.total_requests
            
            # Invariant: total_requests should only increase
            assert current_count >= previous_count
            previous_count = current_count
