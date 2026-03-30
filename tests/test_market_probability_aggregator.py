"""
Unit tests for MarketProbabilityAggregator.

Tests the aggregation of scoreline probabilities into betting market probabilities.
"""

import pytest

from src.market_probability_aggregator import MarketProbabilityAggregator
from src.simulation_models import ScoreMatrix


class TestMarketProbabilityAggregator:
    """Test suite for MarketProbabilityAggregator."""
    
    def setup_method(self):
        """Setup test fixtures."""
        self.aggregator = MarketProbabilityAggregator()
    
    def create_sample_matrix(self):
        """Create a sample score matrix for testing."""
        # Simplified matrix with known probabilities
        probabilities = {
            "0-0": 0.10, "0-1": 0.08, "0-2": 0.04,
            "1-0": 0.12, "1-1": 0.15, "1-2": 0.08,
            "2-0": 0.09, "2-1": 0.12, "2-2": 0.07,
            "3-0": 0.05, "3-1": 0.04, "3-2": 0.03,
            "4-0": 0.01, "4-1": 0.01, "4-2": 0.01,
        }
        
        # Fill remaining with small values to sum to 1.0
        remaining = 1.0 - sum(probabilities.values())
        for i in range(7):
            for j in range(7):
                key = f"{i}-{j}"
                if key not in probabilities:
                    probabilities[key] = remaining / 34  # Distribute evenly
        
        return ScoreMatrix(
            probabilities=probabilities,
            total_probability=1.0,
            most_likely_scores=[]
        )
    
    def test_1x2_market_sums_to_one(self):
        """Test that 1X2 probabilities sum to 1.0."""
        matrix = self.create_sample_matrix()
        
        home_win, draw, away_win = self.aggregator.aggregate_1x2_market(matrix)
        
        total = home_win + draw + away_win
        assert abs(total - 1.0) < 0.001
    
    def test_1x2_home_win_calculation(self):
        """Test home win probability calculation."""
        matrix = self.create_sample_matrix()
        
        home_win, _, _ = self.aggregator.aggregate_1x2_market(matrix)
        
        # Home win = sum of all i > j
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) > int(score.split('-')[1])
        )
        expected = round(expected, 4)
        
        assert home_win == expected
    
    def test_1x2_draw_calculation(self):
        """Test draw probability calculation."""
        matrix = self.create_sample_matrix()
        
        _, draw, _ = self.aggregator.aggregate_1x2_market(matrix)
        
        # Draw = sum of all i = j
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) == int(score.split('-')[1])
        )
        expected = round(expected, 4)
        
        assert draw == expected
    
    def test_1x2_away_win_calculation(self):
        """Test away win probability calculation."""
        matrix = self.create_sample_matrix()
        
        _, _, away_win = self.aggregator.aggregate_1x2_market(matrix)
        
        # Away win = sum of all i < j
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) < int(score.split('-')[1])
        )
        expected = round(expected, 4)
        
        assert away_win == expected
    
    def test_over_under_market_sums_to_one(self):
        """Test that Over/Under probabilities sum to 1.0."""
        matrix = self.create_sample_matrix()
        
        over, under = self.aggregator.aggregate_over_under_market(matrix)
        
        total = over + under
        assert abs(total - 1.0) < 0.001
    
    def test_over_25_calculation(self):
        """Test over 2.5 probability calculation."""
        matrix = self.create_sample_matrix()
        
        over, _ = self.aggregator.aggregate_over_under_market(matrix)
        
        # Over 2.5 = sum of all i + j > 2
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) + int(score.split('-')[1]) > 2
        )
        expected = round(expected, 4)
        
        assert over == expected
    
    def test_under_25_calculation(self):
        """Test under 2.5 probability calculation."""
        matrix = self.create_sample_matrix()
        
        _, under = self.aggregator.aggregate_over_under_market(matrix)
        
        # Under 2.5 = sum of all i + j <= 2
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) + int(score.split('-')[1]) <= 2
        )
        expected = round(expected, 4)
        
        assert under == expected
    
    def test_btts_market_sums_to_one(self):
        """Test that BTTS probabilities sum to 1.0."""
        matrix = self.create_sample_matrix()
        
        yes, no = self.aggregator.aggregate_btts_market(matrix)
        
        total = yes + no
        assert abs(total - 1.0) < 0.001
    
    def test_btts_yes_calculation(self):
        """Test BTTS yes probability calculation."""
        matrix = self.create_sample_matrix()
        
        yes, _ = self.aggregator.aggregate_btts_market(matrix)
        
        # BTTS yes = sum of all i > 0 AND j > 0
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) > 0 and int(score.split('-')[1]) > 0
        )
        expected = round(expected, 4)
        
        assert yes == expected
    
    def test_btts_no_calculation(self):
        """Test BTTS no probability calculation."""
        matrix = self.create_sample_matrix()
        
        _, no = self.aggregator.aggregate_btts_market(matrix)
        
        # BTTS no = sum of all i = 0 OR j = 0
        expected = sum(
            prob for score, prob in matrix.probabilities.items()
            if int(score.split('-')[0]) == 0 or int(score.split('-')[1]) == 0
        )
        expected = round(expected, 4)
        
        assert no == expected
    
    def test_aggregate_all_markets(self):
        """Test aggregating all markets at once."""
        matrix = self.create_sample_matrix()
        
        result = self.aggregator.aggregate_all_markets(matrix)
        
        # Check all fields are present
        assert result.prob_home_win >= 0
        assert result.prob_draw >= 0
        assert result.prob_away_win >= 0
        assert result.prob_over_25 >= 0
        assert result.prob_under_25 >= 0
        assert result.prob_btts_yes >= 0
        assert result.prob_btts_no >= 0
        
        # Check consistency
        assert abs(result.prob_home_win + result.prob_draw + result.prob_away_win - 1.0) < 0.001
        assert abs(result.prob_over_25 + result.prob_under_25 - 1.0) < 0.001
        assert abs(result.prob_btts_yes + result.prob_btts_no - 1.0) < 0.001
    
    def test_high_scoring_match_favors_over(self):
        """Test that high expected goals leads to higher over probability."""
        # Create matrix with high scoring probabilities
        probabilities = {}
        for i in range(7):
            for j in range(7):
                key = f"{i}-{j}"
                # Higher probabilities for higher scores
                if i + j > 2:
                    probabilities[key] = 0.015
                else:
                    probabilities[key] = 0.005
        
        # Normalize
        total = sum(probabilities.values())
        probabilities = {k: v/total for k, v in probabilities.items()}
        
        matrix = ScoreMatrix(
            probabilities=probabilities,
            total_probability=1.0,
            most_likely_scores=[]
        )
        
        over, under = self.aggregator.aggregate_over_under_market(matrix)
        
        assert over > under
    
    def test_low_scoring_match_favors_under(self):
        """Test that low expected goals leads to higher under probability."""
        # Create matrix with low scoring probabilities
        probabilities = {}
        for i in range(7):
            for j in range(7):
                key = f"{i}-{j}"
                # Higher probabilities for lower scores
                if i + j <= 2:
                    probabilities[key] = 0.03
                else:
                    probabilities[key] = 0.01
        
        # Normalize
        total = sum(probabilities.values())
        probabilities = {k: v/total for k, v in probabilities.items()}
        
        matrix = ScoreMatrix(
            probabilities=probabilities,
            total_probability=1.0,
            most_likely_scores=[]
        )
        
        over, under = self.aggregator.aggregate_over_under_market(matrix)
        
        assert under > over
    
    def test_decimal_precision(self):
        """Test that probabilities are rounded to 4 decimal places."""
        matrix = self.create_sample_matrix()
        
        result = self.aggregator.aggregate_all_markets(matrix)
        
        # Check all probabilities have at most 4 decimal places
        for prob in [
            result.prob_home_win, result.prob_draw, result.prob_away_win,
            result.prob_over_25, result.prob_under_25,
            result.prob_btts_yes, result.prob_btts_no
        ]:
            str_prob = f"{prob:.10f}"
            decimal_part = str_prob.split('.')[1]
            decimal_part = decimal_part.rstrip('0')
            assert len(decimal_part) <= 4
