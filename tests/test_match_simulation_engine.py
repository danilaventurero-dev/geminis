"""
Integration tests for MatchSimulationEngine.

Tests the complete simulation flow from expected goals to market probabilities.
"""

import pytest
from unittest.mock import Mock, AsyncMock
from datetime import datetime

from src.match_simulation_engine import MatchSimulationEngine
from src.goal_distribution_service import GoalDistributionService
from src.score_matrix_builder import ScoreMatrixBuilder
from src.market_probability_aggregator import MarketProbabilityAggregator
from src.prediction_models import ExpectedGoalsResult


class TestMatchSimulationEngine:
    """Test suite for MatchSimulationEngine."""
    
    def setup_method(self):
        """Setup test fixtures."""
        self.goal_dist_service = GoalDistributionService()
        self.score_matrix_builder = ScoreMatrixBuilder()
        self.market_aggregator = MarketProbabilityAggregator()
        
        # Mock database manager
        self.db_manager = Mock()
        self.db_manager._get_session = AsyncMock()
        
        self.engine = MatchSimulationEngine(
            self.goal_dist_service,
            self.score_matrix_builder,
            self.market_aggregator,
            self.db_manager
        )
    
    @pytest.mark.asyncio
    async def test_simulate_match_success(self):
        """Test successful match simulation."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=1.5,
            expected_away_goals=1.2
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.error_message is None
        assert result.expected_home_goals == 1.5
        assert result.expected_away_goals == 1.2
        assert 0 <= result.prob_home_win <= 1
        assert 0 <= result.prob_draw <= 1
        assert 0 <= result.prob_away_win <= 1
        assert len(result.score_matrix) == 49
        assert len(result.top_10_scores) == 10
    
    @pytest.mark.asyncio
    async def test_simulate_match_probabilities_consistent(self):
        """Test that all market probabilities are consistent."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=1.8,
            expected_away_goals=1.3
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        # 1X2 consistency
        total_1x2 = result.prob_home_win + result.prob_draw + result.prob_away_win
        assert abs(total_1x2 - 1.0) < 0.001
        
        # Over/Under consistency
        total_ou = result.prob_over_25 + result.prob_under_25
        assert abs(total_ou - 1.0) < 0.001
        
        # BTTS consistency
        total_btts = result.prob_btts_yes + result.prob_btts_no
        assert abs(total_btts - 1.0) < 0.001
    
    @pytest.mark.asyncio
    async def test_simulate_match_missing_home_goals(self):
        """Test simulation with missing home expected goals."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=None,
            expected_away_goals=1.2
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.error_message is not None
        assert "expected_home_goals" in result.error_message
    
    @pytest.mark.asyncio
    async def test_simulate_match_missing_away_goals(self):
        """Test simulation with missing away expected goals."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=1.5,
            expected_away_goals=None
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.error_message is not None
        assert "expected_away_goals" in result.error_message
    
    @pytest.mark.asyncio
    async def test_simulate_match_with_error_message(self):
        """Test simulation when input has error message."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=1.5,
            expected_away_goals=1.2,
            error_message="Insufficient data"
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.error_message == "Insufficient data"
    
    @pytest.mark.asyncio
    async def test_simulate_match_invalid_expected_goals(self):
        """Test simulation with invalid expected goals."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=10.0,  # Too high
            expected_away_goals=1.2
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.error_message is not None
        assert "Validation error" in result.error_message
    
    @pytest.mark.asyncio
    async def test_simulate_match_high_home_advantage(self):
        """Test that higher home xG leads to higher home win probability."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=2.5,
            expected_away_goals=0.8
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.prob_home_win > result.prob_away_win
        assert result.prob_home_win > result.prob_draw
    
    @pytest.mark.asyncio
    async def test_simulate_match_high_away_advantage(self):
        """Test that higher away xG leads to higher away win probability."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=0.8,
            expected_away_goals=2.5
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.prob_away_win > result.prob_home_win
        assert result.prob_away_win > result.prob_draw
    
    @pytest.mark.asyncio
    async def test_simulate_match_balanced_teams(self):
        """Test simulation with balanced teams."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=1.5,
            expected_away_goals=1.5
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        # Home should still have slight advantage due to home factor in real scenarios
        # But in pure Poisson, they should be similar
        assert abs(result.prob_home_win - result.prob_away_win) < 0.1
    
    @pytest.mark.asyncio
    async def test_simulate_match_high_scoring(self):
        """Test that high xG leads to higher over probability."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=2.5,
            expected_away_goals=2.0
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.prob_over_25 > result.prob_under_25
        assert result.prob_btts_yes > result.prob_btts_no
    
    @pytest.mark.asyncio
    async def test_simulate_match_low_scoring(self):
        """Test that low xG leads to higher under probability."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=0.5,
            expected_away_goals=0.6
        )
        
        result = await self.engine.simulate_match(xg_result)
        
        assert result.prob_under_25 > result.prob_over_25
    
    @pytest.mark.asyncio
    async def test_simulate_batch_success(self):
        """Test batch simulation of multiple matches."""
        xg_results = [
            ExpectedGoalsResult(None, 1.5, 1.2),
            ExpectedGoalsResult(None, 2.0, 1.0),
            ExpectedGoalsResult(None, 0.8, 1.8),
        ]
        
        results = await self.engine.simulate_batch(xg_results)
        
        assert len(results) == 3
        assert all(r.error_message is None for r in results)
    
    @pytest.mark.asyncio
    async def test_simulate_batch_with_errors(self):
        """Test batch simulation with some errors."""
        xg_results = [
            ExpectedGoalsResult(None, 1.5, 1.2),
            ExpectedGoalsResult(None, None, 1.0),  # Missing home
            ExpectedGoalsResult(None, 0.8, 1.8),
        ]
        
        results = await self.engine.simulate_batch(xg_results)
        
        assert len(results) == 3
        assert results[0].error_message is None
        assert results[1].error_message is not None
        assert results[2].error_message is None
    
    @pytest.mark.asyncio
    async def test_simulate_batch_maintains_order(self):
        """Test that batch results maintain input order."""
        xg_results = [
            ExpectedGoalsResult(None, 1.0, 1.0),
            ExpectedGoalsResult(None, 2.0, 2.0),
            ExpectedGoalsResult(None, 3.0, 3.0),
        ]
        
        results = await self.engine.simulate_batch(xg_results)
        
        assert results[0].expected_home_goals == 1.0
        assert results[1].expected_home_goals == 2.0
        assert results[2].expected_home_goals == 3.0
    
    @pytest.mark.asyncio
    async def test_reproducibility(self):
        """Test that same inputs produce same outputs."""
        xg_result = ExpectedGoalsResult(
            match_id=None,
            expected_home_goals=1.5,
            expected_away_goals=1.2
        )
        
        result1 = await self.engine.simulate_match(xg_result)
        result2 = await self.engine.simulate_match(xg_result)
        
        assert result1.prob_home_win == result2.prob_home_win
        assert result1.prob_draw == result2.prob_draw
        assert result1.prob_away_win == result2.prob_away_win
        assert result1.prob_over_25 == result2.prob_over_25
        assert result1.prob_under_25 == result2.prob_under_25
        assert result1.prob_btts_yes == result2.prob_btts_yes
        assert result1.prob_btts_no == result2.prob_btts_no
        assert result1.score_matrix == result2.score_matrix
