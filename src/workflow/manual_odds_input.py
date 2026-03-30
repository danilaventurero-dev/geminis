"""
Manual odds input interface for fallback when web scraping fails.

Provides CLI and programmatic interface for entering odds manually.
"""

import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from uuid import UUID

from src.database_manager import DatabaseManager
from sqlalchemy import text


logger = logging.getLogger(__name__)


class ManualOddsInput:
    """
    Manual odds input interface for fallback odds entry.
    
    Allows manual entry of odds when web scraping fails.
    Validates input data and stores in odds_data table with source marker.
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize manual odds input interface.
        
        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager
    
    async def add_odds(
        self,
        match_id: UUID,
        goal_line: float,
        over_odds: float,
        under_odds: float,
        odds_type: str = 'opening',
        bookmaker: str = 'manual'
    ) -> bool:
        """
        Add odds manually for a specific match and goal line.
        
        Args:
            match_id: Match UUID
            goal_line: Goal line threshold (e.g., 2.5, 3.5)
            over_odds: Decimal odds for over
            under_odds: Decimal odds for under
            odds_type: 'opening' or 'closing'
            bookmaker: Source identifier (default: 'manual')
        
        Returns:
            True if successful, False otherwise
        """
        # Validate inputs
        if not self._validate_odds_input(match_id, goal_line, over_odds, under_odds, odds_type):
            return False
        
        try:
            async with self.db._get_session() as session:
                # Check if match exists
                match_query = text("SELECT id FROM matches WHERE id = :match_id")
                result = await session.execute(match_query, {'match_id': str(match_id)})
                if not result.fetchone():
                    logger.error(f"Match {match_id} not found in database")
                    return False
                
                # Insert or update odds
                query = text("""
                    INSERT INTO odds_data
                    (match_id, goal_line, odds_type, over_odds, under_odds, bookmaker, fetched_at)
                    VALUES
                    (:match_id, :goal_line, :odds_type, :over_odds, :under_odds, :bookmaker, :fetched_at)
                    ON CONFLICT (match_id, goal_line, odds_type)
                    DO UPDATE SET
                        over_odds = EXCLUDED.over_odds,
                        under_odds = EXCLUDED.under_odds,
                        bookmaker = EXCLUDED.bookmaker,
                        fetched_at = EXCLUDED.fetched_at
                """)
                
                await session.execute(query, {
                    'match_id': str(match_id),
                    'goal_line': float(goal_line),
                    'odds_type': odds_type,
                    'over_odds': float(over_odds),
                    'under_odds': float(under_odds),
                    'bookmaker': bookmaker,
                    'fetched_at': datetime.now()
                })
                
                await session.commit()
                
                logger.info(
                    f"Manually added {odds_type} odds for match {match_id}, "
                    f"goal line {goal_line}: Over {over_odds}, Under {under_odds}"
                )
                return True
                
        except Exception as e:
            logger.error(f"Error adding manual odds: {e}", exc_info=True)
            return False
    
    async def add_odds_batch(
        self,
        match_id: UUID,
        odds_list: List[dict]
    ) -> int:
        """
        Add multiple odds entries for a match (multiple goal lines).
        
        Args:
            match_id: Match UUID
            odds_list: List of dicts with keys: goal_line, over_odds, under_odds, odds_type
        
        Returns:
            Number of successfully added odds entries
        """
        success_count = 0
        
        for odds_entry in odds_list:
            success = await self.add_odds(
                match_id=match_id,
                goal_line=odds_entry['goal_line'],
                over_odds=odds_entry['over_odds'],
                under_odds=odds_entry['under_odds'],
                odds_type=odds_entry.get('odds_type', 'opening'),
                bookmaker=odds_entry.get('bookmaker', 'manual')
            )
            
            if success:
                success_count += 1
        
        logger.info(f"Added {success_count}/{len(odds_list)} odds entries for match {match_id}")
        return success_count
    
    def _validate_odds_input(
        self,
        match_id: UUID,
        goal_line: float,
        over_odds: float,
        under_odds: float,
        odds_type: str
    ) -> bool:
        """
        Validate odds input data.
        
        Args:
            match_id: Match UUID
            goal_line: Goal line threshold
            over_odds: Decimal odds for over
            under_odds: Decimal odds for under
            odds_type: 'opening' or 'closing'
        
        Returns:
            True if valid, False otherwise
        """
        # Validate match_id
        if not isinstance(match_id, UUID):
            logger.error(f"Invalid match_id: {match_id} (must be UUID)")
            return False
        
        # Validate goal_line
        if not isinstance(goal_line, (int, float)) or goal_line < 0:
            logger.error(f"Invalid goal_line: {goal_line} (must be non-negative number)")
            return False
        
        # Validate odds (must be >= 1.01)
        if not isinstance(over_odds, (int, float)) or over_odds < 1.01:
            logger.error(f"Invalid over_odds: {over_odds} (must be >= 1.01)")
            return False
        
        if not isinstance(under_odds, (int, float)) or under_odds < 1.01:
            logger.error(f"Invalid under_odds: {under_odds} (must be >= 1.01)")
            return False
        
        # Validate odds_type
        if odds_type not in ['opening', 'closing']:
            logger.error(f"Invalid odds_type: {odds_type} (must be 'opening' or 'closing')")
            return False
        
        return True
    
    async def get_matches_missing_odds(self, date: Optional[datetime] = None) -> List[dict]:
        """
        Get matches that are missing odds data.
        
        Args:
            date: Date to check (default: today)
        
        Returns:
            List of dicts with match information
        """
        if date is None:
            date = datetime.now().date()
        
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT 
                        m.id,
                        m.home_team,
                        m.away_team,
                        m.fecha,
                        l.name as competition
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE DATE(m.fecha) = :date
                      AND NOT EXISTS (
                          SELECT 1 FROM odds_data od
                          WHERE od.match_id = m.id
                      )
                    ORDER BY m.fecha
                """)
                
                result = await session.execute(query, {'date': date})
                rows = result.fetchall()
                
                matches = []
                for row in rows:
                    matches.append({
                        'match_id': row[0],
                        'home_team': row[1],
                        'away_team': row[2],
                        'kickoff_time': row[3],
                        'competition': row[4]
                    })
                
                return matches
                
        except Exception as e:
            logger.error(f"Error getting matches missing odds: {e}", exc_info=True)
            return []


async def interactive_cli():
    """
    Interactive CLI for manual odds input.
    
    Prompts user for match selection and odds entry.
    """
    print("=" * 80)
    print("MANUAL ODDS INPUT - Fallback Interface")
    print("=" * 80)
    print()
    
    # Initialize database
    db_manager = DatabaseManager()
    manual_input = ManualOddsInput(db_manager)
    
    # Get matches missing odds
    print("Fetching matches missing odds for today...")
    matches = await manual_input.get_matches_missing_odds()
    
    if not matches:
        print("✓ No matches missing odds for today!")
        return
    
    print(f"\nFound {len(matches)} matches missing odds:\n")
    
    # Display matches
    for i, match in enumerate(matches, 1):
        print(f"{i}. {match['home_team']} vs {match['away_team']}")
        print(f"   Competition: {match['competition']}")
        print(f"   Kickoff: {match['kickoff_time']}")
        print()
    
    # Prompt for match selection
    while True:
        try:
            selection = input("Select match number (or 'q' to quit): ").strip()
            
            if selection.lower() == 'q':
                print("Exiting...")
                return
            
            match_index = int(selection) - 1
            if 0 <= match_index < len(matches):
                break
            else:
                print(f"Invalid selection. Please enter 1-{len(matches)}")
        except ValueError:
            print("Invalid input. Please enter a number.")
    
    selected_match = matches[match_index]
    print(f"\nSelected: {selected_match['home_team']} vs {selected_match['away_team']}")
    print()
    
    # Prompt for odds entries
    odds_list = []
    
    while True:
        print("-" * 80)
        print("Enter odds for a goal line (or press Enter to finish)")
        print()
        
        # Goal line
        goal_line_input = input("Goal line (e.g., 2.5, 3.5): ").strip()
        if not goal_line_input:
            break
        
        try:
            goal_line = float(goal_line_input)
        except ValueError:
            print("Invalid goal line. Please enter a number.")
            continue
        
        # Over odds
        try:
            over_odds = float(input("Over odds (e.g., 1.85): ").strip())
        except ValueError:
            print("Invalid over odds. Please enter a number.")
            continue
        
        # Under odds
        try:
            under_odds = float(input("Under odds (e.g., 2.05): ").strip())
        except ValueError:
            print("Invalid under odds. Please enter a number.")
            continue
        
        # Odds type
        odds_type = input("Odds type (opening/closing) [opening]: ").strip() or 'opening'
        if odds_type not in ['opening', 'closing']:
            print("Invalid odds type. Using 'opening'.")
            odds_type = 'opening'
        
        # Add to list
        odds_list.append({
            'goal_line': goal_line,
            'over_odds': over_odds,
            'under_odds': under_odds,
            'odds_type': odds_type
        })
        
        print(f"✓ Added: {odds_type} odds for goal line {goal_line}")
        print()
    
    if not odds_list:
        print("No odds entered. Exiting...")
        return
    
    # Confirm and save
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Match: {selected_match['home_team']} vs {selected_match['away_team']}")
    print(f"Odds entries: {len(odds_list)}")
    print()
    
    for odds_entry in odds_list:
        print(f"  Goal line {odds_entry['goal_line']} ({odds_entry['odds_type']}): "
              f"Over {odds_entry['over_odds']}, Under {odds_entry['under_odds']}")
    
    print()
    confirm = input("Save these odds? (y/n): ").strip().lower()
    
    if confirm == 'y':
        success_count = await manual_input.add_odds_batch(
            match_id=UUID(selected_match['match_id']),
            odds_list=odds_list
        )
        
        print(f"\n✓ Successfully saved {success_count}/{len(odds_list)} odds entries")
    else:
        print("\nCancelled. No odds saved.")


async def main():
    """
    Main entry point for manual odds input CLI.
    
    Usage:
        python -m src.workflow.manual_odds_input
    """
    try:
        await interactive_cli()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user. Exiting...")
    except Exception as e:
        logger.error(f"Error in manual odds input: {e}", exc_info=True)
        print(f"\nError: {e}")


if __name__ == '__main__':
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    asyncio.run(main())
