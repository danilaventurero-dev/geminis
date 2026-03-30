"""
Match Retriever for querying today's matches.

Retrieves matches from database filtered by date and synced leagues.
Works with Chile timezone - converts "today in Chile" to UTC range for DB queries.
"""

import logging
from typing import List
from datetime import date, datetime
from uuid import UUID

from src.database_manager import DatabaseManager
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text


logger = logging.getLogger(__name__)


class MatchInfo:
    """Match information for workflow processing."""
    
    def __init__(self, match_id: UUID, home_team: str, away_team: str,
                 competition: str, kickoff_time: datetime, league_id: UUID,
                 home_team_id: UUID = None, away_team_id: UUID = None):
        self.match_id = match_id
        self.home_team = home_team
        self.away_team = away_team
        self.competition = competition
        self.kickoff_time = kickoff_time
        self.league_id = league_id
        self.home_team_id = home_team_id  # UUID for efficient queries
        self.away_team_id = away_team_id  # UUID for efficient queries


class MatchRetriever:
    """
    Match retriever for database queries.
    
    Retrieves matches scheduled for specific dates from synced leagues.
    """
    
    def __init__(self, db_manager: DatabaseManager, synced_competitions: List[str]):
        """
        Initialize match retriever.
        
        Args:
            db_manager: Database manager instance
            synced_competitions: List of competition names to include
        """
        self.db = db_manager
        self.synced_competitions = synced_competitions
    
    async def get_todays_matches(self) -> List[MatchInfo]:
        """
        Get all matches scheduled for today from synced leagues.
        Uses Chile timezone to determine "today".
        
        Returns:
            List of MatchInfo objects
        """
        today_chile = get_chile_today()
        return await self.get_matches_for_date(today_chile)
    
    async def get_matches_for_date(self, target_date: date) -> List[MatchInfo]:
        """
        Get all matches scheduled for a specific date from synced leagues.
        Interprets target_date as Chile timezone and converts to UTC range for DB query.
        
        Args:
            target_date: Date to retrieve matches for (in Chile timezone)
        
        Returns:
            List of MatchInfo objects
        """
        try:
            # Convertir fecha de Chile a rango UTC
            utc_start, utc_end = get_chile_day_range_utc(target_date)
            
            async with self.db._get_session() as session:
                # Build query with competition filter
                competition_placeholders = ', '.join(
                    f':comp{i}' for i in range(len(self.synced_competitions))
                )
                
                # Query matches within the UTC range - include team_ids
                # IMPORTANT: Only include matches with API-Football mapping
                # to avoid duplicates created by other sources (The Odds API)
                # that have different team_ids without historical data
                query = text(f"""
                    SELECT 
                        m.id,
                        m.home_team,
                        m.away_team,
                        m.league_name as competition,
                        m.fecha,
                        m.league_id,
                        m.home_team_id,
                        m.away_team_id
                    FROM matches m
                    INNER JOIN match_external_mappings mem
                        ON mem.internal_match_id = m.id
                        AND mem.source = 'api_football'
                    WHERE m.status = 'NS'
                    AND m.fecha >= :utc_start
                    AND m.fecha <= :utc_end
                    AND m.league_name IN ({competition_placeholders})
                    ORDER BY m.fecha
                """)
                
                # Build parameters
                params = {'utc_start': utc_start, 'utc_end': utc_end}
                for i, comp in enumerate(self.synced_competitions):
                    params[f'comp{i}'] = comp
                
                result = await session.execute(query, params)
                rows = result.fetchall()
                
                matches = []
                for row in rows:
                    match_info = MatchInfo(
                        match_id=row[0],
                        home_team=row[1],
                        away_team=row[2],
                        competition=row[3],
                        kickoff_time=row[4],
                        league_id=row[5],
                        home_team_id=row[6],
                        away_team_id=row[7]
                    )
                    matches.append(match_info)
                
                logger.info(
                    f"Retrieved {len(matches)} matches for {target_date} (Chile) "
                    f"[UTC range: {utc_start} to {utc_end}] from synced competitions"
                )
                
                return matches
                
        except Exception as e:
            logger.error(f"Error retrieving matches for {target_date}: {e}", exc_info=True)
            return []
    
    async def get_matches_by_competition(self, competition: str, 
                                        target_date: date) -> List[MatchInfo]:
        """
        Get matches for a specific competition and date.
        
        Args:
            competition: Competition name
            target_date: Date to retrieve matches for
        
        Returns:
            List of MatchInfo objects
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT 
                        m.id,
                        m.home_team,
                        m.away_team,
                        l.name as competition,
                        m.fecha,
                        m.league_id,
                        m.home_team_id,
                        m.away_team_id
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE m.status = 'NS'
                    AND DATE(m.fecha) = :target_date
                    AND l.name = :competition
                    ORDER BY m.fecha
                """)
                
                result = await session.execute(query, {
                    'target_date': target_date,
                    'competition': competition
                })
                rows = result.fetchall()
                
                matches = []
                for row in rows:
                    match_info = MatchInfo(
                        match_id=row[0],
                        home_team=row[1],
                        away_team=row[2],
                        competition=row[3],
                        kickoff_time=row[4],
                        league_id=row[5],
                        home_team_id=row[6],
                        away_team_id=row[7]
                    )
                    matches.append(match_info)
                
                logger.info(
                    f"Retrieved {len(matches)} matches for {competition} on {target_date}"
                )
                
                return matches
                
        except Exception as e:
            logger.error(
                f"Error retrieving matches for {competition} on {target_date}: {e}",
                exc_info=True
            )
            return []
    
    async def get_pending_matches(self) -> List[MatchInfo]:
        """
        Get all pending matches (not started) from synced leagues.
        
        Returns:
            List of MatchInfo objects
        """
        try:
            async with self.db._get_session() as session:
                competition_placeholders = ', '.join(
                    f':comp{i}' for i in range(len(self.synced_competitions))
                )
                
                query = text(f"""
                    SELECT 
                        m.id,
                        m.home_team,
                        m.away_team,
                        l.name as competition,
                        m.fecha,
                        m.league_id,
                        m.home_team_id,
                        m.away_team_id
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE m.status = 'NS'
                    AND l.name IN ({competition_placeholders})
                    ORDER BY m.fecha
                """)
                
                params = {}
                for i, comp in enumerate(self.synced_competitions):
                    params[f'comp{i}'] = comp
                
                result = await session.execute(query, params)
                rows = result.fetchall()
                
                matches = []
                for row in rows:
                    match_info = MatchInfo(
                        match_id=row[0],
                        home_team=row[1],
                        away_team=row[2],
                        competition=row[3],
                        kickoff_time=row[4],
                        league_id=row[5],
                        home_team_id=row[6],
                        away_team_id=row[7]
                    )
                    matches.append(match_info)
                
                logger.info(f"Retrieved {len(matches)} pending matches")
                
                return matches
                
        except Exception as e:
            logger.error(f"Error retrieving pending matches: {e}", exc_info=True)
            return []
