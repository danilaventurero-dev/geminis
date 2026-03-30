"""
Unit tests for API Client.

These tests verify specific examples and edge cases for the API Client component.

Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3, 3.5, 6.2
"""

import pytest
from unittest.mock import AsyncMock, Mock, patch
import httpx

from src.api_client import APIClient, APIResponse
from src.config_models import APIConfig


@pytest.fixture
def api_config():
    """Fixture providing API configuration."""
    return APIConfig(
        api_url="https://api-football-v1.p.rapidapi.com/v3",
        api_key="test-api-key-12345",
        connection_timeout=5,
        read_timeout=30,
        max_retries=3,
        rate_limit_per_minute=100
    )


@pytest.fixture
async def api_client(api_config):
    """Fixture providing API client instance."""
    client = APIClient(api_config)
    yield client
    await client.close()


class TestAPIClientInitialization:
    """Tests for API client initialization."""
    
    @pytest.mark.asyncio
    async def test_init_with_valid_config(self, api_config):
        """Test initialization with valid configuration."""
        # Act
        client = APIClient(api_config)
        
        # Assert
        assert client.config == api_config
        assert client.base_url == "https://api-football-v1.p.rapidapi.com/v3"
        assert client.rate_limiter is not None
        assert client.circuit_breaker is not None
        assert client.client is not None
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_validate_credentials_success(self, api_client):
        """Test credential validation with valid credentials."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.validate_credentials()
            
            # Assert
            assert result is True
    
    @pytest.mark.asyncio
    async def test_validate_credentials_failure(self, api_client):
        """Test credential validation with invalid credentials."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 401
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Unauthorized",
            request=Mock(),
            response=mock_response
        )
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.validate_credentials()
            
            # Assert
            assert result is False


class TestAPIEndpoints:
    """Tests for API endpoint methods."""
    
    @pytest.mark.asyncio
    async def test_get_leagues_without_filter(self, api_client):
        """Test get_leagues without country filter."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "response": [
                {"league": {"id": 39, "name": "Premier League"}}
            ]
        }
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.get_leagues()
            
            # Assert
            assert result.success
            assert result.data is not None
            assert mock_request.called
            call_kwargs = mock_request.call_args.kwargs
            assert call_kwargs['method'] == 'GET'
            assert '/leagues' in call_kwargs['url']
    
    @pytest.mark.asyncio
    async def test_get_leagues_with_country_filter(self, api_client):
        """Test get_leagues with country filter."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.get_leagues(country="England")
            
            # Assert
            assert result.success
            call_kwargs = mock_request.call_args.kwargs
            assert call_kwargs['params']['country'] == 'England'
    
    @pytest.mark.asyncio
    async def test_get_fixtures_basic(self, api_client):
        """Test get_fixtures with basic parameters."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.get_fixtures(league_id=39, season=2023)
            
            # Assert
            assert result.success
            call_kwargs = mock_request.call_args.kwargs
            assert call_kwargs['params']['league'] == 39
            assert call_kwargs['params']['season'] == 2023
    
    @pytest.mark.asyncio
    async def test_get_fixtures_with_date_range(self, api_client):
        """Test get_fixtures with date range for incremental updates."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.get_fixtures(
                league_id=39,
                season=2023,
                from_date="2023-01-01",
                to_date="2023-01-31"
            )
            
            # Assert
            assert result.success
            call_kwargs = mock_request.call_args.kwargs
            assert call_kwargs['params']['from'] == '2023-01-01'
            assert call_kwargs['params']['to'] == '2023-01-31'
    
    @pytest.mark.asyncio
    async def test_get_fixture_odds(self, api_client):
        """Test get_fixture_odds."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client.get_fixture_odds(fixture_id=12345)
            
            # Assert
            assert result.success
            call_kwargs = mock_request.call_args.kwargs
            assert call_kwargs['params']['fixture'] == 12345


class TestErrorHandling:
    """Tests for error handling scenarios."""
    
    @pytest.mark.asyncio
    async def test_429_error_triggers_retry(self, api_client):
        """Test that 429 error triggers retry with backoff."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Too Many Requests",
            request=Mock(),
            response=mock_response
        )
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client._make_request("GET", "/test")
            
            # Assert - should have retried multiple times
            assert mock_request.call_count > 1
            assert not result.success
            assert result.status_code == 429
    
    @pytest.mark.asyncio
    async def test_timeout_handling(self, api_client):
        """Test timeout after 30 seconds."""
        # Arrange
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.side_effect = httpx.TimeoutException("Timeout")
            
            # Act
            result = await api_client._make_request("GET", "/test")
            
            # Assert - should have retried
            assert mock_request.call_count > 1
            assert not result.success
    
    @pytest.mark.asyncio
    async def test_malformed_json_response(self, api_client):
        """Test handling of malformed JSON response."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.side_effect = ValueError("Invalid JSON")
        mock_response.raise_for_status = Mock()
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await api_client._make_request("GET", "/test")
            
            # Assert
            assert not result.success
            assert "Invalid JSON" in result.error
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_failures(self, api_client):
        """Test circuit breaker opens after consecutive failures."""
        # Arrange
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Internal Server Error",
            request=Mock(),
            response=mock_response
        )
        
        with patch.object(api_client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act - make multiple failing requests
            for _ in range(6):
                try:
                    await api_client._make_request("GET", "/test")
                except:
                    pass
            
            # Assert - circuit breaker should have opened
            status = api_client.circuit_breaker.get_status()
            assert status['state'] == 'OPEN' or status['total_failures'] >= 5


class TestRateLimiting:
    """Tests for rate limiting functionality."""
    
    @pytest.mark.asyncio
    async def test_rate_limiter_status(self, api_client):
        """Test getting rate limiter status."""
        # Act
        status = api_client.get_rate_limit_status()
        
        # Assert
        assert 'requests_per_minute' in status
        assert 'current_count' in status
        assert 'throttle_limit' in status
        assert status['requests_per_minute'] == 100
