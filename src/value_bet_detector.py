"""
Value Bet Detection Engine.

Combines model predictions with market odds to identify value bets.
"""

import logging
from typing import List, Optional
from datetime import datetime
from uuid import UUID

from src.value_models import ValueBet, MarketOdds
from src.odds_calculator import OddsCalculator, StakeCalculator
from src.prediction_models import ExpectedGoalsResult
from src.simulation_models import SimulationResult


logger = logging.getLogger(__name__)


class ValueBetDetector:
    """Detector for identifying value bets."""
    
    def __init__(
        self,
        min_edge: float = 0.05,
        stake_calculator: Optional[StakeCalculator] = None
    ):
        """
        Initialize value bet detector.
        
        Args:
            min_edge: Minimum edge to consider a value bet (default 5%)
            stake_calculator: Custom stake calculator (optional)
        """
        self.min_edge = min_edge
        self.odds_calculator = OddsCalculator()
        self.stake_calculator = stake_calculator or StakeCalculator()
        logger.info(f"ValueBetDetector initialized (min_edge={min_edge})")
    
    def detect_value_bet(
        self,
        match_id: UUID,
        home_team: str,
        away_team: str,
        match_date: datetime,
        xg_result: ExpectedGoalsResult,
        sim_result: SimulationResult,
        market_odds: MarketOdds
    ) -> Optional[ValueBet]:
        """
        Detect if a match has a value bet opportunity.
        
        Args:
            match_id: Match UUID
            home_team: Home team name
            away_team: Away team name
            match_date: Match date
            xg_result: Expected goals calculation result
            sim_result: Match simulation result
            market_odds: Market odds
        
        Returns:
            ValueBet if value found, None otherwise
        """
        try:
            # Validate inputs
            if not market_odds.odds_over or not market_odds.odds_under:
                logger.warning(f"Missing odds for match {match_id}")
                return None
            
            if not self.odds_calculator.validate_odds(market_odds.odds_over):
                logger.warning(f"Invalid odds_over: {market_odds.odds_over}")
                return None
            
            if not self.odds_calculator.validate_odds(market_odds.odds_under):
                logger.warning(f"Invalid odds_under: {market_odds.odds_under}")
                return None
            
            # Calculate implied probabilities WITH margin
            implied_prob_over_raw = self.odds_calculator.calculate_implied_probability(
                market_odds.odds_over
            )
            implied_prob_under_raw = self.odds_calculator.calculate_implied_probability(
                market_odds.odds_under
            )
            
            # Remove bookmaker margin to get fair probabilities
            total_implied = implied_prob_over_raw + implied_prob_under_raw
            fair_prob_over = implied_prob_over_raw / total_implied
            fair_prob_under = implied_prob_under_raw / total_implied
            
            # Calculate margin for logging
            margin = total_implied - 1.0
            logger.debug(
                f"Match {match_id}: Margin removal - "
                f"Raw: {implied_prob_over_raw:.3f}/{implied_prob_under_raw:.3f}, "
                f"Margin: {margin:.3f}, "
                f"Fair: {fair_prob_over:.3f}/{fair_prob_under:.3f}"
            )
            
            # Calculate edges using FAIR probabilities (without margin)
            edge_over = self.odds_calculator.calculate_edge(
                sim_result.prob_over_25,
                fair_prob_over
            )
            edge_under = self.odds_calculator.calculate_edge(
                sim_result.prob_under_25,
                fair_prob_under
            )
            
            # Calculate confidence
            confidence = abs(sim_result.prob_over_25 - sim_result.prob_under_25)
            
            # Determine best bet (only check edge, no confidence filter)
            if edge_over >= self.min_edge and edge_over > edge_under:
                recommended_market = "OVER"
                recommended_odds = market_odds.odds_over
                recommended_edge = edge_over
                model_prob = sim_result.prob_over_25
            elif edge_under >= self.min_edge and edge_under > edge_over:
                recommended_market = "UNDER"
                recommended_odds = market_odds.odds_under
                recommended_edge = edge_under
                model_prob = sim_result.prob_under_25
            else:
                logger.debug(f"Match {match_id}: no edge >= {self.min_edge:.2%}")
                return None
            
            # Calculate stake
            stake = self.stake_calculator.calculate_stake(recommended_edge)
            
            if stake == 0:
                return None
            
            # Calculate expected value
            expected_value = self.odds_calculator.calculate_expected_value(
                model_prob,
                recommended_odds
            )
            
            # Create value bet
            value_bet = ValueBet(
                match_id=match_id,
                home_team=home_team,
                away_team=away_team,
                match_date=match_date,
                expected_home_goals=xg_result.expected_home_goals,
                expected_away_goals=xg_result.expected_away_goals,
                expected_total_goals=xg_result.expected_home_goals + xg_result.expected_away_goals,
                model_prob_over=sim_result.prob_over_25,
                model_prob_under=sim_result.prob_under_25,
                confidence=confidence,
                market_odds_over=market_odds.odds_over,
                market_odds_under=market_odds.odds_under,
                implied_prob_over=fair_prob_over,  # Using fair probability (margin removed)
                implied_prob_under=fair_prob_under,  # Using fair probability (margin removed)
                edge_over=edge_over,
                edge_under=edge_under,
                recommended_market=recommended_market,
                recommended_odds=recommended_odds,
                recommended_stake=stake,
                expected_value=expected_value,
                created_at=datetime.utcnow()
            )
            
            logger.info(
                f"Value bet found: {home_team} vs {away_team} - "
                f"{recommended_market} @ {recommended_odds} "
                f"(edge: {recommended_edge:.2%}, stake: {stake}u)"
            )
            
            return value_bet
            
        except Exception as e:
            logger.error(f"Error detecting value bet: {e}", exc_info=True)
            return None
    
    def detect_batch(
        self,
        matches_data: List[dict]
    ) -> List[ValueBet]:
        """
        Detect value bets for multiple matches.
        
        Args:
            matches_data: List of dicts with match data
        
        Returns:
            List of ValueBet objects
        """
        value_bets = []
        
        for data in matches_data:
            value_bet = self.detect_value_bet(
                match_id=data['match_id'],
                home_team=data['home_team'],
                away_team=data['away_team'],
                match_date=data['match_date'],
                xg_result=data['xg_result'],
                sim_result=data['sim_result'],
                market_odds=data['market_odds']
            )
            
            if value_bet:
                value_bets.append(value_bet)
        
        return value_bets
    
    def rank_by_edge(self, value_bets: List[ValueBet]) -> List[ValueBet]:
        """Sort value bets by edge (highest first)."""
        return sorted(value_bets, key=lambda vb: max(vb.edge_over, vb.edge_under), reverse=True)
    
    def rank_by_confidence(self, value_bets: List[ValueBet]) -> List[ValueBet]:
        """Sort value bets by confidence (highest first)."""
        return sorted(value_bets, key=lambda vb: vb.confidence, reverse=True)
    
    def rank_by_expected_value(self, value_bets: List[ValueBet]) -> List[ValueBet]:
        """Sort value bets by expected value (highest first)."""
        return sorted(value_bets, key=lambda vb: vb.expected_value, reverse=True)


class ValueBetReportGenerator:
    """Generator for value bet reports."""
    
    @staticmethod
    def generate_console_report(value_bets: List[ValueBet]) -> str:
        """
        Generate console-friendly report.
        
        Args:
            value_bets: List of value bets
        
        Returns:
            Formatted report string
        """
        if not value_bets:
            return "\n⚠️  No value bets found\n"
        
        report = []
        report.append("\n" + "="*80)
        report.append("VALUE BETS DETECTED")
        report.append("="*80 + "\n")
        
        total_stake = sum(vb.recommended_stake for vb in value_bets)
        avg_edge = sum(max(vb.edge_over, vb.edge_under) for vb in value_bets) / len(value_bets)
        avg_ev = sum(vb.expected_value for vb in value_bets) / len(value_bets)
        
        report.append(f"Total value bets: {len(value_bets)}")
        report.append(f"Total stake: {total_stake} units")
        report.append(f"Average edge: {avg_edge:.2%}")
        report.append(f"Average EV: {avg_ev:.2%}")
        report.append("\n" + "-"*80 + "\n")
        
        for i, vb in enumerate(value_bets, 1):
            # Confidence level
            if vb.confidence >= 0.25:
                conf_level = "🔥 VERY HIGH"
            elif vb.confidence >= 0.15:
                conf_level = "⭐ HIGH"
            elif vb.confidence >= 0.10:
                conf_level = "👍 MEDIUM"
            else:
                conf_level = "⚠️  LOW"
            
            edge = max(vb.edge_over, vb.edge_under)
            
            report.append(f"#{i} {conf_level} | Edge: {edge:.2%} | EV: {vb.expected_value:.2%}")
            report.append(f"   {vb.home_team} vs {vb.away_team}")
            report.append(f"   Date: {vb.match_date.strftime('%Y-%m-%d %H:%M')}")
            report.append(f"   xG: {vb.expected_home_goals:.2f} - {vb.expected_away_goals:.2f} (Total: {vb.expected_total_goals:.2f})")
            report.append(f"")
            report.append(f"   Model: {vb.recommended_market} {vb.model_prob_over*100 if vb.recommended_market == 'OVER' else vb.model_prob_under*100:.1f}%")
            report.append(f"   Market: {vb.recommended_market} @ {vb.recommended_odds} (implied {(vb.implied_prob_over if vb.recommended_market == 'OVER' else vb.implied_prob_under)*100:.1f}%)")
            report.append(f"   Edge: {edge*100:.2f}%")
            report.append(f"   Stake: {vb.recommended_stake} units")
            report.append("")
        
        report.append("="*80 + "\n")
        
        return "\n".join(report)
    
    @staticmethod
    def generate_summary(value_bets: List[ValueBet]) -> dict:
        """
        Generate summary statistics.
        
        Args:
            value_bets: List of value bets
        
        Returns:
            Dict with summary stats
        """
        if not value_bets:
            return {
                'total_bets': 0,
                'total_stake': 0,
                'avg_edge': 0,
                'avg_ev': 0,
                'avg_confidence': 0
            }
        
        return {
            'total_bets': len(value_bets),
            'total_stake': sum(vb.recommended_stake for vb in value_bets),
            'avg_edge': sum(max(vb.edge_over, vb.edge_under) for vb in value_bets) / len(value_bets),
            'avg_ev': sum(vb.expected_value for vb in value_bets) / len(value_bets),
            'avg_confidence': sum(vb.confidence for vb in value_bets) / len(value_bets),
            'over_bets': sum(1 for vb in value_bets if vb.recommended_market == 'OVER'),
            'under_bets': sum(1 for vb in value_bets if vb.recommended_market == 'UNDER')
        }
