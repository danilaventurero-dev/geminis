"""
API Client for API-Football integration.

This module provides the APIClient class for making HTTP requests to the API-Football
external API with authentication, rate limiting, circuit breaker, and comprehensive logging.

Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3, 3.5, 6.2, 7.1, 7.4
"""

import time
from typing import Optional, Dict, Any
import httpx

from src.config_models import APIConfig
from src.rate_limiter import RateLimiter
from src.error_handling import CircuitBreaker, retry_with_backoff
from src.logging_config import get_logger, log_api_request


logger = get_logger(__name__)


class APIResponse:
    """
    Wrapper for API responses.
    
    Attributes:
        success: Whether the request was successful
        data: Response data (parsed JSON)
        status_code: HTTP status code
        error: Error message if request failed
    """
    
    def __init__(self, success: bool, data: Optional[Dict[str, Any]] = None, 
                 status_code: Optional[int] = None, error: Optional[str] = None):
        self.success = success
        self.data = data
        self.status_code = status_code
        self.error = error


class APIClient:
    """
    HTTP client for API-Football external API.
    
    This class handles all communication with the API-Football API including:
    - HTTPS connections with authentication
    - Rate limiting
    - Circuit breaker pattern
    - Request/response logging
    - Error handling with retries
    
    Requirements: 1.1, 1.4, 1.5, 2.1, 2.2, 3.1, 3.2, 3.3, 6.1, 6.5, 7.1, 7.4
    """
    
    def __init__(self, config: APIConfig):
        """
        Initialize the API client.
        
        Args:
            config: API configuration with URL, credentials, timeouts, etc.
        
        Requirements: 1.1, 1.4, 1.5
        """
        self.config = config
        self.base_url = config.api_url.rstrip('/')
        
        # Initialize HTTP client with connection pooling
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                connect=config.connection_timeout,
                read=config.read_timeout,
                write=config.connection_timeout,
                pool=config.connection_timeout,
            ),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
        )
        
        # Initialize rate limiter
        self.rate_limiter = RateLimiter(
            requests_per_minute=config.rate_limit_per_minute,
            throttle_threshold=0.9
        )
        
        # Initialize circuit breaker
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            success_threshold=2,
            timeout=60.0,
            name="api_football_circuit_breaker"
        )
        
        logger.info(
            "APIClient initialized",
            base_url=self.base_url,
            connection_timeout=config.connection_timeout,
            read_timeout=config.read_timeout,
            rate_limit=config.rate_limit_per_minute,
        )
    
    async def validate_credentials(self) -> bool:
        """
        Validate API credentials by making a test request.
        
        Returns:
            True if credentials are valid, False otherwise
        
        Requirements: 1.2, 1.3
        """
        try:
            # Make a simple request to validate credentials
            response = await self._make_request("GET", "/status")
            
            if response.success:
                logger.info("API credentials validated successfully")
                return True
            else:
                logger.error(
                    "API credential validation failed",
                    status_code=response.status_code,
                    error=response.error
                )
                return False
                
        except Exception as e:
            logger.error(
                "API credential validation error",
                error=str(e),
                error_type=type(e).__name__
            )
            return False
    
    def _get_headers(self) -> Dict[str, str]:
        """
        Get HTTP headers including authentication token.
        
        Returns:
            Dict of HTTP headers
        
        Requirements: 1.4
        """
        # Check if using RapidAPI or direct API-Sports endpoint
        if "rapidapi.com" in self.base_url:
            return {
                "x-rapidapi-key": self.config.api_key,
                "x-rapidapi-host": "api-football-v1.p.rapidapi.com",
            }
        else:
            # Direct API-Sports endpoint
            return {
                "x-apisports-key": self.config.api_key,
            }
    
    @retry_with_backoff(
        max_retries=5,
        base_delay=1.0,
        max_delay=32.0,
        exceptions=(httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError)
    )
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None
    ) -> APIResponse:
        """
        Make an HTTP request to the API with rate limiting and circuit breaker.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path
            params: Query parameters
        
        Returns:
            APIResponse object with result
        
        Requirements: 2.1, 2.2, 2.3, 3.1, 3.2, 3.3, 3.5, 6.1, 6.2, 6.5, 7.1, 7.4
        """
        # Apply rate limiting
        await self.rate_limiter.check_and_wait()
        
        # Construct full URL
        url = f"{self.base_url}{endpoint}"
        
        # Record start time for metrics
        start_time = time.time()
        
        try:
            # Make request through circuit breaker
            async def make_http_request():
                response = await self.client.request(
                    method=method,
                    url=url,
                    headers=self._get_headers(),
                    params=params
                )
                response.raise_for_status()
                return response
            
            response = await self.circuit_breaker.call(make_http_request)
            
            # Calculate duration
            duration_ms = (time.time() - start_time) * 1000
            
            # Parse JSON response
            try:
                data = response.json()
            except Exception as e:
                logger.error(
                    "Failed to parse JSON response",
                    endpoint=endpoint,
                    error=str(e),
                    error_type=type(e).__name__
                )
                log_api_request(
                    logger,
                    endpoint=endpoint,
                    method=method,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                    error="Invalid JSON response"
                )
                return APIResponse(
                    success=False,
                    status_code=response.status_code,
                    error="Invalid JSON response"
                )
            
            # Log successful request
            log_api_request(
                logger,
                endpoint=endpoint,
                method=method,
                status_code=response.status_code,
                duration_ms=duration_ms
            )
            
            return APIResponse(
                success=True,
                data=data,
                status_code=response.status_code
            )
            
        except httpx.HTTPStatusError as e:
            duration_ms = (time.time() - start_time) * 1000
            
            # Handle 429 Too Many Requests specially
            if e.response.status_code == 429:
                logger.warning(
                    "Rate limit exceeded (429)",
                    endpoint=endpoint,
                    status_code=429
                )
                # Re-raise to trigger retry with backoff
                raise
            
            # Log error
            log_api_request(
                logger,
                endpoint=endpoint,
                method=method,
                status_code=e.response.status_code,
                duration_ms=duration_ms,
                error=str(e)
            )
            
            return APIResponse(
                success=False,
                status_code=e.response.status_code,
                error=str(e)
            )
            
        except httpx.TimeoutException as e:
            duration_ms = (time.time() - start_time) * 1000
            
            logger.error(
                "Request timeout",
                endpoint=endpoint,
                timeout=self.config.read_timeout,
                duration_ms=duration_ms
            )
            
            log_api_request(
                logger,
                endpoint=endpoint,
                method=method,
                duration_ms=duration_ms,
                error="Timeout"
            )
            
            # Re-raise to trigger retry
            raise
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            
            logger.error(
                "Request failed",
                endpoint=endpoint,
                error=str(e),
                error_type=type(e).__name__,
                duration_ms=duration_ms
            )
            
            log_api_request(
                logger,
                endpoint=endpoint,
                method=method,
                duration_ms=duration_ms,
                error=str(e)
            )
            
            return APIResponse(
                success=False,
                error=str(e)
            )
    
    async def get_leagues(self, country: Optional[str] = None) -> APIResponse:
        """
        Get available leagues, optionally filtered by country.
        
        Args:
            country: Country name to filter leagues (optional)
        
        Returns:
            APIResponse with leagues data
        
        Requirements: 2.1, 2.2
        """
        params = {}
        if country:
            params['country'] = country
        
        logger.debug("Fetching leagues", country=country)
        return await self._make_request("GET", "/leagues", params=params)
    
    async def get_fixtures(
        self,
        league_id: int,
        season: int,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None
    ) -> APIResponse:
        """
        Get fixtures for a league and season.
        
        Supports incremental updates by filtering with date range.
        
        Args:
            league_id: League ID
            season: Season year (e.g., 2023)
            from_date: Start date in YYYY-MM-DD format (optional)
            to_date: End date in YYYY-MM-DD format (optional)
        
        Returns:
            APIResponse with fixtures data
        
        Requirements: 2.1, 2.2
        """
        params = {
            'league': league_id,
            'season': season
        }
        
        if from_date:
            params['from'] = from_date
        if to_date:
            params['to'] = to_date
        
        logger.debug(
            "Fetching fixtures",
            league_id=league_id,
            season=season,
            from_date=from_date,
            to_date=to_date
        )
        
        return await self._make_request("GET", "/fixtures", params=params)
    
    async def get_fixture_odds(self, fixture_id: int) -> APIResponse:
        """
        Get betting odds for a specific fixture.
        
        Args:
            fixture_id: Fixture ID
        
        Returns:
            APIResponse with odds data
        
        Requirements: 2.1, 2.2
        """
        params = {'fixture': fixture_id}
        
        logger.debug("Fetching fixture odds", fixture_id=fixture_id)
        return await self._make_request("GET", "/odds", params=params)
    
    async def get_fixture_statistics(self, fixture_id: int) -> APIResponse:
        """
        Get statistics for a specific fixture, including expected goals.
        
        Args:
            fixture_id: Fixture ID
        
        Returns:
            APIResponse with statistics data per team, including expected_goals
        """
        params = {'fixture': fixture_id}
        
        logger.debug("Fetching fixture statistics", fixture_id=fixture_id)
        return await self._make_request("GET", "/fixtures/statistics", params=params)
    
    def get_rate_limit_status(self) -> Dict[str, Any]:
        """
        Get current rate limiter status.
        
        Returns:
            Dict with rate limit metrics
        
        Requirements: 3.4
        """
        return self.rate_limiter.get_status()
    
    async def close(self):
        """Close the HTTP client and cleanup resources."""
        await self.client.aclose()
        logger.info("APIClient closed")
