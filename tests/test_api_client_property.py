"""
Property-based tests for API Client.

These tests validate universal properties of the API Client component using
Hypothesis for property-based testing.

Feature: sports-betting-api-integration
"""

import pytest
from hypothesis import given, settings, strategies as st
from unittest.mock import AsyncMock, Mock, patch
import httpx

from src.api_client import APIClient, APIResponse
from src.config_models import APIConfig


# Strategies for test data generation
api_config_strategy = st.builds(
    APIConfig,
    api_url=st.just("https://api-football-v1.p.rapidapi.com/v3"),
    api_key=st.text(min_size=10, max_size=50, alphabet=st.characters(min_codepoint=48, max_codepoint=122)),
    connection_timeout=st.integers(min_value=1, max_value=10),
    read_timeout=st.integers(min_value=10, max_value=60),
    max_retries=st.integers(min_value=1, max_value=10),
    rate_limit_per_minute=st.integers(min_value=10, max_value=300)
)


class TestAuthenticationTokenInclusion:
    """
    Property 1: Authentication Token Inclusion
    
    For any HTTP request made by the API Client to the external API,
    the request headers must include a valid Authentication Token.
    
    Validates: Requirements 1.4
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        api_key=st.text(min_size=10, max_size=50, alphabet=st.characters(min_codepoint=48, max_codepoint=122)),
        endpoint=st.sampled_from(["/leagues", "/fixtures", "/odds", "/status"])
    )
    async def test_property_1_authentication_token_in_headers(self, api_key, endpoint):
        """
        Feature: sports-betting-api-integration, Property 1: Authentication Token Inclusion
        
        For any HTTP request, the authentication token must be included in headers.
        """
        # Arrange
        config = APIConfig(
            api_url="https://api-football-v1.p.rapidapi.com/v3",
            api_key=api_key,
            connection_timeout=5,
            read_timeout=30,
            max_retries=3,
            rate_limit_per_minute=100
        )
        
        client = APIClient(config)
        
        # Mock the HTTP client
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            await client._make_request("GET", endpoint)
            
            # Assert - verify authentication token is in headers
            assert mock_request.called
            call_kwargs = mock_request.call_args.kwargs
            assert 'headers' in call_kwargs
            headers = call_kwargs['headers']
            assert 'x-rapidapi-key' in headers
            assert headers['x-rapidapi-key'] == api_key
        
        await client.close()


class TestHTTPMethodCorrectness:
    """
    Property 2: HTTP Method Correctness
    
    For any request to retrieve sports data, the API Client must use the GET HTTP method.
    
    Validates: Requirements 2.1
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        league_id=st.integers(min_value=1, max_value=1000),
        season=st.integers(min_value=2020, max_value=2024),
        fixture_id=st.integers(min_value=1, max_value=999999)
    )
    async def test_property_2_get_method_for_data_retrieval(self, league_id, season, fixture_id):
        """
        Feature: sports-betting-api-integration, Property 2: HTTP Method Correctness
        
        All data retrieval operations must use GET HTTP method.
        """
        # Arrange
        config = APIConfig(
            api_url="https://api-football-v1.p.rapidapi.com/v3",
            api_key="test-key-12345",
            connection_timeout=5,
            read_timeout=30,
            max_retries=3,
            rate_limit_per_minute=100
        )
        
        client = APIClient(config)
        
        # Mock the HTTP client
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act - test all data retrieval methods
            await client.get_leagues()
            await client.get_fixtures(league_id, season)
            await client.get_fixture_odds(fixture_id)
            
            # Assert - all calls should use GET method
            assert mock_request.call_count == 3
            for call in mock_request.call_args_list:
                assert call.kwargs['method'] == 'GET'
        
        await client.close()


class TestJSONParsingRoundTrip:
    """
    Property 3: JSON Parsing Round-Trip
    
    For any valid API response in JSON format, parsing the response should
    preserve the data structure and values.
    
    Validates: Requirements 2.2
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        response_data=st.fixed_dictionaries({
            'get': st.text(min_size=1, max_size=20),
            'parameters': st.dictionaries(st.text(min_size=1, max_size=10), st.text(min_size=1, max_size=20), max_size=5),
            'errors': st.lists(st.text(), max_size=0),
            'results': st.integers(min_value=0, max_value=100),
            'response': st.lists(st.dictionaries(st.text(min_size=1, max_size=10), st.text(min_size=1, max_size=20), max_size=5), max_size=10)
        })
    )
    async def test_property_3_json_parsing_preserves_data(self, response_data):
        """
        Feature: sports-betting-api-integration, Property 3: JSON Parsing Round-Trip
        
        Parsing JSON response should preserve all data structure and values.
        """
        # Arrange
        config = APIConfig(
            api_url="https://api-football-v1.p.rapidapi.com/v3",
            api_key="test-key-12345",
            connection_timeout=5,
            read_timeout=30,
            max_retries=3,
            rate_limit_per_minute=100
        )
        
        client = APIClient(config)
        
        # Mock the HTTP client
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = response_data
        mock_response.raise_for_status = Mock()
        
        with patch.object(client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Act
            result = await client._make_request("GET", "/test")
            
            # Assert - parsed data should match original
            assert result.success
            assert result.data == response_data
            assert result.data['get'] == response_data['get']
            assert result.data['results'] == response_data['results']
            assert result.data['response'] == response_data['response']
        
        await client.close()


class TestAPIRequestLogging:
    """
    Property 14: API Request Logging
    
    For any HTTP request made to the external API, the system must log an entry
    containing the timestamp, endpoint URL, HTTP method, and response status code.
    
    Validates: Requirements 7.1
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        endpoint=st.sampled_from(["/leagues", "/fixtures", "/odds"]),
        status_code=st.sampled_from([200, 400, 404, 429, 500])
    )
    async def test_property_14_api_request_logging(self, endpoint, status_code):
        """
        Feature: sports-betting-api-integration, Property 14: API Request Logging
        
        Every API request must be logged with endpoint, method, and status code.
        """
        # Arrange
        config = APIConfig(
            api_url="https://api-football-v1.p.rapidapi.com/v3",
            api_key="test-key-12345",
            connection_timeout=5,
            read_timeout=30,
            max_retries=1,  # Reduce retries for faster test
            rate_limit_per_minute=100
        )
        
        client = APIClient(config)
        
        # Mock the HTTP client
        mock_response = Mock()
        mock_response.status_code = status_code
        mock_response.json.return_value = {"response": []}
        
        if status_code >= 400:
            mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
                f"HTTP {status_code}",
                request=Mock(),
                response=mock_response
            )
        else:
            mock_response.raise_for_status = Mock()
        
        with patch.object(client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Patch the logging function to capture logs
            with patch('src.api_client.log_api_request') as mock_log:
                # Act
                try:
                    await client._make_request("GET", endpoint)
                except:
                    pass  # Ignore errors, we're testing logging
                
                # Assert - verify logging was called with required fields
                assert mock_log.called
                call_kwargs = mock_log.call_args.kwargs
                assert 'endpoint' in call_kwargs
                assert 'method' in call_kwargs
                assert 'status_code' in call_kwargs
                assert call_kwargs['endpoint'] == endpoint
                assert call_kwargs['method'] == 'GET'
                assert call_kwargs['status_code'] == status_code
        
        await client.close()


class TestPerformanceMetricsRecording:
    """
    Property 16: Performance Metrics Recording
    
    For any API request, the system must record performance metrics including
    the operation start time, end time, and duration.
    
    Validates: Requirements 7.4
    """
    
    @pytest.mark.asyncio
    @settings(max_examples=50, deadline=None)
    @given(
        endpoint=st.sampled_from(["/leagues", "/fixtures", "/odds"])
    )
    async def test_property_16_performance_metrics_recording(self, endpoint):
        """
        Feature: sports-betting-api-integration, Property 16: Performance Metrics Recording
        
        Every API request must record duration metrics.
        """
        # Arrange
        config = APIConfig(
            api_url="https://api-football-v1.p.rapidapi.com/v3",
            api_key="test-key-12345",
            connection_timeout=5,
            read_timeout=30,
            max_retries=3,
            rate_limit_per_minute=100
        )
        
        client = APIClient(config)
        
        # Mock the HTTP client
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": []}
        mock_response.raise_for_status = Mock()
        
        with patch.object(client.client, 'request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response
            
            # Patch the logging function to capture metrics
            with patch('src.api_client.log_api_request') as mock_log:
                # Act
                await client._make_request("GET", endpoint)
                
                # Assert - verify duration_ms was logged
                assert mock_log.called
                call_kwargs = mock_log.call_args.kwargs
                assert 'duration_ms' in call_kwargs
                assert isinstance(call_kwargs['duration_ms'], (int, float))
                assert call_kwargs['duration_ms'] >= 0
        
        await client.close()
