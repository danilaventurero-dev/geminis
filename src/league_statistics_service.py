"""
League Statistics Service for calculating league-wide averages.

This service calculates average goals and xG for leagues to normalize
team performance metrics.
"""

import logging
from typing import Optional
from uuid import UUID

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.database_manager import DatabaseManager
from src.db_models import MatchORM
from src.prediction_models import LeagueAverages


logger = logging.getLogger(__name__)


class LeagueStatisticsService:
    """Service for calculating league-wide statistics."""
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize the service with database access.
        
        Args:
            db_manager: DatabaseManager instance for database operations
        """
        self.db_manager = db_manager
        logger.info("LeagueStatisticsService initialized")
    
    async def get_league_averages(
        self,
        league_id: UUID,
        season: int
    ) -> LeagueAverages:
        """
        Calculate league averages for a season.
        
        Uses canonical model (league_source_mappings + canonical_leagues) to find
        all league_ids that belong to the same canonical league, allowing historical
        data from different seasons/sources. Falls back to legacy league_mapping
        table if canonical tables don't exist or return no results (R7.5).
        
        Returns null for all averages if the league has no finished matches
        in that season.
        
        Args:
            league_id: UUID of the league
            season: Season year
            
        Returns:
            LeagueAverages with calculated averages
        """
        logger.debug(f"Calculating league averages for league {league_id}, season {season}")
        
        async with self.db_manager._get_session() as session:
            from src.db_models import LeagueORM
            from sqlalchemy import text
            
            # Try canonical model first (league_source_mappings + canonical_leagues)
            # R7.2: Resolve related league IDs through LeagueSourceMapping + CanonicalLeague
            related_league_ids = []
            try:
                canonical_query = text("""
                    SELECT l.id
                    FROM leagues l
                    JOIN league_source_mappings lsm
                        ON lsm.external_id = l.external_id AND lsm.season = l.season
                    WHERE lsm.canonical_league_id = (
                        SELECT lsm2.canonical_league_id
                        FROM leagues l2
                        JOIN league_source_mappings lsm2
                            ON lsm2.external_id = l2.external_id AND lsm2.season = l2.season
                        WHERE l2.id = :league_id
                        LIMIT 1
                    )
                """)
                canonical_result = await session.execute(canonical_query, {'league_id': league_id})
                related_league_ids = [row[0] for row in canonical_result.fetchall()]
                if related_league_ids:
                    logger.debug(
                        f"Canonical model: found {len(related_league_ids)} related league_ids "
                        f"for {league_id}"
                    )
            except Exception as exc:
                # Tables may not exist yet (pre-migration) — fall through to legacy
                logger.debug(f"Canonical tables unavailable: {exc}")
                await session.rollback()
            
            # R7.5: Fallback to legacy league_mapping if canonical model returns nothing
            # DEPRECATED: league_mapping table is deprecated. This fallback will be removed
            # once all leagues are fully migrated to the canonical model.
            if not related_league_ids:
                try:
                    legacy_query = text("""
                        SELECT lm1.league_id
                        FROM league_mapping lm1
                        WHERE lm1.canonical_league_name = (
                            SELECT canonical_league_name 
                            FROM league_mapping 
                            WHERE league_id = :league_id
                        )
                    """)
                    legacy_result = await session.execute(legacy_query, {'league_id': league_id})
                    related_league_ids = [row[0] for row in legacy_result.fetchall()]
                    if related_league_ids:
                        logger.warning(
                            "DEPRECATED: Using legacy league_mapping table for league %s. "
                            "Migrate to canonical model (league_source_mappings + canonical_leagues). "
                            "The league_mapping table will be removed in a future release.",
                            league_id,
                        )
                        logger.debug(
                            f"Legacy league_mapping: found {len(related_league_ids)} related "
                            f"league_ids for {league_id}"
                        )
                except Exception as exc:
                    logger.debug(f"Legacy league_mapping unavailable: {exc}")
                    await session.rollback()
            
            # If neither model found mappings, use original league_id
            if not related_league_ids:
                logger.debug(f"No mapping found for {league_id}, using original ID")
                related_league_ids = [league_id]
            
            # For national teams: expand to all national team competitions
            league_ctx_query = text("SELECT team_type FROM leagues WHERE id = :league_id")
            league_ctx_result = await session.execute(league_ctx_query, {'league_id': league_id})
            league_ctx_row = league_ctx_result.fetchone()
            if league_ctx_row and league_ctx_row[0] == 'national_team':
                nt_leagues_query = text("SELECT id FROM leagues WHERE team_type = 'national_team'")
                nt_result = await session.execute(nt_leagues_query)
                nt_ids = [row[0] for row in nt_result.fetchall()]
                if nt_ids:
                    related_league_ids = nt_ids
                    logger.debug(f"National team: expanded to {len(related_league_ids)} leagues")
            
            # Determine season start date to filter out old seasons
            from src.season_utils import get_season_start_date
            
            # Get league external_id to determine season type
            league_info_query = text("""
                SELECT external_id, season FROM leagues WHERE id = :league_id
            """)
            league_info_result = await session.execute(league_info_query, {'league_id': league_id})
            league_info = league_info_result.fetchone()
            
            if league_info:
                if league_ctx_row and league_ctx_row[0] == 'national_team':
                    from datetime import timedelta, datetime as dt
                    season_start = dt.now() - timedelta(days=730)
                else:
                    season_start = get_season_start_date(league_info.season, league_info.external_id)
            else:
                # Fallback: use July of the season year
                season_start = get_season_start_date(season)
            
            logger.debug(f"Season start filter: {season_start}")
            
            # Query all finished matches from ALL related leagues (FT = Full Time)
            # Filter by season start date to exclude old seasons
            query = select(MatchORM).where(
                and_(
                    MatchORM.league_id.in_(related_league_ids),
                    MatchORM.status == 'FT',
                    MatchORM.fecha >= season_start,
                )
            )
            
            result = await session.execute(query)
            matches = result.scalars().all()
            
            if not matches:
                return LeagueAverages(
                    league_id=league_id,
                    season=season,
                    league_avg_home_goals=None,
                    league_avg_away_goals=None,
                    league_avg_home_xg=None,
                    league_avg_away_xg=None,
                    matches_count=0
                )
            
            # Calculate averages (goals + xG where available)
            home_goals = [m.home_goals for m in matches if m.home_goals is not None]
            away_goals = [m.away_goals for m in matches if m.away_goals is not None]
            # xG: excluir partidos con xG nulo
            home_xg = [float(m.home_xg) for m in matches if m.home_xg is not None]
            away_xg = [float(m.away_xg) for m in matches if m.away_xg is not None]
            
            return LeagueAverages(
                league_id=league_id,
                season=season,
                league_avg_home_goals=sum(home_goals) / len(home_goals) if home_goals else None,
                league_avg_away_goals=sum(away_goals) / len(away_goals) if away_goals else None,
                league_avg_home_xg=sum(home_xg) / len(home_xg) if home_xg else None,
                league_avg_away_xg=sum(away_xg) / len(away_xg) if away_xg else None,
                matches_count=len(matches)
            )
