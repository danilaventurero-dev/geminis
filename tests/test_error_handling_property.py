"""
Property-based tests for error handling utilities.

These tests verify universal properties of error handling using Hypothesis
to generate a wide range of test inputs.

Feature: sports-betting-api-integration
Requirements: 6.4
"""

import pytest
from hypothesis import given, settings, strategies as st
from unittest.mock import patch

from src.error_handling import log_error_with_context


class TestErrorLoggingWithStackTrace:
    """
    Property 13: Error Logging with Stack Trace
    
    **Validates: Requirements 6.4**
    
    For any error or exception that occurs in the system, the logging system must
    record an entry with ERROR level that includes the complete stack trace and
    error context.
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        error_message=st.text(min_size=1, max_size=200),
        operation=st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N'))),
        user_id=st.integers(min_value=1, max_value=999999),
    )
    def test_property_13_error_logging_with_stack_trace(self, error_message, operation, user_id):
        """
        Feature: sports-betting-api-integration, Property 13: Error Logging with Stack Trace
        
        Test that all errors are logged with complete stack trace and context.
        """
        with patch('src.error_handling.logger') as mock_logger:
            try:
                # Raise an error with the generated message
                raise ValueError(error_message)
            except ValueError as e:
                # Log the error with context
                context = {
                    'operation': operation,
                    'user_id': user_id,
                }
                log_error_with_context(e, context)
            
            # Property 1: logger.error must be called
            assert mock_logger.error.called, "logger.error should be called for any error"
            
            # Property 2: Call must include stack_trace
            call_kwargs = mock_logger.error.call_args[1]
            assert 'stack_trace' in call_kwargs, "Error log must include stack_trace"
            
            # Property 3: Stack trace must be non-empty string
            assert isinstance(call_kwargs['stack_trace'], str), "Stack trace must be a string"
            assert len(call_kwargs['stack_trace']) > 0, "Stack trace must not be empty"
            
            # Property 4: Call must include error information
            assert 'error' in call_kwargs, "Error log must include error message"
            assert 'error_type' in call_kwargs, "Error log must include error type"
            
            # Property 5: Error type must match the exception type
            assert call_kwargs['error_type'] == 'ValueError', "Error type must match exception type"
            
            # Property 6: Context must be included
            assert call_kwargs['operation'] == operation, "Context operation must be included"
            assert call_kwargs['user_id'] == user_id, "Context user_id must be included"
    
    @settings(max_examples=50, deadline=None)
    @given(
        context_keys=st.lists(
            st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L',))),
            min_size=1,
            max_size=10,
            unique=True
        ),
        context_values=st.lists(
            st.one_of(
                st.integers(),
                st.text(min_size=0, max_size=50),
                st.floats(allow_nan=False, allow_infinity=False),
                st.booleans()
            ),
            min_size=1,
            max_size=10
        )
    )
    def test_property_13_arbitrary_context_preserved(self, context_keys, context_values):
        """
        Feature: sports-betting-api-integration, Property 13: Error Logging with Stack Trace
        
        Test that arbitrary context information is preserved in error logs.
        """
        # Ensure we have matching keys and values
        context = dict(zip(context_keys[:len(context_values)], context_values[:len(context_keys)]))
        
        with patch('src.error_handling.logger') as mock_logger:
            try:
                raise RuntimeError("Test error")
            except RuntimeError as e:
                log_error_with_context(e, context)
            
            # Property: All context keys must be present in the log
            call_kwargs = mock_logger.error.call_args[1]
            
            for key, value in context.items():
                assert key in call_kwargs, f"Context key '{key}' must be in log"
                assert call_kwargs[key] == value, f"Context value for '{key}' must match"
