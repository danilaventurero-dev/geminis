"""
Result Tracker for updating match results and bet outcomes.

Fetches final scores and updates bet results in database.
"""

import logging
from typing import Optional
from datetime import datetime
from uuid import UUID

from src.workflow.models import MatchResult
from src.database_manager import DatabaseManager
from src.football_data_client import FootballDataClient
from sqlalchemy import text


logger = logging.getLogger(__name__)


class ResultTracker:
    """
    Result tracker for fetching match results and updating bets.
    
    Fetches final scores from Football-Data API and updates bet outcomes.
    """
    
    def __init__(self, db_manager: DatabaseManager, football_data_client: FootballDataClient,
                 logger_instance: logging.Logger):
        """
        Initialize result tracker.
        
        Args:
            db_manager: Database manager instance
            football_data_client: Football-Data API client
            logger_instance: Logger for this tracker
        """
        self.db = db_manager
        self.client = football_data_client
        self.logger = logger_instance
    
    async def fetch_result(self, match_id: UUID) -> Optional[MatchResult]:
        """
        Fetch final score from Football-Data API.
        
        Args:
            match_id: Match UUID
        
        Returns:
            MatchResult if match is finished, None otherwise
        """
        try:
            # Get external_id from database
            async with self.db._get_session() as session:
                query = text("SELECT external_id FROM matches WHERE id = :match_id")
                result = await session.execute(query, {'match_id': str(match_id)})
                row = result.fetchone()
                
                if not row:
                    self.logger.error(f"Match {match_id} not found in database")
                    return None
                
                external_id = row[0]
            
            # Fetch match data from API
            match_data = await self.client.get_match(external_id)
            
            if not match_data:
                self.logger.warning(f"Match {external_id} not found in Football-Data API")
                return None
            
            status = match_data.get('status')
            
            if status != 'FINISHED':
                self.logger.info(f"Match {external_id} not finished yet (status: {status})")
                return None
            
            # Extract scores
            score = match_data.get('score', {})
            fulltime = score.get('fullTime', {})
            home_score = fulltime.get('home')
            away_score = fulltime.get('away')
            
            if home_score is None or away_score is None:
                self.logger.warning(f"Match {external_id} finished but scores not available")
                return None
            
            match_result = MatchResult(
                match_id=str(match_id),
                home_score=home_score,
                away_score=away_score,
                total_goals=home_score + away_score
            )
            
            self.logger.info(
                f"Fetched result for match {match_id}: {home_score}-{away_score}"
            )
            
            return match_result
            
        except Exception as e:
            self.logger.error(f"Error fetching result for match {match_id}: {e}", exc_info=True)
            return None
    
    def determine_outcome(self, goals_scored: int, goal_line: float, bet_type: str) -> str:
        """
        Determine bet outcome (won/lost/void).
        
        Rules:
        - Over bet: won if goals > goal_line, lost if goals < goal_line, void if goals = goal_line
        - Under bet: won if goals < goal_line, lost if goals > goal_line, void if goals = goal_line
        
        Args:
            goals_scored: Total goals in match
            goal_line: Goal threshold
            bet_type: 'over' or 'under' (case insensitive)
        
        Returns:
            'won', 'lost', or 'void'
        """
        bet_type_lower = bet_type.lower()
        
        if goals_scored > goal_line:
            return 'won' if bet_type_lower == 'over' else 'lost'
        elif goals_scored < goal_line:
            return 'won' if bet_type_lower == 'under' else 'lost'
        else:  # goals_scored == goal_line
            return 'void'
    
    async def update_bet_results(self, match_id: UUID, goals_scored: int) -> int:
        """
        Update all bets for a match with results.
        
        Args:
            match_id: Match UUID
            goals_scored: Total goals scored in match
        
        Returns:
            Number of bets updated
        """
        try:
            async with self.db._get_session() as session:
                # Get all value bets for this match
                query = text("""
                    SELECT id, goal_line, bet_type, market_odds, recommended_stake
                    FROM value_bets
                    WHERE match_id = :match_id AND actual_result IS NULL
                """)
                result = await session.execute(query, {'match_id': str(match_id)})
                bets = result.fetchall()
                
                if not bets:
                    self.logger.info(f"No pending bets found for match {match_id}")
                    return 0
                
                updated_count = 0
                
                for bet in bets:
                    bet_id, goal_line, bet_type, market_odds, stake = bet
                    
                    # Determine outcome
                    outcome = self.determine_outcome(goals_scored, float(goal_line), bet_type)
                    
                    # Calculate profit/loss
                    if outcome == 'won':
                        profit = (float(market_odds) - 1) * stake
                    elif outcome == 'lost':
                        profit = -stake
                    else:  # void
                        profit = 0
                    
                    # Update bet
                    update_query = text("""
                        UPDATE value_bets
                        SET actual_result = :outcome,
                            actual_home_goals = :home_goals,
                            actual_away_goals = :away_goals,
                            profit_loss = :profit,
                            result_updated_at = :updated_at
                        WHERE id = :bet_id
                    """)
                    
                    # Get home/away goals from match
                    match_query = text("""
                        SELECT home_goals, away_goals
                        FROM matches
                        WHERE id = :match_id
                    """)
                    match_result = await session.execute(match_query, {'match_id': str(match_id)})
                    match_row = match_result.fetchone()
                    home_goals, away_goals = match_row if match_row else (None, None)
                    
                    await session.execute(update_query, {
                        'outcome': outcome.upper(),
                        'home_goals': home_goals,
                        'away_goals': away_goals,
                        'profit': float(profit),
                        'updated_at': datetime.utcnow(),
                        'bet_id': bet_id
                    })
                    
                    updated_count += 1
                    
                    self.logger.info(
                        f"Updated bet {bet_id}: {bet_type.upper()} {goal_line} = {outcome.upper()}, "
                        f"profit={profit:+.2f}u"
                    )
                
                await session.commit()
                
                self.logger.info(f"Updated {updated_count} bets for match {match_id}")
                return updated_count
                
        except Exception as e:
            self.logger.error(f"Error updating bet results: {e}", exc_info=True)
            raise
    
    async def update_match_result(self, match_id: UUID) -> bool:
        """
        Fetch result and update match and bets.
        
        Args:
            match_id: Match UUID
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Fetch result
            match_result = await self.fetch_result(match_id)
            
            if not match_result:
                return False
            
            # Update match in database
            async with self.db._get_session() as session:
                query = text("""
                    UPDATE matches
                    SET status = 'FT',
                        home_goals = :home_goals,
                        away_goals = :away_goals
                    WHERE id = :match_id
                """)
                await session.execute(query, {
                    'home_goals': match_result.home_score,
                    'away_goals': match_result.away_score,
                    'match_id': str(match_id)
                })
                await session.commit()
            
            # Update bets
            await self.update_bet_results(match_id, match_result.total_goals)
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error updating match result: {e}", exc_info=True)
            return False
