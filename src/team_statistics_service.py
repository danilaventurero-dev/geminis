"""
Team Statistics Service for calculating team performance metrics.

This service calculates season statistics and recent form for teams,
separating home and away contexts.
"""

import logging
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.database_manager import DatabaseManager
from src.db_models import MatchORM
from src.prediction_models import TeamSeasonStatistics, TeamRecentForm


logger = logging.getLogger(__name__)


class TeamStatisticsService:
    """Service for calculating team statistics from historical match data."""
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize the service with database access.
        
        Args:
            db_manager: DatabaseManager instance for database operations
        """
        self.db_manager = db_manager
        logger.info("TeamStatisticsService initialized")
    
    async def get_season_statistics(
        self,
        internal_team_id: UUID,
        league_id: UUID,
        reference_date: datetime,
        season: int = 2024
    ) -> TeamSeasonStatistics:
        """
        Calculate season statistics for a team using UUID.
        
        Returns null for all statistics if the team has no finished matches
        before reference_date.
        
        Args:
            internal_team_id: UUID of the team
            league_id: UUID of the league
            reference_date: Only consider matches before this date
            season: Season year (default: 2024)
            
        Returns:
            TeamSeasonStatistics with calculated averages
        """
        if internal_team_id is None:
            raise ValueError("internal_team_id cannot be None")
        
        logger.debug(f"Calculating season statistics for team {internal_team_id} in league {league_id}")
        
        async with self.db_manager._get_session() as session:
            from sqlalchemy import text
            
            # Get team name for response (from team_external_mappings)
            team_name_query = text("""
                SELECT team_name
                FROM team_external_mappings
                WHERE internal_team_id = :team_id
                AND season = :season
                LIMIT 1
            """)
            team_name_result = await session.execute(team_name_query, {
                'team_id': str(internal_team_id),
                'season': season
            })
            team_name_row = team_name_result.fetchone()
            team_name = team_name_row[0] if team_name_row else str(internal_team_id)
            
            # Use league_id directly - no need for league_mapping
            # For national teams: expand to ALL national team competitions
            # so that a team playing a friendly can use data from qualifiers, etc.
            related_league_ids = [league_id]
            
            # Check if this is a national team competition
            league_ctx_query = text("""
                SELECT team_type FROM leagues WHERE id = :league_id
            """)
            league_ctx_result = await session.execute(league_ctx_query, {'league_id': league_id})
            league_ctx_row = league_ctx_result.fetchone()
            
            if league_ctx_row and league_ctx_row[0] == 'national_team':
                # Expand to all national team leagues
                nt_leagues_query = text("""
                    SELECT id FROM leagues WHERE team_type = 'national_team'
                """)
                nt_result = await session.execute(nt_leagues_query)
                related_league_ids = [row[0] for row in nt_result.fetchall()]
                if not related_league_ids:
                    related_league_ids = [league_id]
            
            # Determine season start date to filter out old seasons
            from src.season_utils import get_season_start_date
            league_info_query = text("""
                SELECT external_id, season FROM leagues WHERE id = :league_id
            """)
            league_info_result = await session.execute(league_info_query, {'league_id': league_id})
            league_info = league_info_result.fetchone()
            
            is_national_team = league_ctx_row and league_ctx_row[0] == 'national_team'
            if is_national_team:
                # National teams: use 2-year window (selecciones juegan pocas veces al ano)
                from datetime import timedelta
                season_start = reference_date - timedelta(days=730)
            else:
                season_start = get_season_start_date(
                    league_info.season if league_info else season,
                    league_info.external_id if league_info else 0
                )
            
            # Query home matches using team_id
            # IMPORTANT: Only include matches with valid goals (not NULL)
            # Filter by season_start to exclude old seasons
            home_query = text("""
                SELECT id, home_team, away_team, home_goals, away_goals, home_xg, away_xg
                FROM matches
                WHERE home_team_id = :team_id
                AND league_id = ANY(:league_ids)
                AND fecha >= :season_start
                AND fecha < :reference_date
                AND status = 'FT'
                AND home_goals IS NOT NULL
                AND away_goals IS NOT NULL
            """)
            home_result = await session.execute(home_query, {
                'team_id': str(internal_team_id),
                'league_ids': related_league_ids,
                'reference_date': reference_date,
                'season_start': season_start,
            })
            home_matches = home_result.fetchall()
            
            # Query away matches using team_id
            # IMPORTANT: Only include matches with valid goals (not NULL)
            # Filter by season_start to exclude old seasons
            away_query = text("""
                SELECT id, home_team, away_team, home_goals, away_goals, home_xg, away_xg
                FROM matches
                WHERE away_team_id = :team_id
                AND league_id = ANY(:league_ids)
                AND fecha >= :season_start
                AND fecha < :reference_date
                AND status = 'FT'
                AND home_goals IS NOT NULL
                AND away_goals IS NOT NULL
            """)
            away_result = await session.execute(away_query, {
                'team_id': str(internal_team_id),
                'league_ids': related_league_ids,
                'reference_date': reference_date,
                'season_start': season_start,
            })
            away_matches = away_result.fetchall()
            
            # Calculate home statistics
            home_stats = self._calculate_home_stats(home_matches)
            away_stats = self._calculate_away_stats(away_matches)
            
            return TeamSeasonStatistics(
                team_name=team_name,
                league_id=league_id,
                **home_stats,
                **away_stats
            )
    
    def _calculate_home_stats(self, matches: list) -> dict:
        """
        Calculate statistics from home matches.
        
        Populates both goals and xG fields. xG fields use home_xg/away_xg
        from DB, excluding matches where xG is NULL.
        """
        if not matches:
            return {
                'avg_home_goals_scored': None,
                'avg_home_goals_conceded': None,
                'avg_home_xg': None,
                'avg_home_xga': None,
                'home_matches_count': 0
            }
        
        # matches are tuples: (id, home_team, away_team, home_goals, away_goals, home_xg, away_xg)
        goals_scored = [m[3] for m in matches if m[3] is not None]
        goals_conceded = [m[4] for m in matches if m[4] is not None]
        # xG: home_xg = xG for del local, away_xg = xG against del local
        xg_for = [float(m[5]) for m in matches if m[5] is not None]
        xga = [float(m[6]) for m in matches if m[6] is not None]
        
        return {
            'avg_home_goals_scored': sum(goals_scored) / len(goals_scored) if goals_scored else None,
            'avg_home_goals_conceded': sum(goals_conceded) / len(goals_conceded) if goals_conceded else None,
            'avg_home_xg': sum(xg_for) / len(xg_for) if xg_for else None,
            'avg_home_xga': sum(xga) / len(xga) if xga else None,
            'home_matches_count': len(matches)
        }
    
    def _calculate_away_stats(self, matches: list) -> dict:
        """
        Calculate statistics from away matches.
        
        Populates both goals and xG fields. xG fields use home_xg/away_xg
        from DB, excluding matches where xG is NULL.
        """
        if not matches:
            return {
                'avg_away_goals_scored': None,
                'avg_away_goals_conceded': None,
                'avg_away_xg': None,
                'avg_away_xga': None,
                'away_matches_count': 0
            }
        
        # matches are tuples: (id, home_team, away_team, home_goals, away_goals, home_xg, away_xg)
        # Para el visitante: away_xg = xG for, home_xg = xG against
        goals_scored = [m[4] for m in matches if m[4] is not None]
        goals_conceded = [m[3] for m in matches if m[3] is not None]
        xg_for = [float(m[6]) for m in matches if m[6] is not None]
        xga = [float(m[5]) for m in matches if m[5] is not None]
        
        return {
            'avg_away_goals_scored': sum(goals_scored) / len(goals_scored) if goals_scored else None,
            'avg_away_goals_conceded': sum(goals_conceded) / len(goals_conceded) if goals_conceded else None,
            'avg_away_xg': sum(xg_for) / len(xg_for) if xg_for else None,
            'avg_away_xga': sum(xga) / len(xga) if xga else None,
            'away_matches_count': len(matches)
        }
    
    async def get_recent_form(
        self,
        internal_team_id: UUID,
        league_id: UUID,
        reference_date: datetime,
        season: int = 2024,
        recent_matches: int = 5
    ) -> TeamRecentForm:
        """
        Calculate statistics from the last N finished matches using UUID.
        
        Includes split local/visita for xG data (últimos N como local
        y últimos N como visita por separado).
        
        Args:
            internal_team_id: UUID of the team
            league_id: UUID of the league
            reference_date: Only consider matches before this date
            season: Season year (default: 2024)
            recent_matches: Number of recent matches to consider (default: 5)
            
        Returns:
            TeamRecentForm with recent performance metrics including split local/visita
        """
        if internal_team_id is None:
            raise ValueError("internal_team_id cannot be None")
        
        logger.debug(f"Calculating recent form for team {internal_team_id}")
        
        async with self.db_manager._get_session() as session:
            from sqlalchemy import text
            
            # Get team name
            team_name_query = text("""
                SELECT team_name
                FROM team_external_mappings
                WHERE internal_team_id = :team_id
                AND season = :season
                LIMIT 1
            """)
            team_name_result = await session.execute(team_name_query, {
                'team_id': str(internal_team_id),
                'season': season
            })
            team_name_row = team_name_result.fetchone()
            team_name = team_name_row[0] if team_name_row else str(internal_team_id)
            
            related_league_ids = [league_id]
            
            # For national teams: expand to all national team competitions
            league_ctx_query = text("SELECT team_type FROM leagues WHERE id = :league_id")
            league_ctx_result = await session.execute(league_ctx_query, {'league_id': league_id})
            league_ctx_row = league_ctx_result.fetchone()
            if league_ctx_row and league_ctx_row[0] == 'national_team':
                nt_leagues_query = text("SELECT id FROM leagues WHERE team_type = 'national_team'")
                nt_result = await session.execute(nt_leagues_query)
                related_league_ids = [row[0] for row in nt_result.fetchall()]
                if not related_league_ids:
                    related_league_ids = [league_id]
            
            # Determine season start date to filter out old seasons
            from src.season_utils import get_season_start_date
            league_info_query = text("""
                SELECT external_id, season FROM leagues WHERE id = :league_id
            """)
            league_info_result = await session.execute(league_info_query, {'league_id': league_id})
            league_info = league_info_result.fetchone()
            
            is_national_team = league_ctx_row and league_ctx_row[0] == 'national_team'
            if is_national_team:
                from datetime import timedelta
                season_start = reference_date - timedelta(days=730)
            else:
                season_start = get_season_start_date(
                    league_info.season if league_info else season,
                    league_info.external_id if league_info else 0
                )
            
            params = {
                'team_id': str(internal_team_id),
                'league_ids': related_league_ids,
                'reference_date': reference_date,
                'season_start': season_start,
                'limit': recent_matches,
            }
            
            # Query last N matches (general, for backward compat)
            # Filter by season_start to exclude old seasons
            general_query = text("""
                SELECT id, home_team, away_team, home_goals, away_goals,
                       home_xg, away_xg, fecha, home_team_id
                FROM matches
                WHERE (home_team_id = :team_id OR away_team_id = :team_id)
                AND league_id = ANY(:league_ids)
                AND fecha >= :season_start
                AND fecha < :reference_date
                AND status = 'FT'
                AND home_goals IS NOT NULL
                AND away_goals IS NOT NULL
                ORDER BY fecha DESC
                LIMIT :limit
            """)
            
            # Query last N HOME matches
            home_query = text("""
                SELECT id, home_goals, away_goals, home_xg, away_xg
                FROM matches
                WHERE home_team_id = :team_id
                AND league_id = ANY(:league_ids)
                AND fecha >= :season_start
                AND fecha < :reference_date
                AND status = 'FT'
                AND home_goals IS NOT NULL
                AND away_goals IS NOT NULL
                ORDER BY fecha DESC
                LIMIT :limit
            """)
            
            # Query last N AWAY matches
            away_query = text("""
                SELECT id, home_goals, away_goals, home_xg, away_xg
                FROM matches
                WHERE away_team_id = :team_id
                AND league_id = ANY(:league_ids)
                AND fecha >= :season_start
                AND fecha < :reference_date
                AND status = 'FT'
                AND home_goals IS NOT NULL
                AND away_goals IS NOT NULL
                ORDER BY fecha DESC
                LIMIT :limit
            """)
            
            general_result = await session.execute(general_query, params)
            home_result = await session.execute(home_query, params)
            away_result = await session.execute(away_query, params)
            
            matches = general_result.fetchall()
            home_matches = home_result.fetchall()
            away_matches = away_result.fetchall()
            
            if not matches:
                return TeamRecentForm(
                    team_name=team_name,
                    last5_goals_scored=None,
                    last5_goals_conceded=None,
                    last5_xg=None,
                    last5_xga=None,
                    matches_count=0
                )
            
            # General stats (backward compat)
            goals_scored = []
            goals_conceded = []
            xg_values = []
            xga_values = []
            
            for match in matches:
                match_home_team_id = str(match[8])
                if match_home_team_id == str(internal_team_id):
                    if match[3] is not None: goals_scored.append(match[3])
                    if match[4] is not None: goals_conceded.append(match[4])
                    if match[5] is not None: xg_values.append(float(match[5]))
                    if match[6] is not None: xga_values.append(float(match[6]))
                else:
                    if match[4] is not None: goals_scored.append(match[4])
                    if match[3] is not None: goals_conceded.append(match[3])
                    if match[6] is not None: xg_values.append(float(match[6]))
                    if match[5] is not None: xga_values.append(float(match[5]))
            
            # Split HOME: home_xg = xG for, away_xg = xGA
            # home_matches tuples: (id, home_goals, away_goals, home_xg, away_xg)
            home_xg_for = [float(m[3]) for m in home_matches if m[3] is not None]  # home_xg
            home_xga = [float(m[4]) for m in home_matches if m[4] is not None]     # away_xg
            
            # Split AWAY: away_xg = xG for, home_xg = xGA
            away_xg_for = [float(m[4]) for m in away_matches if m[4] is not None]  # away_xg
            away_xga = [float(m[3]) for m in away_matches if m[3] is not None]     # home_xg
            
            return TeamRecentForm(
                team_name=team_name,
                last5_goals_scored=sum(goals_scored) / len(goals_scored) if goals_scored else None,
                last5_goals_conceded=sum(goals_conceded) / len(goals_conceded) if goals_conceded else None,
                last5_xg=sum(xg_values) / len(xg_values) if xg_values else None,
                last5_xga=sum(xga_values) / len(xga_values) if xga_values else None,
                matches_count=len(matches),
                last5_home_xg_for=sum(home_xg_for) / len(home_xg_for) if home_xg_for else None,
                last5_home_xga=sum(home_xga) / len(home_xga) if home_xga else None,
                last5_away_xg_for=sum(away_xg_for) / len(away_xg_for) if away_xg_for else None,
                last5_away_xga=sum(away_xga) / len(away_xga) if away_xga else None,
                home_matches_count=len(home_matches),
                away_matches_count=len(away_matches),
            )

    # ========================================================================
    # DEPRECATED METHODS - For backward compatibility
    # ========================================================================
    
    async def get_season_statistics_by_name(
        self,
        team_name: str,
        league_id: UUID,
        reference_date: datetime,
        season: int = 2024
    ) -> TeamSeasonStatistics:
        """
        DEPRECATED: Use get_season_statistics(internal_team_id, ...) instead.
        
        Calculate season statistics for a team using team name.
        This method will be removed in v3.0.0.
        
        Args:
            team_name: Name of the team
            league_id: UUID of the league
            reference_date: Only consider matches before this date
            season: Season year (default: 2024)
            
        Returns:
            TeamSeasonStatistics with calculated averages
        """
        import warnings
        warnings.warn(
            "get_season_statistics_by_name() is deprecated. "
            "Use get_season_statistics(internal_team_id, ...) instead.",
            DeprecationWarning,
            stacklevel=2
        )
        
        logger.warning(
            f"DEPRECATED: get_season_statistics_by_name() called for '{team_name}'. "
            "Use get_season_statistics(internal_team_id, ...) instead."
        )
        
        async with self.db_manager._get_session() as session:
            from sqlalchemy import text
            from src.name_normalizer import normalize_name
            
            # Find team UUID by normalized name
            team_name_normalized = normalize_name(team_name)
            
            find_query = text("""
                SELECT internal_team_id
                FROM team_external_mappings
                WHERE team_name_normalized = :team_name_normalized
                AND season = :season
                LIMIT 1
            """)
            
            result = await session.execute(find_query, {
                'team_name_normalized': team_name_normalized,
                'season': season
            })
            row = result.fetchone()
            
            if not row:
                logger.error(f"Team '{team_name}' not found in team_external_mappings for season {season}")
                # Return empty statistics
                return TeamSeasonStatistics(
                    team_name=team_name,
                    league_id=league_id,
                    avg_home_goals_scored=None,
                    avg_home_goals_conceded=None,
                    avg_home_xg=None,
                    avg_home_xga=None,
                    home_matches_count=0,
                    avg_away_goals_scored=None,
                    avg_away_goals_conceded=None,
                    avg_away_xg=None,
                    avg_away_xga=None,
                    away_matches_count=0
                )
            
            internal_team_id = UUID(row[0])
            
            # Call new method with UUID
            return await self.get_season_statistics(
                internal_team_id=internal_team_id,
                league_id=league_id,
                reference_date=reference_date,
                season=season
            )
    
    async def get_recent_form_by_name(
        self,
        team_name: str,
        league_id: UUID,
        reference_date: datetime,
        season: int = 2024
    ) -> TeamRecentForm:
        """
        DEPRECATED: Use get_recent_form(internal_team_id, ...) instead.
        
        Calculate recent form for a team using team name.
        This method will be removed in v3.0.0.
        
        Args:
            team_name: Name of the team
            league_id: UUID of the league
            reference_date: Only consider matches before this date
            season: Season year (default: 2024)
            
        Returns:
            TeamRecentForm with recent performance metrics
        """
        import warnings
        warnings.warn(
            "get_recent_form_by_name() is deprecated. "
            "Use get_recent_form(internal_team_id, ...) instead.",
            DeprecationWarning,
            stacklevel=2
        )
        
        logger.warning(
            f"DEPRECATED: get_recent_form_by_name() called for '{team_name}'. "
            "Use get_recent_form(internal_team_id, ...) instead."
        )
        
        async with self.db_manager._get_session() as session:
            from sqlalchemy import text
            from src.name_normalizer import normalize_name
            
            # Find team UUID by normalized name
            team_name_normalized = normalize_name(team_name)
            
            find_query = text("""
                SELECT internal_team_id
                FROM team_external_mappings
                WHERE team_name_normalized = :team_name_normalized
                AND season = :season
                LIMIT 1
            """)
            
            result = await session.execute(find_query, {
                'team_name_normalized': team_name_normalized,
                'season': season
            })
            row = result.fetchone()
            
            if not row:
                logger.error(f"Team '{team_name}' not found in team_external_mappings for season {season}")
                # Return empty form
                return TeamRecentForm(
                    team_name=team_name,
                    last5_goals_scored=None,
                    last5_goals_conceded=None,
                    last5_xg=None,
                    last5_xga=None,
                    matches_count=0
                )
            
            internal_team_id = UUID(row[0])
            
            # Call new method with UUID
            return await self.get_recent_form(
                internal_team_id=internal_team_id,
                league_id=league_id,
                reference_date=reference_date,
                season=season
            )
