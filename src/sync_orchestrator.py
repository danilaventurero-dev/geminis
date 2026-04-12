"""
Sync Orchestrator for coordinating data synchronization.

This module provides the SyncOrchestrator class which coordinates the synchronization
of sports data from the API to the database, implementing a DB-first strategy to
minimize API requests.

Requirements: 2.1, 2.2, 2.5, 4.2, 4.6, 5.1, 6.5, 7.1, 7.2
"""

from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from src.api_client import APIClient
from src.data_mapper import DataMapper
from src.database_manager import DatabaseManager
from src.models import League, Match
from src.logging_config import get_logger
from src.infrastructure.database.canonical_league_repository import CanonicalLeagueRepositoryImpl
from src.team_statistics_service import TeamStatisticsService


logger = get_logger(__name__)


class SyncOrchestrator:
    """
    Orchestrates synchronization of sports data from API to database.
    
    This class implements a DB-first strategy:
    1. Check database first for existing data
    2. Only fetch from API if data is missing or needs update
    3. Minimize API requests to respect rate limits
    
    Requirements: 2.1, 2.2, 2.5, 4.2, 4.6, 5.1, 6.5
    """
    
    def __init__(
        self,
        api_client: APIClient,
        data_mapper: DataMapper,
        database_manager: DatabaseManager,
        canonical_repo: Optional[CanonicalLeagueRepositoryImpl] = None,
        team_stats_service: Optional[TeamStatisticsService] = None
    ):
        """
        Initialize the sync orchestrator.
        
        Args:
            api_client: API client for fetching data
            data_mapper: Data mapper for transforming API responses
            database_manager: Database manager for persistence
            canonical_repo: Repository for canonical leagues (activation control)
            team_stats_service: Service for calculating team statistics
        
        Requirements: 2.1, 2.2, 4.2, 5.1
        """
        self.api_client = api_client
        self.data_mapper = data_mapper
        self.database_manager = database_manager
        self.canonical_repo = canonical_repo
        self.team_stats_service = team_stats_service
        
        logger.info("SyncOrchestrator initialized")
    
    async def sync_leagues(self, country: Optional[str] = None) -> int:
        """
        Synchronize leagues from API to database.
        
        This method:
        1. Fetches leagues from API
        2. Expands each league into multiple entries (one per season)
        3. Transforms them using DataMapper
        4. Saves them to database (upsert)
        
        Args:
            country: Optional country filter
        
        Returns:
            Number of leagues synchronized
        
        Requirements: 2.1, 2.2, 4.2, 5.1, 7.1, 7.2
        """
        logger.info("Starting league synchronization", country=country)
        
        try:
            # Fetch leagues from API
            response = await self.api_client.get_leagues(country=country)
            
            if not response.success:
                logger.error(
                    "Failed to fetch leagues from API",
                    error=response.error,
                    status_code=response.status_code
                )
                return 0
            
            # Extract league data from response
            api_leagues = response.data.get('response', [])
            logger.info(f"Fetched {len(api_leagues)} leagues from API")
            
            # Transform and save each league
            saved_count = 0
            for api_league in api_leagues:
                try:
                    # API returns leagues with multiple seasons
                    # We need to create one league entry per season
                    league_info = api_league.get('league', {})
                    country_info = api_league.get('country', {})
                    seasons = api_league.get('seasons', [])
                    
                    # Create a league entry for each season
                    for season_info in seasons:
                        try:
                            # Build a flat structure for the data mapper
                            flat_league = {
                                'id': league_info.get('id'),
                                'name': league_info.get('name'),
                                'country': country_info.get('name'),
                                'season': season_info.get('year')
                            }
                            
                            # Transform API data to domain model
                            league = self.data_mapper.map_league(flat_league)
                            
                            # Save to database (upsert)
                            await self.database_manager.save_league(league)
                            saved_count += 1
                            
                        except Exception as e:
                            # Log error but continue processing other seasons
                            logger.error(
                                "Failed to process league season",
                                error=str(e),
                                error_type=type(e).__name__,
                                league_id=league_info.get('id'),
                                season=season_info.get('year')
                            )
                            continue
                    
                except Exception as e:
                    # Log error but continue processing other leagues
                    logger.error(
                        "Failed to process league",
                        error=str(e),
                        error_type=type(e).__name__,
                        league_data=api_league
                    )
                    continue
            
            logger.info(
                "League synchronization completed",
                total_fetched=len(api_leagues),
                successfully_saved=saved_count
            )
            
            return saved_count
            
        except Exception as e:
            logger.error(
                "League synchronization failed",
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            return 0
    
    async def sync_matches(
        self,
        league_id: int,
        season: int,
        from_date: Optional[str] = None
    ) -> int:
        """
        Synchronize matches for a league and season with incremental updates.
        
        This method implements DB-first strategy:
        1. Query DB for last sync date if from_date not provided
        2. Fetch only fixtures from last sync date (incremental)
        3. Transform matches using DataMapper
        4. Upsert matches to DB (update existing, insert new)
        5. Validate data health and update league activation status
        
        Args:
            league_id: League ID
            season: Season year
            from_date: Optional start date (YYYY-MM-DD) for incremental sync
        
        Returns:
            Number of matches synchronized
        
        Requirements: 2.1, 2.2, 2.5, 4.2, 4.6, 5.1, 7.1, 7.2
        """
        logger.info(
            "Starting match synchronization",
            league_id=league_id,
            season=season,
            from_date=from_date
        )
        
        try:
            # If no from_date provided, calculate it based on last sync
            if not from_date:
                # Default to 7 days ago for incremental updates
                from_date = (datetime.utcnow() - timedelta(days=7)).strftime('%Y-%m-%d')
                logger.info(f"Using calculated from_date: {from_date}")
            
            # Fetch fixtures from API
            response = await self.api_client.get_fixtures(
                league_id=league_id,
                season=season,
                from_date=from_date
            )
            
            if not response.success:
                logger.error(
                    "Failed to fetch fixtures from API",
                    error=response.error,
                    status_code=response.status_code,
                    league_id=league_id,
                    season=season
                )
                return 0
            
            # Extract fixture data from response
            api_fixtures = response.data.get('response', [])
            logger.info(f"Fetched {len(api_fixtures)} fixtures from API")
            
            # Transform and save each match
            saved_count = 0
            for api_fixture in api_fixtures:
                try:
                    # Transform API data to domain model
                    match = self.data_mapper.map_match(api_fixture)
                    
                    # Save to database (upsert - update existing or insert new)
                    await self.database_manager.save_match(match)
                    saved_count += 1
                    
                except Exception as e:
                    # Log error but continue processing other matches
                    logger.error(
                        "Failed to process match",
                        error=str(e),
                        error_type=type(e).__name__,
                        fixture_id=api_fixture.get('fixture', {}).get('id')
                    )
                    continue
            
            # --- Data Health Check Phase ---
            if self.canonical_repo and self.team_stats_service:
                await self._validate_league_health(league_id, season)

            logger.info(
                "Match synchronization completed",
                league_id=league_id,
                season=season,
                total_fetched=len(api_fixtures),
                successfully_saved=saved_count
            )
            
            return saved_count
            
        except Exception as e:
            logger.error(
                "Match synchronization failed",
                error=str(e),
                error_type=type(e).__name__,
                league_id=league_id,
                season=season,
                exc_info=True
            )
            return 0

    async def _validate_league_health(self, external_league_id: int, season: int):
        """
        Validates if all teams in the league have sufficient data for predictions.
        Deactivates the league in canonical_leagues if health check fails.
        """
        logger.info(f"Running health check for league {external_league_id} season {season}")
        
        try:
            # 1. Find the canonical league ID
            mapping = await self.canonical_repo.find_mapping("api-football", external_league_id, season)
            if not mapping:
                logger.warning(f"No canonical mapping found for league {external_league_id}, skipping health check")
                return

            canonical_id = mapping.canonical_league_id
            
            # 2. Get all teams in this league for this season
            async with self.database_manager._get_session() as session:
                from sqlalchemy import text
                teams_query = text("""
                    SELECT DISTINCT home_team_id FROM matches 
                    WHERE league_id = (SELECT id FROM leagues WHERE external_id = :ext_id AND season = :season)
                """)
                # We only need one set of IDs to check if they have FT matches
                # A better implementation would query team_external_mappings
                res = await session.execute(teams_query, {"ext_id": external_league_id, "season": season})
                teams = [row[0] for row in res.fetchall() if row[0]]

            if not teams:
                logger.warning(f"No teams found for league {external_league_id}, marking as inactive")
                await self.canonical_repo.set_active(canonical_id, False)
                return

            # 3. Check each team's stats
            is_healthy = True
            missing_teams = []
            
            for team_id in teams:
                stats = await self.team_stats_service.get_season_statistics(
                    internal_team_id=team_id,
                    league_id=None, # Service will use internal_team_id
                    reference_date=datetime.utcnow(),
                    season=season
                )
                
                if stats.avg_home_goals_scored is None or stats.avg_away_goals_scored is None:
                    is_healthy = False
                    missing_teams.append(str(team_id))

            if not is_healthy:
                logger.error(f"League {external_league_id} health check FAILED. Teams missing data: {missing_teams}")
                await self.canonical_repo.set_active(canonical_id, False)
            else:
                logger.info(f"League {external_league_id} health check PASSED.")
                await self.canonical_repo.set_active(canonical_id, True)

        except Exception as e:
            logger.error(f"Error during league health check: {e}", exc_info=True)
    
    async def sync_odds(self, match_ids: Optional[List[int]] = None) -> int:
        """
        Synchronize betting odds for matches.
        
        This method implements DB-first strategy:
        1. Query DB for matches needing odds updates (if match_ids not provided)
        2. For each match, fetch odds from API
        3. Transform odds using DataMapper
        4. Update match records with odds data
        
        Args:
            match_ids: Optional list of match IDs to sync odds for.
                      If None, syncs odds for all matches needing updates.
        
        Returns:
            Number of matches with odds synchronized
        
        Requirements: 2.1, 2.2, 4.2, 5.1, 7.1, 7.2
        """
        logger.info("Starting odds synchronization", match_ids=match_ids)
        
        try:
            # If no match_ids provided, get matches needing odds from DB
            if match_ids is None:
                matches_needing_odds = await self.database_manager.get_matches_needing_odds()
                match_ids = [match.external_id for match in matches_needing_odds]
                logger.info(f"Found {len(match_ids)} matches needing odds updates")
            
            if not match_ids:
                logger.info("No matches need odds updates")
                return 0
            
            # Sync odds for each match
            updated_count = 0
            for match_id in match_ids:
                try:
                    # Fetch odds from API
                    response = await self.api_client.get_fixture_odds(fixture_id=match_id)
                    
                    if not response.success:
                        logger.warning(
                            "Failed to fetch odds for match",
                            match_id=match_id,
                            error=response.error
                        )
                        continue
                    
                    # Get match from DB
                    match = await self.database_manager.get_match_by_external_id(match_id)
                    if not match:
                        logger.warning(f"Match {match_id} not found in database")
                        continue
                    
                    # Transform odds data
                    updated_match = self.data_mapper.map_odds(response.data, match.id)
                    
                    # Update match with odds
                    if updated_match.odds_over_25 and updated_match.odds_under_25:
                        await self.database_manager.update_match_odds(
                            match_id=match.id,
                            odds_over=updated_match.odds_over_25,
                            odds_under=updated_match.odds_under_25,
                            odds_timestamp=updated_match.odds_timestamp
                        )
                        updated_count += 1
                    else:
                        logger.warning(
                            "No valid odds found for match",
                            match_id=match_id
                        )
                    
                except Exception as e:
                    # Log error but continue processing other matches
                    logger.error(
                        "Failed to process odds for match",
                        error=str(e),
                        error_type=type(e).__name__,
                        match_id=match_id
                    )
                    continue
            
            logger.info(
                "Odds synchronization completed",
                total_matches=len(match_ids),
                successfully_updated=updated_count
            )
            
            return updated_count
            
        except Exception as e:
            logger.error(
                "Odds synchronization failed",
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            return 0
