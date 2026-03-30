"""
Unit tests for GoalDistributionService.

Tests the Poisson distribution calculation, normalization, and validation.
"""

import pytest
import math

from src.goal_distribution_service import GoalDistributionService


class TestGoalDistributionService:
    """Test suite for GoalDistributionService."""
    
    def setup_method(self):
        """Setup test fixtures."""
        self.service = GoalDistributionService()
    
    def test_calculate_distribution_valid_input(self):
        """Test distribution calculation with valid input."""
        expected_goals = 1.5
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        assert result.expected_goals == expected_goals
        assert len(result.probabilities) == 7
        assert all(0 <= p <= 1 for p in result.probabilities)
    
    def test_distribution_sums_to_one(self):
        """Test that probabilities sum to approximately 1.0."""
        expected_goals = 1.5
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        total = sum(result.probabilities)
        assert abs(total - 1.0) < 0.001
    
    def test_poisson_formula_correctness(self):
        """Test Poisson formula against manual calculation."""
        expected_goals = 1.0
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        # For λ=1.0, P(0) = e^-1 ≈ 0.3679
        expected_p0 = math.exp(-1.0)
        assert abs(result.probabilities[0] - expected_p0) < 0.0001
        
        # For λ=1.0, P(1) = 1 * e^-1 / 1! ≈ 0.3679
        expected_p1 = 1.0 * math.exp(-1.0) / 1
        assert abs(result.probabilities[1] - expected_p1) < 0.0001
    
    def test_normalization_applied_when_needed(self):
        """Test that normalization is applied for high expected goals."""
        expected_goals = 4.5  # High value, truncation will lose probability
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        # Should be normalized
        assert result.is_normalized
        
        # Should still sum to 1.0
        total = sum(result.probabilities)
        assert abs(total - 1.0) < 0.001
    
    def test_no_normalization_for_low_expected_goals(self):
        """Test that normalization is not applied for low expected goals."""
        expected_goals = 0.5  # Low value, truncation loses little probability
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        # Should not need normalization
        assert not result.is_normalized
    
    def test_validation_rejects_too_low(self):
        """Test that expected_goals < 0.1 is rejected."""
        with pytest.raises(ValueError, match="too low"):
            self.service.calculate_poisson_distribution(0.05)
    
    def test_validation_rejects_too_high(self):
        """Test that expected_goals > 5.0 is rejected."""
        with pytest.raises(ValueError, match="too high"):
            self.service.calculate_poisson_distribution(5.5)
    
    def test_edge_case_minimum_value(self):
        """Test edge case with minimum valid value."""
        result = self.service.calculate_poisson_distribution(0.1)
        
        assert len(result.probabilities) == 7
        assert sum(result.probabilities) > 0.999
    
    def test_edge_case_maximum_value(self):
        """Test edge case with maximum valid value."""
        result = self.service.calculate_poisson_distribution(5.0)
        
        assert len(result.probabilities) == 7
        assert result.is_normalized  # High value should require normalization
    
    def test_probabilities_decrease_for_low_expected_goals(self):
        """Test that probabilities generally decrease for low expected goals."""
        expected_goals = 0.5
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        # For low λ, P(0) should be highest
        assert result.probabilities[0] > result.probabilities[1]
        assert result.probabilities[1] > result.probabilities[2]
    
    def test_decimal_precision(self):
        """Test that probabilities are rounded to 6 decimal places."""
        expected_goals = 1.5
        
        result = self.service.calculate_poisson_distribution(expected_goals)
        
        for prob in result.probabilities:
            # Check that there are at most 6 decimal places
            str_prob = f"{prob:.10f}"
            decimal_part = str_prob.split('.')[1]
            # Remove trailing zeros
            decimal_part = decimal_part.rstrip('0')
            assert len(decimal_part) <= 6
