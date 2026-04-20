"""
Expected Goals Engine - Orchestrator for xG calculations.

This module orchestrates the complete flow of calculating expected goals
for matches, coordinating all services and calculators.
"""

import asyncio
import logging
import time
from typing import List, Optional
from datetime import datetime
from uuid import UUID

from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.domain.services.lambda_calculator import LambdaCalculator
from src.domain.models.data_quality_config import DataQualityConfig
from src.prediction_models import (
    LambdaConfig,
    MatchPredictionRequest,
    ExpectedGoalsResult
)


logger = logging.getLogger(__name__)


class ExpectedGoalsEngine:
    """Orchestrator for expected goals calculations."""
    
    def __init__(
        self,
        team_stats_service: TeamStatisticsService,
        league_stats_service: LeagueStatisticsService,
        lambda_calculator: Optional[LambdaCalculator] = None,
        data_quality_config: Optional[DataQualityConfig] = None,
        league_coverage_provider=None,
        # Legacy params kept for backward compat — ignored if lambda_calculator provided
        rating_calculator=None,
        xg_calculator=None,
    ):
        self.team_stats_service = team_stats_service
        self.league_stats_service = league_stats_service
        self.lambda_calculator = lambda_calculator or LambdaCalculator()
        self.data_quality_config = data_quality_config
        self.league_coverage_provider = league_coverage_provider
        # Legacy references (unused by new path, kept to avoid import errors)
        self.rating_calculator = rating_calculator
        self.xg_calculator = xg_calculator
        logger.info("ExpectedGoalsEngine initialized (LambdaCalculator mode)")
    
    async def calculate_expected_goals(
        self,
        request: MatchPredictionRequest
    ) -> ExpectedGoalsResult:
        """
        Calculate expected goals for a match.
        
        Flow:
        1. Validate inputs
        2. Get team statistics for both teams
        3. Get league averages
        4. Calculate ratings for both teams
        5. Calculate expected goals
        6. Return formatted result
        
        Args:
            request: Match prediction request with team names, league, and reference date
            
        Returns:
            ExpectedGoalsResult with calculated expected goals or error message
        """
        start_time = time.time()
        
        try:
            # Validate inputs
            if not request.home_team or not request.away_team:
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message="Missing team information"
                )
            
            if not request.league_id:
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message="Missing league information"
                )
            
            if not request.reference_date:
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message="Missing reference date"
                )
            
            logger.info(f"Calculating xG for {request.home_team} vs {request.away_team}")
            
            # Determine season from request or league
            season = request.season if hasattr(request, 'season') and request.season else 2024
            
            # Get season from the league (not from reference date)
            # A league's season field represents the season (e.g., 2024 for 2024-2025 season)
            from src.db_models import LeagueORM
            from sqlalchemy import select
            
            async with self.team_stats_service.db_manager._get_session() as session:
                league_query = select(LeagueORM).where(LeagueORM.id == request.league_id)
                league_result = await session.execute(league_query)
                league = league_result.scalar_one_or_none()
                
                if not league:
                    return ExpectedGoalsResult(
                        match_id=request.match_id,
                        expected_home_goals=None,
                        expected_away_goals=None,
                        error_message="League not found"
                    )
                
                season = league.season
            
            # Check if league is active (data quality gate)
            if self.data_quality_config and self.league_coverage_provider:
                try:
                    coverage = await self.league_coverage_provider.get_coverage(
                        league.external_id, season
                    )
                    if not self.data_quality_config.is_league_active(
                        league.external_id, coverage
                    ):
                        logger.warning(
                            f"Liga {league.name} excluida: cobertura xG {coverage:.1f}%"
                        )
                        return ExpectedGoalsResult(
                            match_id=request.match_id,
                            expected_home_goals=None,
                            expected_away_goals=None,
                            error_message=(
                                f"Liga excluida por cobertura xG insuficiente ({coverage:.1f}%)"
                            ),
                        )
                except Exception as e:
                    logger.warning(
                        f"Error checking league coverage, proceeding anyway: {e}"
                    )
            
            # Resolve team IDs (prefer UUIDs, fallback to names)
            home_team_id = request.home_team_id if hasattr(request, 'home_team_id') and request.home_team_id else None
            away_team_id = request.away_team_id if hasattr(request, 'away_team_id') and request.away_team_id else None
            
            # If team_ids not provided, look them up by external_id (preferred) or name (fallback)
            if not home_team_id and request.home_team:
                logger.warning(f"Looking up home team: {request.home_team}")
                async with self.team_stats_service.db_manager._get_session() as session:
                    from sqlalchemy import text
                    from src.name_normalizer import normalize_name
                    
                    home_normalized = normalize_name(request.home_team)
                    # Priority: 1) season NULL (any season) 2) specific season 3) any season
                    lookup_query = text("""
                        SELECT internal_team_id
                        FROM team_external_mappings
                        WHERE (team_name_normalized = :team_name_normalized OR external_id = :external_id)
                        AND (season IS NULL OR season = :season)
                        ORDER BY season DESC NULLS FIRST
                        LIMIT 1
                    """)
                    # Try to find by external_id if it's a number
                    ext_id = None
                    try:
                        if hasattr(request, 'home_team_external_id'):
                            ext_id = str(request.home_team_external_id)
                    except:
                        pass
                    
                    result = await session.execute(lookup_query, {
                        'team_name_normalized': home_normalized,
                        'season': season,
                        'external_id': ext_id or home_normalized
                    })
                    row = result.fetchone()
                    if row:
                        home_team_id = row[0] if isinstance(row[0], UUID) else UUID(str(row[0]))
            
            if not away_team_id and request.away_team:
                logger.warning(f"Looking up away team: {request.away_team}")
                async with self.team_stats_service.db_manager._get_session() as session:
                    from sqlalchemy import text
                    from src.name_normalizer import normalize_name
                    
                    away_normalized = normalize_name(request.away_team)
                    lookup_query = text("""
                        SELECT internal_team_id
                        FROM team_external_mappings
                        WHERE (team_name_normalized = :team_name_normalized OR external_id = :external_id)
                        AND (season IS NULL OR season = :season)
                        ORDER BY season DESC NULLS FIRST
                        LIMIT 1
                    """)
                    ext_id = None
                    try:
                        if hasattr(request, 'away_team_external_id'):
                            ext_id = str(request.away_team_external_id)
                    except:
                        pass
                    
                    result = await session.execute(lookup_query, {
                        'team_name_normalized': away_normalized,
                        'season': season,
                        'external_id': ext_id or away_normalized
                    })
                    row = result.fetchone()
                    if row:
                        away_team_id = row[0] if isinstance(row[0], UUID) else UUID(str(row[0]))
            
            # Validate we have team IDs
            if not home_team_id or not away_team_id:
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message=f"Could not resolve team IDs (home: {home_team_id}, away: {away_team_id})"
                )
            
            # Get statistics for both teams (parallel) using UUIDs
            home_season_stats, home_recent_form, away_season_stats, away_recent_form = await asyncio.gather(
                self.team_stats_service.get_season_statistics(
                    home_team_id, request.league_id, request.reference_date, season
                ),
                self.team_stats_service.get_recent_form(
                    home_team_id, request.league_id, request.reference_date, season
                ),
                self.team_stats_service.get_season_statistics(
                    away_team_id, request.league_id, request.reference_date, season
                ),
                self.team_stats_service.get_recent_form(
                    away_team_id, request.league_id, request.reference_date, season
                )
            )
            
            # Get league averages
            league_averages = await self.league_stats_service.get_league_averages(
                request.league_id, season
            )
            
            # Check if we have sufficient data
            if league_averages.matches_count == 0:
                logger.warning(f"No league data for league {request.league_id}, season {season}")
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message="Insufficient league data"
                )
            
            # Calculate lambdas using LambdaCalculator (3-layer model)
            lambda_result = self.lambda_calculator.calculate(
                home_season=home_season_stats,
                away_season=away_season_stats,
                home_recent=home_recent_form,
                away_recent=away_recent_form,
                league_avg=league_averages,
            )
            
            if lambda_result.error_message:
                logger.warning(f"LambdaCalculator error: {lambda_result.error_message}")
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message=lambda_result.error_message
                )
            
            # Log performance
            elapsed_time = (time.time() - start_time) * 1000
            logger.info(
                f"xG calculation completed in {elapsed_time:.2f}ms "
                f"(λH={lambda_result.lambda_home:.3f}, λA={lambda_result.lambda_away:.3f}, "
                f"xg_real={lambda_result.used_xg_real}, v={lambda_result.model_version})"
            )
            
            return ExpectedGoalsResult(
                match_id=request.match_id,
                expected_home_goals=lambda_result.lambda_home,
                expected_away_goals=lambda_result.lambda_away,
                error_message=None,
                lambda_home_struct=lambda_result.lambda_home_struct,
                lambda_away_struct=lambda_result.lambda_away_struct,
                lambda_home_recent=lambda_result.lambda_home_recent,
                lambda_away_recent=lambda_result.lambda_away_recent,
            )
            
        except Exception as e:
            logger.error(f"Error calculating expected goals: {str(e)}", exc_info=True)
            return ExpectedGoalsResult(
                match_id=request.match_id,
                expected_home_goals=None,
                expected_away_goals=None,
                error_message=f"Calculation error: {str(e)}"
            )
    
    async def calculate_batch(
        self,
        requests: List[MatchPredictionRequest]
    ) -> List[ExpectedGoalsResult]:
        """
        Calculate expected goals for multiple matches concurrently.
        
        Args:
            requests: List of match prediction requests
            
        Returns:
            List of ExpectedGoalsResult in the same order as requests
        """
        start_time = time.time()
        logger.info(f"Starting batch calculation for {len(requests)} matches")
        
        # Process all requests concurrently
        results = await asyncio.gather(
            *[self.calculate_expected_goals(req) for req in requests],
            return_exceptions=True
        )
        
        # Handle any exceptions that occurred
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Error in batch calculation for match {i}: {str(result)}")
                processed_results.append(ExpectedGoalsResult(
                    match_id=requests[i].match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message=f"Batch calculation error: {str(result)}"
                ))
            else:
                processed_results.append(result)
        
        elapsed_time = time.time() - start_time
        logger.info(f"Batch calculation completed in {elapsed_time:.2f}s")
        
        return processed_results
