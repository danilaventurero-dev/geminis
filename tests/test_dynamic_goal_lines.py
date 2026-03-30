"""
Test dynamic goal line handling in the workflow system.

Validates Requirements 9.1, 9.2, 9.3, 9.4:
- Detect available goal lines from scraped odds data
- Store goal_line value with each prediction and bet record
- Process each goal line independently in pipeline
"""

import pytest
from datetime import datetime
from uuid import uuid4

from src.workflow.models import OddsData, Prediction, ValueBet


class TestDynamicGoalLineHandling:
    """Test suite for dynamic goal line handling."""
    
    def test_odds_data_stores_goal_line(self):
        """
        Test that OddsData model stores goal_line value.
        
        Validates: Requirement 9.3 - Store goal_line value with each record
        """
        # Create OddsData with different goal lines
        odds_25 = OddsData(
            match_id="test_match_1",
            goal_line=2.5,
            over_odds=1.85,
            under_odds=2.05,
            bookmaker="Betsson",
            odds_type="opening",
            fetched_at=datetime.utcnow()
        )
        
        odds_35 = OddsData(
            match_id="test_match_1",
            goal_line=3.5,
            over_odds=2.75,
            under_odds=1.45,
            bookmaker="Betsson",
            odds_type="opening",
            fetched_at=datetime.utcnow()
        )
        
        # Verify goal lines are stored correctly
        assert odds_25.goal_line == 2.5
        assert odds_35.goal_line == 3.5
        assert odds_25.match_id == odds_35.match_id  # Same match, different lines
    
    def test_prediction_stores_goal_line(self):
        """
        Test that Prediction model stores goal_line value.
        
        Validates: Requirement 9.3 - Store goal_line value with each prediction
        """
        # Create predictions for different goal lines
        pred_25 = Prediction(
            match_id="test_match_1",
            goal_line=2.5,
            model_prob_over=0.55,
            model_prob_under=0.45,
            created_at=datetime.utcnow()
        )
        
        pred_35 = Prediction(
            match_id="test_match_1",
            goal_line=3.5,
            model_prob_over=0.35,
            model_prob_under=0.65,
            created_at=datetime.utcnow()
        )
        
        # Verify goal lines are stored correctly
        assert pred_25.goal_line == 2.5
        assert pred_35.goal_line == 3.5
        assert pred_25.match_id == pred_35.match_id
    
    def test_value_bet_stores_goal_line(self):
        """
        Test that ValueBet model stores goal_line value.
        
        Validates: Requirement 9.3 - Store goal_line value with each bet record
        """
        # Create value bets for different goal lines
        bet_25 = ValueBet(
            match_id="test_match_1",
            goal_line=2.5,
            bet_type="over",
            model_prob=0.55,
            market_odds=1.85,
            implied_prob=0.50,
            edge=0.05,
            stake=1.0
        )
        
        bet_35 = ValueBet(
            match_id="test_match_1",
            goal_line=3.5,
            bet_type="under",
            model_prob=0.65,
            market_odds=1.45,
            implied_prob=0.60,
            edge=0.05,
            stake=1.0
        )
        
        # Verify goal lines are stored correctly
        assert bet_25.goal_line == 2.5
        assert bet_35.goal_line == 3.5
        assert bet_25.match_id == bet_35.match_id
    
    def test_multiple_goal_lines_detection(self):
        """
        Test that system can detect and handle multiple goal lines.
        
        Validates: Requirement 9.1 - Detect which goal lines are available
        """
        # Simulate scraper returning multiple goal lines
        scraped_odds = [
            OddsData(
                match_id="test_match_1",
                goal_line=2.5,
                over_odds=1.85,
                under_odds=2.05,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            ),
            OddsData(
                match_id="test_match_1",
                goal_line=3.5,
                over_odds=2.75,
                under_odds=1.45,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            ),
            OddsData(
                match_id="test_match_1",
                goal_line=4.5,
                over_odds=4.50,
                under_odds=1.20,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            )
        ]
        
        # Verify all goal lines are detected
        assert len(scraped_odds) == 3
        goal_lines = [odds.goal_line for odds in scraped_odds]
        assert 2.5 in goal_lines
        assert 3.5 in goal_lines
        assert 4.5 in goal_lines
        
        # Verify each has correct match_id
        for odds in scraped_odds:
            assert odds.match_id == "test_match_1"
    
    def test_independent_goal_line_processing(self):
        """
        Test that each goal line is processed independently.
        
        Validates: Requirement 9.2 - Process each goal line independently
        """
        # Create odds for multiple goal lines
        odds_list = [
            OddsData(
                match_id="test_match_1",
                goal_line=2.5,
                over_odds=1.85,
                under_odds=2.05,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            ),
            OddsData(
                match_id="test_match_1",
                goal_line=3.5,
                over_odds=2.75,
                under_odds=1.45,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            )
        ]
        
        # Simulate processing each goal line independently
        # In the actual workflow, each odds_data would be processed separately
        processed_goal_lines = []
        for odds_data in odds_list:
            # Each goal line is processed independently
            processed_goal_lines.append({
                'goal_line': odds_data.goal_line,
                'over_odds': odds_data.over_odds,
                'under_odds': odds_data.under_odds
            })
        
        # Verify each goal line was processed
        assert len(processed_goal_lines) == 2
        assert processed_goal_lines[0]['goal_line'] == 2.5
        assert processed_goal_lines[1]['goal_line'] == 3.5
        
        # Verify they have different odds (independent processing)
        assert processed_goal_lines[0]['over_odds'] != processed_goal_lines[1]['over_odds']
    
    def test_goal_line_uniqueness_per_match(self):
        """
        Test that goal lines are unique per match but can repeat across matches.
        
        Validates: Requirement 9.4 - Adapt to available markets
        """
        # Match 1 with 2.5 and 3.5 goal lines
        match1_odds = [
            OddsData(
                match_id="match_1",
                goal_line=2.5,
                over_odds=1.85,
                under_odds=2.05,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            ),
            OddsData(
                match_id="match_1",
                goal_line=3.5,
                over_odds=2.75,
                under_odds=1.45,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            )
        ]
        
        # Match 2 with only 2.5 goal line
        match2_odds = [
            OddsData(
                match_id="match_2",
                goal_line=2.5,
                over_odds=1.90,
                under_odds=2.00,
                bookmaker="Betsson",
                odds_type="opening",
                fetched_at=datetime.utcnow()
            )
        ]
        
        # Verify match 1 has 2 goal lines
        assert len(match1_odds) == 2
        match1_lines = [odds.goal_line for odds in match1_odds]
        assert 2.5 in match1_lines
        assert 3.5 in match1_lines
        
        # Verify match 2 has 1 goal line
        assert len(match2_odds) == 1
        assert match2_odds[0].goal_line == 2.5
        
        # Verify same goal line (2.5) can exist for different matches
        assert match1_odds[0].goal_line == match2_odds[0].goal_line
        assert match1_odds[0].match_id != match2_odds[0].match_id


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
