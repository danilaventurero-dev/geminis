"""
Main entry point and CLI for the sports betting API integration system.

This module provides a command-line interface for synchronizing sports data
from the API-Football API to the local database.

Requirements: 8.1, 8.2
"""

import asyncio
import sys
from pathlib import Path

import click

from src.configuration_manager import ConfigurationManager
from src.api_client import APIClient
from src.data_mapper import DataMapper
from src.database_manager import DatabaseManager
from src.sync_orchestrator import SyncOrchestrator
from src.logging_config import setup_logging, get_logger
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.rating_calculator import RatingCalculator
from src.expected_goals_calculator import ExpectedGoalsCalculator
from src.expected_goals_engine import ExpectedGoalsEngine
from src.prediction_models import MatchPredictionRequest
from datetime import datetime
from uuid import UUID


# Initialize logger (will be configured after loading config)
logger = None


async def initialize_components():
    """
    Initialize all system components.
    
    Returns:
        Tuple of (api_client, data_mapper, database_manager, sync_orchestrator)
    
    Requirements: 8.1, 8.2
    """
    global logger
    
    # Load configuration
    try:
        config = ConfigurationManager.load()
        logger.info("Configuration loaded successfully")
    except Exception as e:
        print(f"Error loading configuration: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Setup logging
    setup_logging(
        log_level=config.config.logging.level,
        log_dir="logs",
        max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
    )
    
    # Initialize components
    try:
        # API Client
        api_client = APIClient(config.config.api)
        logger.info("API Client initialized")
        
        # Validate credentials
        is_valid = await api_client.validate_credentials()
        if not is_valid:
            logger.error("API credentials validation failed")
            await api_client.close()
            sys.exit(1)
        
        # Data Mapper
        data_mapper = DataMapper()
        logger.info("Data Mapper initialized")
        
        # Database Manager
        database_manager = DatabaseManager(config.config.database)
        await database_manager.initialize()
        logger.info("Database Manager initialized")
        
        # Create tables if they don't exist
        await database_manager.create_tables()
        logger.info("Database tables created/verified")
        
        # Sync Orchestrator
        sync_orchestrator = SyncOrchestrator(
            api_client=api_client,
            data_mapper=data_mapper,
            database_manager=database_manager
        )
        logger.info("Sync Orchestrator initialized")
        
        return api_client, data_mapper, database_manager, sync_orchestrator
        
    except Exception as e:
        logger.error(
            "Failed to initialize components",
            error=str(e),
            error_type=type(e).__name__,
            exc_info=True
        )
        sys.exit(1)


async def cleanup_components(api_client, database_manager):
    """
    Cleanup and close all components gracefully.
    
    Args:
        api_client: API client to close
        database_manager: Database manager to close
    
    Requirements: 8.1
    """
    try:
        if api_client:
            await api_client.close()
            logger.info("API Client closed")
        
        if database_manager:
            await database_manager.close()
            logger.info("Database Manager closed")
            
    except Exception as e:
        logger.error(
            "Error during cleanup",
            error=str(e),
            error_type=type(e).__name__
        )


@click.group()
def cli():
    """Sports Betting API Integration CLI."""
    global logger
    logger = get_logger(__name__)


@cli.command()
@click.option('--country', default=None, help='Filter leagues by country')
def sync_leagues(country):
    """
    Synchronize leagues from API to database.
    
    Requirements: 8.1, 8.2
    """
    async def run():
        api_client, data_mapper, db_manager, orchestrator = await initialize_components()
        
        try:
            logger.info("Starting league synchronization", country=country)
            count = await orchestrator.sync_leagues(country=country)
            logger.info(f"Successfully synchronized {count} leagues")
            print(f"✓ Synchronized {count} leagues")
            
        except Exception as e:
            logger.error(
                "League synchronization failed",
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            print(f"✗ Error: {e}", file=sys.stderr)
            sys.exit(1)
            
        finally:
            await cleanup_components(api_client, db_manager)
    
    asyncio.run(run())


@cli.command()
@click.option('--league-id', required=True, type=int, help='League ID')
@click.option('--season', required=True, type=int, help='Season year (e.g., 2023)')
@click.option('--from-date', default=None, help='Start date for incremental sync (YYYY-MM-DD)')
def sync_matches(league_id, season, from_date):
    """
    Synchronize matches for a league and season.
    
    Requirements: 8.1, 8.2
    """
    async def run():
        api_client, data_mapper, db_manager, orchestrator = await initialize_components()
        
        try:
            logger.info(
                "Starting match synchronization",
                league_id=league_id,
                season=season,
                from_date=from_date
            )
            count = await orchestrator.sync_matches(
                league_id=league_id,
                season=season,
                from_date=from_date
            )
            logger.info(f"Successfully synchronized {count} matches")
            print(f"✓ Synchronized {count} matches")
            
        except Exception as e:
            logger.error(
                "Match synchronization failed",
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            print(f"✗ Error: {e}", file=sys.stderr)
            sys.exit(1)
            
        finally:
            await cleanup_components(api_client, db_manager)
    
    asyncio.run(run())


@cli.command()
@click.option('--match-ids', default=None, help='Comma-separated list of match IDs (optional)')
def sync_odds(match_ids):
    """
    Synchronize betting odds for matches.
    
    If --match-ids is not provided, syncs odds for all matches needing updates.
    
    Requirements: 8.1, 8.2
    """
    async def run():
        api_client, data_mapper, db_manager, orchestrator = await initialize_components()
        
        try:
            # Parse match IDs if provided
            match_id_list = None
            if match_ids:
                match_id_list = [int(mid.strip()) for mid in match_ids.split(',')]
            
            logger.info("Starting odds synchronization", match_ids=match_id_list)
            count = await orchestrator.sync_odds(match_ids=match_id_list)
            logger.info(f"Successfully synchronized odds for {count} matches")
            print(f"✓ Synchronized odds for {count} matches")
            
        except Exception as e:
            logger.error(
                "Odds synchronization failed",
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            print(f"✗ Error: {e}", file=sys.stderr)
            sys.exit(1)
            
        finally:
            await cleanup_components(api_client, db_manager)
    
    asyncio.run(run())


@cli.command()
def status():
    """
    Show system status and configuration.
    
    Requirements: 8.1
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            
            print("\n=== Sports Betting API Integration Status ===\n")
            print(f"API URL: {config.config.api.api_url}")
            print(f"Rate Limit: {config.config.api.rate_limit_per_minute} requests/minute")
            print(f"Connection Timeout: {config.config.api.connection_timeout}s")
            print(f"Read Timeout: {config.config.api.read_timeout}s")
            print(f"Max Retries: {config.config.api.max_retries}")
            print(f"\nDatabase Host: {config.config.database.host}")
            print(f"Database Port: {config.config.database.port}")
            print(f"Database Name: {config.config.database.database}")
            print(f"Connection Pool: {config.config.database.min_pool_size}-{config.config.database.max_pool_size}")
            print(f"\nLog Level: {config.config.logging.level}")
            print(f"Log Format: {config.config.logging.format}")
            print("\n")
            
        except Exception as e:
            print(f"✗ Error loading configuration: {e}", file=sys.stderr)
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--country', default=None, help='Filter by country')
def list_leagues(country):
    """
    List all leagues in the database with their IDs.
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            # Initialize database
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            # Query all leagues
            async with db_manager._get_session() as session:
                from sqlalchemy import select
                from src.db_models import LeagueORM
                
                stmt = select(LeagueORM).order_by(LeagueORM.country, LeagueORM.name)
                
                if country:
                    stmt = stmt.where(LeagueORM.country == country)
                
                result = await session.execute(stmt)
                leagues = result.scalars().all()
            
            if not leagues:
                print("\n✗ No leagues found in database")
                if country:
                    print(f"   Try without --country filter or sync leagues first")
                else:
                    print("   Run 'python main.py sync-leagues' to populate database")
                print()
                await db_manager.close()
                return
            
            print(f"\n=== Leagues in Database ({len(leagues)} total) ===\n")
            
            current_country = None
            for league in leagues:
                if league.country != current_country:
                    if current_country is not None:
                        print()
                    print(f"{league.country}:")
                    current_country = league.country
                
                print(f"  • {league.name} (Season {league.season})")
                print(f"    ID: {league.id}")
                print(f"    External ID: {league.external_id}")
                print()
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--league-id', type=str, required=True, help='League UUID')
@click.option('--status', type=str, default=None, help='Filter by match status (NS, FT, etc.)')
@click.option('--round', type=int, default=None, help='Filter by round/matchday number')
@click.option('--from-date', type=str, default=None, help='Filter from date (YYYY-MM-DD)')
@click.option('--to-date', type=str, default=None, help='Filter to date (YYYY-MM-DD)')
@click.option('--limit', type=int, default=20, help='Maximum number of matches to show')
def list_matches(league_id, status, round, from_date, to_date, limit):
    """
    List matches for a specific league with optional filters.
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            # Initialize database
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            # Parse date filters
            from_datetime = None
            to_datetime = None
            if from_date:
                from_datetime = datetime.strptime(from_date, '%Y-%m-%d')
            if to_date:
                to_datetime = datetime.strptime(to_date, '%Y-%m-%d')
                to_datetime = to_datetime.replace(hour=23, minute=59, second=59)
            
            # Query matches
            async with db_manager._get_session() as session:
                from sqlalchemy import select
                from src.db_models import MatchORM, LeagueORM
                
                # Get league info
                league_stmt = select(LeagueORM).where(LeagueORM.id == UUID(league_id))
                league_result = await session.execute(league_stmt)
                league = league_result.scalar_one_or_none()
                
                if not league:
                    print(f"\n✗ League {league_id} not found")
                    print("   Use 'python main.py list-leagues' to see available leagues\n")
                    await db_manager.close()
                    return
                
                # Get matches
                stmt = select(MatchORM).where(MatchORM.league_id == UUID(league_id))
                
                if status:
                    stmt = stmt.where(MatchORM.status == status)
                
                if round is not None:
                    stmt = stmt.where(MatchORM.round == round)
                
                if from_datetime:
                    stmt = stmt.where(MatchORM.fecha >= from_datetime)
                
                if to_datetime:
                    stmt = stmt.where(MatchORM.fecha <= to_datetime)
                
                stmt = stmt.order_by(MatchORM.fecha.desc()).limit(limit)
                
                result = await session.execute(stmt)
                matches = result.scalars().all()
            
            if not matches:
                print(f"\n✗ No matches found for league {league.name}")
                if status:
                    print(f"   Status: {status}")
                if round is not None:
                    print(f"   Round: {round}")
                if from_date or to_date:
                    print(f"   Date Range: {from_date or 'any'} to {to_date or 'any'}")
                print()
                await db_manager.close()
                return
            
            print(f"\n=== Matches for {league.name} ({league.country}) ===")
            if status:
                print(f"Status: {status}")
            if round is not None:
                print(f"Round: {round}")
            if from_date or to_date:
                print(f"Date Range: {from_date or 'any'} to {to_date or 'any'}")
            print(f"Showing {len(matches)} matches\n")
            
            for match in matches:
                round_str = f"R{match.round}" if match.round else "?"
                print(f"[{round_str:3s}] {match.fecha.strftime('%Y-%m-%d %H:%M')} | {match.status:4s} | {match.home_team} vs {match.away_team}")
                print(f"      Match ID: {match.id}")
                if match.home_goals is not None and match.away_goals is not None:
                    print(f"      Score: {match.home_goals}-{match.away_goals}")
                if match.home_xg is not None and match.away_xg is not None:
                    print(f"      xG: {match.home_xg}-{match.away_xg}")
                if match.odds_over_25 is not None:
                    print(f"      Odds: Over {match.odds_over_25} / Under {match.odds_under_25}")
                print()
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--match-id', type=str, default=None, help='Match UUID')
@click.option('--home-team', type=str, default=None, help='Home team name')
@click.option('--away-team', type=str, default=None, help='Away team name')
@click.option('--league-id', type=str, default=None, help='League UUID')
@click.option('--reference-date', type=str, default=None, help='Reference date (YYYY-MM-DD HH:MM:SS)')
def calculate_xg(match_id, home_team, away_team, league_id, reference_date):
    """
    Calculate expected goals for a match.
    
    Either provide --match-id OR provide --home-team, --away-team, and --league-id.
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            # Initialize database
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            # Initialize prediction services
            team_stats_service = TeamStatisticsService(db_manager)
            league_stats_service = LeagueStatisticsService(db_manager)
            rating_calculator = RatingCalculator()
            xg_calculator = ExpectedGoalsCalculator()
            
            engine = ExpectedGoalsEngine(
                team_stats_service,
                league_stats_service,
                rating_calculator,
                xg_calculator
            )
            
            # Parse reference date
            ref_date = datetime.now()
            if reference_date:
                ref_date = datetime.strptime(reference_date, '%Y-%m-%d %H:%M:%S')
            
            # Build request
            if match_id:
                # Fetch match from database
                match = await db_manager.get_match_by_external_id(int(match_id))
                if not match:
                    print(f"✗ Match {match_id} not found", file=sys.stderr)
                    sys.exit(1)
                
                request = MatchPredictionRequest(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    league_id=match.league_id,
                    reference_date=ref_date
                )
            elif home_team and away_team and league_id:
                request = MatchPredictionRequest(
                    home_team=home_team,
                    away_team=away_team,
                    league_id=UUID(league_id),
                    reference_date=ref_date
                )
            else:
                print("✗ Must provide either --match-id OR (--home-team, --away-team, --league-id)", file=sys.stderr)
                sys.exit(1)
            
            # Calculate expected goals
            result = await engine.calculate_expected_goals(request)
            
            # Display results
            print("\n=== Expected Goals Calculation ===\n")
            print(f"Home Team: {request.home_team}")
            print(f"Away Team: {request.away_team}")
            print(f"Reference Date: {ref_date}")
            print()
            
            if result.error_message:
                print(f"✗ Error: {result.error_message}")
            elif result.expected_home_goals is None:
                print("✗ Unable to calculate (insufficient data)")
            else:
                print(f"Expected Home Goals: {result.expected_home_goals:.2f}")
                print(f"Expected Away Goals: {result.expected_away_goals:.2f}")
                print()
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--league-id', type=str, required=True, help='League UUID')
@click.option('--status', type=str, default='NS', help='Match status to filter (default: NS)')
@click.option('--reference-date', type=str, default=None, help='Reference date (YYYY-MM-DD HH:MM:SS)')
def batch_calculate_xg(league_id, status, reference_date):
    """
    Calculate expected goals for all matches with specified status in a league.
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            # Initialize database
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            # Initialize prediction services
            team_stats_service = TeamStatisticsService(db_manager)
            league_stats_service = LeagueStatisticsService(db_manager)
            rating_calculator = RatingCalculator()
            xg_calculator = ExpectedGoalsCalculator()
            
            engine = ExpectedGoalsEngine(
                team_stats_service,
                league_stats_service,
                rating_calculator,
                xg_calculator
            )
            
            # Parse reference date
            ref_date = datetime.now()
            if reference_date:
                ref_date = datetime.strptime(reference_date, '%Y-%m-%d %H:%M:%S')
            
            # Get matches
            matches = await db_manager.get_matches_by_status(status)
            league_matches = [m for m in matches if str(m.league_id) == league_id]
            
            if not league_matches:
                print(f"✗ No matches found with status '{status}' in league {league_id}")
                sys.exit(0)
            
            print(f"\n=== Batch Expected Goals Calculation ===\n")
            print(f"League: {league_id}")
            print(f"Status: {status}")
            print(f"Matches: {len(league_matches)}")
            print(f"Reference Date: {ref_date}\n")
            
            # Build requests
            requests = [
                MatchPredictionRequest(
                    match_id=m.id,
                    home_team=m.home_team,
                    away_team=m.away_team,
                    league_id=m.league_id,
                    reference_date=ref_date
                )
                for m in league_matches
            ]
            
            # Calculate batch
            results = await engine.calculate_batch(requests)
            
            # Display results
            success_count = 0
            for i, result in enumerate(results):
                match = league_matches[i]
                if result.error_message:
                    print(f"✗ {match.home_team} vs {match.away_team}: {result.error_message}")
                elif result.expected_home_goals is None:
                    print(f"- {match.home_team} vs {match.away_team}: Insufficient data")
                else:
                    print(f"✓ {match.home_team} vs {match.away_team}: {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
                    success_count += 1
            
            print(f"\n✓ Successfully calculated {success_count}/{len(results)} matches\n")
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--home-xg', type=float, required=True, help='Expected home goals')
@click.option('--away-xg', type=float, required=True, help='Expected away goals')
def simulate_match(home_xg, away_xg):
    """
    Simulate a match with specified expected goals.
    
    Requirements: 13.1, 13.2, 13.5
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            # Import simulation components
            from src.goal_distribution_service import GoalDistributionService
            from src.score_matrix_builder import ScoreMatrixBuilder
            from src.market_probability_aggregator import MarketProbabilityAggregator
            from src.match_simulation_engine import MatchSimulationEngine
            from src.prediction_models import ExpectedGoalsResult
            
            # Initialize database
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            # Initialize simulation engine
            goal_dist_service = GoalDistributionService()
            score_matrix_builder = ScoreMatrixBuilder()
            market_aggregator = MarketProbabilityAggregator()
            
            engine = MatchSimulationEngine(
                goal_dist_service,
                score_matrix_builder,
                market_aggregator,
                db_manager
            )
            
            # Create expected goals result
            xg_result = ExpectedGoalsResult(
                match_id=None,
                expected_home_goals=home_xg,
                expected_away_goals=away_xg
            )
            
            # Simulate match
            result = await engine.simulate_match(xg_result)
            
            # Display results
            print("\n=== Match Simulation Results ===\n")
            print(f"Expected Goals: Home {home_xg:.2f} - Away {away_xg:.2f}\n")
            
            if result.error_message:
                print(f"✗ Error: {result.error_message}")
            else:
                print("Market Probabilities:")
                print(f"  1X2:         Home {result.prob_home_win*100:.2f}% | Draw {result.prob_draw*100:.2f}% | Away {result.prob_away_win*100:.2f}%")
                print(f"  Over/Under:  Over 2.5: {result.prob_over_25*100:.2f}% | Under 2.5: {result.prob_under_25*100:.2f}%")
                print(f"  BTTS:        Yes {result.prob_btts_yes*100:.2f}% | No {result.prob_btts_no*100:.2f}%")
                print("\nMost Likely Scores:")
                for i, (score, prob) in enumerate(result.top_10_scores[:5], 1):
                    print(f"  {i}. {score} ({prob*100:.2f}%)")
                print()
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--league-id', type=str, required=True, help='League UUID')
@click.option('--status', type=str, default='NS', help='Match status to filter (default: NS)')
@click.option('--round', type=int, default=None, help='Filter by round/matchday number')
@click.option('--from-date', type=str, default=None, help='Filter from date (YYYY-MM-DD)')
@click.option('--to-date', type=str, default=None, help='Filter to date (YYYY-MM-DD)')
@click.option('--reference-date', type=str, default=None, help='Reference date for xG calculation (YYYY-MM-DD HH:MM:SS)')
def batch_simulate(league_id, status, round, from_date, to_date, reference_date):
    """
    Simulate all matches with specified filters in a league.
    
    Requirements: 13.3, 13.4, 13.5, 13.6
    """
    async def run():
        try:
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            # Import simulation components
            from src.goal_distribution_service import GoalDistributionService
            from src.score_matrix_builder import ScoreMatrixBuilder
            from src.market_probability_aggregator import MarketProbabilityAggregator
            from src.match_simulation_engine import MatchSimulationEngine
            
            # Initialize database
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            # Initialize prediction services
            team_stats_service = TeamStatisticsService(db_manager)
            league_stats_service = LeagueStatisticsService(db_manager)
            rating_calculator = RatingCalculator()
            xg_calculator = ExpectedGoalsCalculator()
            
            xg_engine = ExpectedGoalsEngine(
                team_stats_service,
                league_stats_service,
                rating_calculator,
                xg_calculator
            )
            
            # Initialize simulation engine
            goal_dist_service = GoalDistributionService()
            score_matrix_builder = ScoreMatrixBuilder()
            market_aggregator = MarketProbabilityAggregator()
            
            sim_engine = MatchSimulationEngine(
                goal_dist_service,
                score_matrix_builder,
                market_aggregator,
                db_manager
            )
            
            # Parse reference date
            ref_date = datetime.now()
            if reference_date:
                ref_date = datetime.strptime(reference_date, '%Y-%m-%d %H:%M:%S')
            
            # Parse date filters
            from_datetime = None
            to_datetime = None
            if from_date:
                from_datetime = datetime.strptime(from_date, '%Y-%m-%d')
            if to_date:
                to_datetime = datetime.strptime(to_date, '%Y-%m-%d')
                # Set to end of day
                to_datetime = to_datetime.replace(hour=23, minute=59, second=59)
            
            # Get matches with filters
            async with db_manager._get_session() as session:
                from sqlalchemy import select
                from src.db_models import MatchORM
                
                stmt = select(MatchORM).where(MatchORM.league_id == UUID(league_id))
                
                if status:
                    stmt = stmt.where(MatchORM.status == status)
                
                if round is not None:
                    stmt = stmt.where(MatchORM.round == round)
                
                if from_datetime:
                    stmt = stmt.where(MatchORM.fecha >= from_datetime)
                
                if to_datetime:
                    stmt = stmt.where(MatchORM.fecha <= to_datetime)
                
                stmt = stmt.order_by(MatchORM.fecha)
                
                result = await session.execute(stmt)
                match_orms = result.scalars().all()
                
                league_matches = [db_manager._match_orm_to_domain(m) for m in match_orms]
            
            if not league_matches:
                print(f"\n✗ No matches found with the specified filters")
                print(f"   League: {league_id}")
                print(f"   Status: {status}")
                if round is not None:
                    print(f"   Round: {round}")
                if from_date:
                    print(f"   From: {from_date}")
                if to_date:
                    print(f"   To: {to_date}")
                print()
                await db_manager.close()
                sys.exit(0)
            
            print(f"\n=== Batch Match Simulation ===\n")
            print(f"League: {league_id}")
            print(f"Status: {status}")
            if round is not None:
                print(f"Round: {round}")
            if from_date or to_date:
                print(f"Date Range: {from_date or 'any'} to {to_date or 'any'}")
            print(f"Matches: {len(league_matches)}")
            print(f"Reference Date: {ref_date}\n")
            
            # Step 1: Calculate expected goals for all matches
            print("Step 1: Calculating expected goals...")
            xg_requests = [
                MatchPredictionRequest(
                    match_id=m.id,
                    home_team=m.home_team,
                    away_team=m.away_team,
                    league_id=m.league_id,
                    reference_date=ref_date
                )
                for m in league_matches
            ]
            
            xg_results = await xg_engine.calculate_batch(xg_requests)
            
            # Step 2: Simulate all matches
            print("Step 2: Simulating matches...\n")
            sim_results = await sim_engine.simulate_batch(xg_results)
            
            # Display results
            print("Results:")
            print("-" * 80)
            success_count = 0
            for i, result in enumerate(sim_results):
                match = league_matches[i]
                round_str = f"R{match.round}" if match.round else "?"
                if result.error_message:
                    print(f"✗ [{round_str}] {match.home_team} vs {match.away_team}: {result.error_message}")
                elif result.expected_home_goals == 0.0:
                    print(f"- [{round_str}] {match.home_team} vs {match.away_team}: Insufficient data")
                else:
                    # SIMPLIFIED OUTPUT - ONLY Over/Under 2.5 (core for v1 strategy)
                    print(f"✓ [{round_str}] {match.home_team} vs {match.away_team}")
                    print(f"  Expected Goals: {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
                    print(f"  Over 2.5: {result.prob_over_25*100:.1f}%  |  Under 2.5: {result.prob_under_25*100:.1f}%")
                    print()
                    success_count += 1
            
            print("-" * 80)
            print(f"\n✓ Successfully simulated {success_count}/{len(sim_results)} matches\n")
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
def today():
    """
    Mostrar partidos de hoy y value bets detectadas.
    
    Comando principal para uso diario.
    """
    async def run():
        try:
            from datetime import date
            from src.db_models import ValueBetORM
            from sqlalchemy import select, and_
            
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            today = date.today()
            
            print("\n" + "="*80)
            print(f"PARTIDOS Y VALUE BETS - {today.strftime('%d/%m/%Y')}")
            print("="*80 + "\n")
            
            # Value bets pendientes para hoy
            async with db_manager._get_session() as session:
                stmt = select(ValueBetORM).where(
                    and_(
                        ValueBetORM.actual_result == 'PENDING',
                        ValueBetORM.match_date >= datetime.combine(today, datetime.min.time()),
                        ValueBetORM.match_date < datetime.combine(today, datetime.max.time())
                    )
                ).order_by(ValueBetORM.edge.desc())
                
                result = await session.execute(stmt)
                value_bets = result.scalars().all()
            
            if value_bets:
                print(f"🎯 VALUE BETS PARA HOY ({len(value_bets)})\n")
                
                for i, vb in enumerate(value_bets, 1):
                    emoji = "🔥" if vb.edge >= 0.15 else "⭐" if vb.edge >= 0.10 else "👍"
                    print(f"{emoji} #{i} {vb.home_team} vs {vb.away_team}")
                    print(f"   Hora: {vb.match_date.strftime('%H:%M')} UTC")
                    print(f"   {vb.bet_type} @ {vb.market_odds:.2f} | Edge: {vb.edge*100:.1f}% | Stake: {vb.recommended_stake}u")
                    print()
            else:
                print("No hay value bets para hoy\n")
            
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
@click.option('--api-key', envvar='THE_ODDS_API_KEY', help='The Odds API key')
def detect_value(api_key):
    """
    Detectar value bets con cuotas en vivo y guardar en BD.
    
    Usa la API key de THE_ODDS_API_KEY en .env o --api-key
    """
    async def run():
        try:
            if not api_key:
                print("✗ API key requerida")
                print("\nOpciones:")
                print("  1. Agregar THE_ODDS_API_KEY=tu_key en .env")
                print("  2. Usar --api-key tu_key")
                print("\nObtén tu key en: https://the-odds-api.com/\n")
                sys.exit(1)
            
            from src.the_odds_api_client import TheOddsAPIClient
            from src.value_bet_detector import ValueBetDetector
            from src.goal_distribution_service import GoalDistributionService
            from src.score_matrix_builder import ScoreMatrixBuilder
            from src.market_probability_aggregator import MarketProbabilityAggregator
            from src.match_simulation_engine import MatchSimulationEngine
            from src.value_models import MarketOdds
            from src.db_models import LeagueORM, MatchORM, ValueBetORM
            from sqlalchemy import select
            from uuid import uuid4
            
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            odds_client = TheOddsAPIClient(api_key)
            
            # Servicios de predicción
            team_stats_service = TeamStatisticsService(db_manager)
            league_stats_service = LeagueStatisticsService(db_manager)
            rating_calculator = RatingCalculator()
            xg_calculator = ExpectedGoalsCalculator()
            
            xg_engine = ExpectedGoalsEngine(
                team_stats_service,
                league_stats_service,
                rating_calculator,
                xg_calculator
            )
            
            # Servicios de simulación
            goal_dist_service = GoalDistributionService()
            score_matrix_builder = ScoreMatrixBuilder()
            market_aggregator = MarketProbabilityAggregator()
            
            sim_engine = MatchSimulationEngine(
                goal_dist_service,
                score_matrix_builder,
                market_aggregator,
                db_manager
            )
            
            # Detector de value bets
            value_detector = ValueBetDetector(min_edge=0.05, min_confidence=0.10)
            
            print("\n" + "="*80)
            print("DETECCIÓN DE VALUE BETS")
            print("="*80 + "\n")
            
            # Obtener liga actual (temporada 2025-2026)
            async with db_manager._get_session() as session:
                stmt = select(LeagueORM).where(
                    LeagueORM.external_id == 2014,
                    LeagueORM.season == 2025
                )
                result = await session.execute(stmt)
                league = result.scalar_one_or_none()
                
                if not league:
                    print("✗ Liga La Liga 2025-2026 no encontrada")
                    print("  Ejecuta: py main.py sync-season\n")
                    await db_manager.close()
                    await odds_client.close()
                    sys.exit(1)
                
                league_id = league.id
            
            print(f"Liga: {league.name} {league.season}-{league.season+1}\n")
            
            # Obtener eventos con cuotas
            print("Obteniendo cuotas de The Odds API...")
            events = await odds_client.get_odds(sport="soccer_spain_la_liga", markets="totals")
            print(f"✓ {len(events)} eventos encontrados\n")
            
            if not events:
                print("No hay partidos con cuotas disponibles\n")
                await db_manager.close()
                await odds_client.close()
                return
            
            # Procesar eventos
            value_bets = []
            processed = 0
            
            for event in events:
                odds_data = odds_client.extract_over_under_odds(event)
                if not odds_data:
                    continue
                
                # Buscar partido en BD
                async with db_manager._get_session() as session:
                    stmt = select(MatchORM).where(
                        MatchORM.league_id == league_id,
                        MatchORM.status == 'NS'
                    )
                    result = await session.execute(stmt)
                    upcoming_matches = result.scalars().all()
                
                match = None
                for m in upcoming_matches:
                    if odds_client.match_event_to_teams(event, m.home_team, m.away_team):
                        match = m
                        break
                
                if not match:
                    continue
                
                # Calcular predicción
                request = MatchPredictionRequest(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    league_id=match.league_id,
                    reference_date=datetime.utcnow()
                )
                
                xg_result = await xg_engine.calculate_expected_goals(request)
                if xg_result.error_message or xg_result.expected_home_goals is None:
                    continue
                
                sim_result = await sim_engine.simulate_match(xg_result)
                if sim_result.error_message:
                    continue
                
                # Detectar value bet
                market_odds = MarketOdds(
                    match_id=match.id,
                    market_type="over_under_25",
                    odds_over=odds_data['odds_over_25'],
                    odds_under=odds_data['odds_under_25'],
                    bookmaker=odds_data['bookmaker'],
                    timestamp=datetime.utcnow()
                )
                
                value_bet = value_detector.detect_value_bet(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    match_date=match.fecha,
                    xg_result=xg_result,
                    sim_result=sim_result,
                    market_odds=market_odds
                )
                
                if value_bet:
                    value_bets.append(value_bet)
                    
                    # Guardar en BD
                    async with db_manager._get_session() as session:
                        value_bet_orm = ValueBetORM(
                            id=uuid4(),
                            match_id=match.id,
                            home_team=match.home_team,
                            away_team=match.away_team,
                            match_date=match.fecha,
                            market_type="over_under_25",
                            bet_type=value_bet.recommended_market,
                            expected_home_goals=float(value_bet.expected_home_goals),
                            expected_away_goals=float(value_bet.expected_away_goals),
                            model_probability=float(value_bet.model_prob_over if value_bet.recommended_market == "OVER" else value_bet.model_prob_under),
                            confidence=float(value_bet.confidence),
                            market_odds=float(value_bet.recommended_odds),
                            implied_probability=float(value_bet.implied_prob_over if value_bet.recommended_market == "OVER" else value_bet.implied_prob_under),
                            bookmaker=market_odds.bookmaker,
                            edge=float(value_bet.edge_over if value_bet.recommended_market == "OVER" else value_bet.edge_under),
                            expected_value=float(value_bet.expected_value),
                            recommended_stake=value_bet.recommended_stake,
                            actual_result='PENDING',
                            odds_timestamp=market_odds.timestamp
                        )
                        session.add(value_bet_orm)
                        await session.commit()
                
                processed += 1
            
            print(f"✓ Procesados: {processed} partidos\n")
            
            if value_bets:
                print("="*80)
                print(f"VALUE BETS DETECTADAS: {len(value_bets)}")
                print("="*80 + "\n")
                
                for i, vb in enumerate(value_bets, 1):
                    emoji = "🔥" if vb.edge_over >= 0.15 or vb.edge_under >= 0.15 else "⭐" if vb.edge_over >= 0.10 or vb.edge_under >= 0.10 else "👍"
                    print(f"{emoji} #{i} {vb.home_team} vs {vb.away_team}")
                    print(f"   {vb.match_date.strftime('%Y-%m-%d %H:%M')} UTC")
                    print(f"   {vb.recommended_market} @ {vb.recommended_odds:.2f}")
                    edge = vb.edge_over if vb.recommended_market == "OVER" else vb.edge_under
                    print(f"   Edge: {edge*100:.1f}% | EV: {vb.expected_value*100:.1f}% | Stake: {vb.recommended_stake}u")
                    print()
            else:
                print("No se detectaron value bets\n")
            
            # Mostrar cuota API
            quota = odds_client.get_quota_info()
            print("="*80)
            print(f"API Requests: {quota['requests_used']} usados | {quota['requests_remaining']} restantes")
            print("="*80 + "\n")
            
            await db_manager.close()
            await odds_client.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
def view_bets():
    """
    Ver todas las value bets guardadas (pendientes y resueltas).
    """
    async def run():
        try:
            from src.db_models import ValueBetORM
            from sqlalchemy import select
            
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            async with db_manager._get_session() as session:
                stmt = select(ValueBetORM).order_by(
                    ValueBetORM.match_date.asc(),
                    ValueBetORM.edge.desc()
                )
                result = await session.execute(stmt)
                value_bets = result.scalars().all()
            
            if not value_bets:
                print("\nNo hay value bets guardadas\n")
                await db_manager.close()
                return
            
            pending = [vb for vb in value_bets if vb.actual_result == 'PENDING']
            won = [vb for vb in value_bets if vb.actual_result == 'WON']
            lost = [vb for vb in value_bets if vb.actual_result == 'LOST']
            
            print("\n" + "="*80)
            print(f"VALUE BETS: {len(value_bets)} total | {len(pending)} pendientes | {len(won)} ganadas | {len(lost)} perdidas")
            print("="*80 + "\n")
            
            if pending:
                print("PENDIENTES:\n")
                for i, vb in enumerate(pending, 1):
                    emoji = "🔥" if vb.edge >= 0.15 else "⭐" if vb.edge >= 0.10 else "👍"
                    print(f"{emoji} {vb.home_team} vs {vb.away_team}")
                    print(f"   {vb.match_date.strftime('%Y-%m-%d %H:%M')} | {vb.bet_type} @ {vb.market_odds:.2f}")
                    print(f"   Edge: {vb.edge*100:.1f}% | Stake: {vb.recommended_stake}u")
                    print()
            
            if won or lost:
                print("\nRESUELTAS:\n")
                total_stake = 0
                total_profit = 0
                
                for vb in won + lost:
                    emoji = "✅" if vb.actual_result == 'WON' else "❌"
                    print(f"{emoji} {vb.home_team} vs {vb.away_team} ({vb.actual_home_goals}-{vb.actual_away_goals})")
                    print(f"   {vb.bet_type} @ {vb.market_odds:.2f} | P/L: {vb.profit_loss:+.2f}u")
                    print()
                    
                    total_stake += vb.recommended_stake
                    if vb.profit_loss:
                        total_profit += float(vb.profit_loss)
                
                if total_stake > 0:
                    roi = (total_profit / total_stake) * 100
                    print("="*80)
                    print(f"ROI: {roi:+.2f}% | P/L: {total_profit:+.2f}u (de {total_stake}u apostadas)")
                    print("="*80)
            
            print()
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


@cli.command()
def sync_season():
    """
    Sincronizar temporada completa 2025-2026 de La Liga.
    """
    async def run():
        try:
            from src.football_data_client import FootballDataClient
            from src.db_models import LeagueORM, MatchORM
            from sqlalchemy import select
            from uuid import uuid4
            
            FOOTBALL_DATA_API_KEY = "def2cb66b5c74dc5be24e85dcf4d0fe4"
            SEASON = 2025
            
            config = ConfigurationManager.load()
            setup_logging(
                log_level=config.config.logging.level,
                log_dir="logs",
                max_bytes=config.config.logging.max_file_size_mb * 1024 * 1024
            )
            
            fd_client = FootballDataClient(FOOTBALL_DATA_API_KEY)
            db_manager = DatabaseManager(config.config.database)
            await db_manager.initialize()
            
            print("\n" + "="*80)
            print(f"SINCRONIZACIÓN - LA LIGA {SEASON}-{SEASON+1}")
            print("="*80 + "\n")
            
            # Obtener jornada actual
            current_matchday = await fd_client.get_current_matchday("la_liga", SEASON)
            print(f"Jornada actual: {current_matchday}")
            print(f"Sincronizando jornadas 1-{current_matchday}...\n")
            
            # Buscar o crear liga
            async with db_manager._get_session() as session:
                stmt = select(LeagueORM).where(
                    LeagueORM.external_id == 2014,
                    LeagueORM.season == SEASON
                )
                result = await session.execute(stmt)
                league = result.scalar_one_or_none()
                
                if not league:
                    league = LeagueORM(
                        id=uuid4(),
                        external_id=2014,
                        name="La Liga",
                        country="Spain",
                        season=SEASON,
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow()
                    )
                    session.add(league)
                    await session.commit()
                
                league_id = league.id
            
            # Sincronizar jornadas
            total_new = 0
            total_updated = 0
            
            for matchday in range(1, current_matchday + 1):
                fd_matches = await fd_client.get_competition_matches(
                    competition="la_liga",
                    season=SEASON,
                    matchday=matchday,
                    status=None
                )
                
                new = 0
                updated = 0
                async with db_manager._get_session() as session:
                    for fd_match in fd_matches:
                        match_id = fd_match.get('id')
                        
                        stmt = select(MatchORM).where(MatchORM.external_id == match_id)
                        result = await session.execute(stmt)
                        existing = result.scalar_one_or_none()
                        
                        status_map = {'FINISHED': 'FT', 'SCHEDULED': 'NS', 'TIMED': 'NS'}
                        status = status_map.get(fd_match.get('status'), 'NS')
                        
                        home_team = fd_match.get('homeTeam', {}).get('name', 'Unknown')
                        away_team = fd_match.get('awayTeam', {}).get('name', 'Unknown')
                        
                        score = fd_match.get('score', {})
                        full_time = score.get('fullTime', {})
                        home_goals = full_time.get('home')
                        away_goals = full_time.get('away')
                        
                        fecha = datetime.fromisoformat(fd_match.get('utcDate').replace('Z', '+00:00'))
                        
                        if existing:
                            existing.home_goals = home_goals
                            existing.away_goals = away_goals
                            existing.status = status
                            existing.fecha = fecha
                            existing.updated_at = datetime.utcnow()
                            updated += 1
                        else:
                            match_orm = MatchORM(
                                id=uuid4(),
                                external_id=match_id,
                                league_id=league_id,
                                league_name="La Liga",
                                fecha=fecha,
                                home_team=home_team,
                                away_team=away_team,
                                status=status,
                                round=matchday,
                                home_goals=home_goals,
                                away_goals=away_goals,
                                home_xg=None,
                                away_xg=None,
                                odds_over_25=None,
                                odds_under_25=None,
                                odds_timestamp=None,
                                created_at=datetime.utcnow(),
                                updated_at=datetime.utcnow()
                            )
                            session.add(match_orm)
                            new += 1
                    
                    await session.commit()
                
                print(f"J{matchday:2d}: +{new} nuevos, ~{updated} actualizados")
                total_new += new
                total_updated += updated
                
                await asyncio.sleep(6)  # Rate limit
            
            print("\n" + "="*80)
            print(f"✓ Completado: {total_new} nuevos | {total_updated} actualizados")
            print("="*80 + "\n")
            
            await fd_client.close()
            await db_manager.close()
            
        except Exception as e:
            print(f"✗ Error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(run())


if __name__ == '__main__':
    cli()
