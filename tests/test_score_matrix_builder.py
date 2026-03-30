"""
Unit tests for ScoreMatrixBuilder.

Tests the score matrix construction, independence assumption, and consistency checks.
"""

import pytest

from src.score_matrix_builder import ScoreMatrixBuilder
from src.simulation_models import GoalDistribution


class TestScoreMatrixBuilder:
    """Test suite for ScoreMatrixBuilder."""
    
    def setup_method(self):
        """Setup test fixtures."""
        self.builder = ScoreMatrixBuilder()
    
    def test_build_matrix_completeness(self):
        """Test that matrix contains exactly 49 scorelines."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        assert len(result.probabilities) == 49  # 7x7 matrix
    
    def test_all_scorelines_present(self):
        """Test that all scorelines from 0-0 to 6-6 are present."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        # Check all combinations exist
        for i in range(7):
            for j in range(7):
                key = f"{i}-{j}"
                assert key in result.probabilities
    
    def test_independence_assumption(self):
        """Test that P(i-j) = P(home=i) * P(away=j)."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        # Check independence for a few scorelines
        expected_00 = round(home_dist.probabilities[0] * away_dist.probabilities[0], 6)
        assert result.probabilities["0-0"] == expected_00
        
        expected_11 = round(home_dist.probabilities[1] * away_dist.probabilities[1], 6)
        assert result.probabilities["1-1"] == expected_11
        
        expected_21 = round(home_dist.probabilities[2] * away_dist.probabilities[1], 6)
        assert result.probabilities["2-1"] == expected_21
    
    def test_total_probability_near_one(self):
        """Test that sum of all probabilities is approximately 1.0."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.005],
            is_normalized=True
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.002],
            is_normalized=True
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        assert abs(result.total_probability - 1.0) < 0.001
    
    def test_top_10_scores_extracted(self):
        """Test that top 10 most likely scores are extracted."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        assert len(result.most_likely_scores) == 10
    
    def test_top_scores_ordered_descending(self):
        """Test that top scores are ordered by probability (descending)."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        # Check that probabilities are in descending order
        probs = [prob for _, prob in result.most_likely_scores]
        assert probs == sorted(probs, reverse=True)
    
    def test_most_likely_score_is_reasonable(self):
        """Test that most likely score makes sense given expected goals."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        most_likely_score, _ = result.most_likely_scores[0]
        
        # For xG around 1.5 and 1.2, most likely should be 1-1 or 1-0
        assert most_likely_score in ["1-1", "1-0", "0-1", "2-1"]
    
    def test_all_probabilities_positive(self):
        """Test that all probabilities are non-negative."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        assert all(p >= 0 for p in result.probabilities.values())
    
    def test_all_probabilities_less_than_one(self):
        """Test that all individual probabilities are <= 1.0."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        assert all(p <= 1.0 for p in result.probabilities.values())
    
    def test_decimal_precision(self):
        """Test that probabilities are rounded to 6 decimal places."""
        home_dist = GoalDistribution(
            expected_goals=1.5,
            probabilities=[0.223, 0.335, 0.251, 0.125, 0.047, 0.014, 0.004],
            is_normalized=False
        )
        away_dist = GoalDistribution(
            expected_goals=1.2,
            probabilities=[0.301, 0.361, 0.217, 0.087, 0.026, 0.006, 0.001],
            is_normalized=False
        )
        
        result = self.builder.build_score_matrix(home_dist, away_dist)
        
        for prob in result.probabilities.values():
            str_prob = f"{prob:.10f}"
            decimal_part = str_prob.split('.')[1]
            decimal_part = decimal_part.rstrip('0')
            assert len(decimal_part) <= 6
