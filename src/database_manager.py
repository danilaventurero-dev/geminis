"""
Database Manager for the sports betting API integration system.

This module provides the DatabaseManager class which handles all database operations
including connection pooling, CRUD operations, transactions, and error handling.

Requirements: 4.2, 4.3, 4.4, 4.5, 4.6, 6.3
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError

from src.config_models import DatabaseConfig
from src.db_models import Base, LeagueORM, MatchORM
from src.models import League, Match
from src.logging_config import get_logger


logger = get_logger(__name__)


class DatabaseManager:
    """
    Manages all database operations with connection pooling and error handling.
    
    This class provides methods for saving and querying leagues and matches,
    with automatic upsert logic, transaction support, and retry on transient errors.
    
    Requirements: 4.2, 4.3, 4.4, 4.5, 4.6, 6.3
    """
    
    def __init__(self, config: DatabaseConfig):
        """
        Initialize the DatabaseManager with configuration.
        
        Args:
            config: Database configuration including connection parameters and pool settings
        
        Requirements: 4.3
        """
        self.config = config
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker] = None
        
        # Build connection URL
        self._connection_url = (
            f"postgresql+asyncpg://{config.user}:{config.password}"
            f"@{config.host}:{config.port}/{config.database}"
        )
        
        logger.info(
            "DatabaseManager initialized",
            host=config.host,
            port=config.port,
            database=config.database,
            min_pool_size=config.min_pool_size,
            max_pool_size=config.max_pool_size,
        )
    
    async def initialize(self):
        """
        Initialize the database engine and connection pool.
        
        This must be called before using any database operations.
        
        Requirements: 4.3
        """
        if self._engine is not None:
            logger.warning("DatabaseManager already initialized")
            return
        
        self._engine = create_async_engine(
            self._connection_url,
            pool_size=self.config.min_pool_size,
            max_overflow=self.config.max_pool_size - self.config.min_pool_size,
            pool_pre_ping=True,  # Verify connections before using
            echo=False,
        )
        
        self._session_factory = async_sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        
        logger.info("Database engine and connection pool initialized")
    
    async def create_tables(self):
        """
        Create all database tables if they don't exist.
        
        This should be called during system initialization.
        
        Requirements: 4.1
        """
        if self._engine is None:
            await self.initialize()
        
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        
        logger.info("Database tables created")
    
    async def close(self):
        """
        Close the database engine and cleanup connections.
        
        This should be called during system shutdown.
        
        Requirements: 4.3
        """
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None
            logger.info("Database connections closed")
    
    @asynccontextmanager
    async def _get_session(self):
        """
        Get a database session from the connection pool.
        
        This is a context manager that automatically handles session cleanup.
        
        Yields:
            AsyncSession: Database session
        
        Requirements: 4.3
        """
        if self._session_factory is None:
            await self.initialize()
        
        async with self._session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
    
    async def _retry_on_transient_error(self, operation, max_retries: int = 3):
        """
        Retry an operation on transient database errors.
        
        Args:
            operation: Async callable to execute
            max_retries: Maximum number of retry attempts
        
        Returns:
            Result of the operation
        
        Raises:
            Exception: If all retries are exhausted
        
        Requirements: 4.4
        """
        last_exception = None
        
        for attempt in range(max_retries):
            try:
                return await operation()
            except (OperationalError, IntegrityError) as e:
                last_exception = e
                if attempt < max_retries - 1:
                    delay = 0.1 * (2 ** attempt)  # Exponential backoff: 0.1s, 0.2s, 0.4s
                    logger.warning(
                        "Transient database error, retrying",
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=delay,
                        error=str(e),
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        "Max retries exhausted for database operation",
                        max_retries=max_retries,
                        error=str(e),
                    )
        
        raise last_exception
    
    async def save_league(self, league: League) -> None:
        """
        Save or update a league in the database.
        
        Uses INSERT ... ON CONFLICT UPDATE (upsert) to handle duplicates.
        
        Args:
            league: League object to save
        
        Requirements: 4.2, 4.5, 4.6
        """
        async def _save():
            async with self._get_session() as session:
                stmt = insert(LeagueORM).values(
                    id=league.id,
                    external_id=league.external_id,
                    name=league.name,
                    country=league.country,
                    season=league.season,
                    created_at=league.created_at,
                    updated_at=league.updated_at,
                )
                
                # On conflict, update all fields except id and created_at
                stmt = stmt.on_conflict_do_update(
                    constraint='uq_league_external_season',
                    set_={
                        'name': stmt.excluded.name,
                        'country': stmt.excluded.country,
                        'updated_at': datetime.utcnow(),
                    }
                )
                
                await session.execute(stmt)
                await session.commit()
                
                logger.info(
                    "League saved",
                    league_id=str(league.id),
                    external_id=league.external_id,
                    name=league.name,
                    season=league.season,
                )
        
        await self._retry_on_transient_error(_save)
    
    async def save_match(self, match: Match) -> None:
        """
        Save or update a match in the database.
        
        Uses INSERT ... ON CONFLICT UPDATE (upsert) to handle duplicates.
        
        Args:
            match: Match object to save
        
        Requirements: 4.2, 4.5, 4.6
        """
        async def _save():
            async with self._get_session() as session:
                stmt = insert(MatchORM).values(
                    id=match.id,
                    external_id=match.external_id,
                    league_id=match.league_id,
                    league_name=match.league_name,
                    fecha=match.fecha,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    status=match.status,
                    round=match.round,
                    home_goals=match.home_goals,
                    away_goals=match.away_goals,
                    home_xg=match.home_xg,
                    away_xg=match.away_xg,
                    odds_over_25=match.odds_over_25,
                    odds_under_25=match.odds_under_25,
                    odds_timestamp=match.odds_timestamp,
                    created_at=match.created_at,
                    updated_at=match.updated_at,
                )
                
                # On conflict, update all fields except id and created_at
                stmt = stmt.on_conflict_do_update(
                    index_elements=['external_id'],
                    set_={
                        'league_id': stmt.excluded.league_id,
                        'league_name': stmt.excluded.league_name,
                        'fecha': stmt.excluded.fecha,
                        'home_team': stmt.excluded.home_team,
                        'away_team': stmt.excluded.away_team,
                        'status': stmt.excluded.status,
                        'round': stmt.excluded.round,
                        'home_goals': stmt.excluded.home_goals,
                        'away_goals': stmt.excluded.away_goals,
                        'home_xg': stmt.excluded.home_xg,
                        'away_xg': stmt.excluded.away_xg,
                        'odds_over_25': stmt.excluded.odds_over_25,
                        'odds_under_25': stmt.excluded.odds_under_25,
                        'odds_timestamp': stmt.excluded.odds_timestamp,
                        'updated_at': datetime.utcnow(),
                    }
                )
                
                await session.execute(stmt)
                await session.commit()
                
                logger.info(
                    "Match saved",
                    match_id=str(match.id),
                    external_id=match.external_id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    fecha=match.fecha.isoformat(),
                    round=match.round,
                )
        
        await self._retry_on_transient_error(_save)
    
    async def update_match_odds(
        self,
        match_id: UUID,
        odds_over: float,
        odds_under: float,
        odds_timestamp: datetime
    ) -> None:
        """
        Update the betting odds for an existing match.
        
        Args:
            match_id: Internal match ID
            odds_over: Odds for Over 2.5 goals
            odds_under: Odds for Under 2.5 goals
            odds_timestamp: When the odds were captured
        
        Requirements: 4.2
        """
        async def _update():
            async with self._get_session() as session:
                stmt = (
                    update(MatchORM)
                    .where(MatchORM.id == match_id)
                    .values(
                        odds_over_25=odds_over,
                        odds_under_25=odds_under,
                        odds_timestamp=odds_timestamp,
                        updated_at=datetime.utcnow(),
                    )
                )
                
                result = await session.execute(stmt)
                await session.commit()
                
                if result.rowcount == 0:
                    logger.warning("Match not found for odds update", match_id=str(match_id))
                else:
                    logger.info(
                        "Match odds updated",
                        match_id=str(match_id),
                        odds_over=odds_over,
                        odds_under=odds_under,
                    )
        
        await self._retry_on_transient_error(_update)
    
    async def get_league_by_external_id(self, external_id: int, season: int) -> Optional[League]:
        """
        Get a league by its external ID and season.
        
        Args:
            external_id: External API league ID
            season: Season year
        
        Returns:
            League object if found, None otherwise
        
        Requirements: 4.2
        """
        async with self._get_session() as session:
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == external_id,
                LeagueORM.season == season
            )
            result = await session.execute(stmt)
            league_orm = result.scalar_one_or_none()
            
            if league_orm is None:
                return None
            
            return League(
                id=league_orm.id,
                external_id=league_orm.external_id,
                name=league_orm.name,
                country=league_orm.country,
                season=league_orm.season,
                created_at=league_orm.created_at,
                updated_at=league_orm.updated_at,
            )
    
    async def get_match_by_external_id(self, external_id: int) -> Optional[Match]:
        """
        Get a match by its external ID.
        
        Args:
            external_id: External API match ID
        
        Returns:
            Match object if found, None otherwise
        
        Requirements: 4.2
        """
        async with self._get_session() as session:
            stmt = select(MatchORM).where(MatchORM.external_id == external_id)
            result = await session.execute(stmt)
            match_orm = result.scalar_one_or_none()
            
            if match_orm is None:
                return None
            
            return self._match_orm_to_domain(match_orm)
    
    async def get_matches_by_league_season(self, league_id: UUID, season: int) -> List[Match]:
        """
        Get all matches for a specific league and season.
        
        Args:
            league_id: Internal league ID
            season: Season year
        
        Returns:
            List of Match objects
        
        Requirements: 4.2
        """
        async with self._get_session() as session:
            stmt = select(MatchORM).where(MatchORM.league_id == league_id)
            result = await session.execute(stmt)
            match_orms = result.scalars().all()
            
            return [self._match_orm_to_domain(m) for m in match_orms]
    
    async def get_matches_by_status(self, status: str) -> List[Match]:
        """
        Get all matches with a specific status.
        
        Args:
            status: Match status (e.g., "NS", "LIVE", "FT")
        
        Returns:
            List of Match objects
        
        Requirements: 4.2
        """
        async with self._get_session() as session:
            stmt = select(MatchORM).where(MatchORM.status == status)
            result = await session.execute(stmt)
            match_orms = result.scalars().all()
            
            return [self._match_orm_to_domain(m) for m in match_orms]
    
    async def get_matches_needing_odds(self) -> List[Match]:
        """
        Get matches that don't have odds data yet.
        
        Returns matches with status "NS" (not started) and no odds.
        
        Returns:
            List of Match objects
        
        Requirements: 4.2
        """
        async with self._get_session() as session:
            stmt = select(MatchORM).where(
                MatchORM.status == "NS",
                MatchORM.odds_over_25.is_(None)
            )
            result = await session.execute(stmt)
            match_orms = result.scalars().all()
            
            return [self._match_orm_to_domain(m) for m in match_orms]
    
    @staticmethod
    def _match_orm_to_domain(match_orm: MatchORM) -> Match:
        """
        Convert a MatchORM object to a Match domain object.
        
        Args:
            match_orm: SQLAlchemy ORM object
        
        Returns:
            Match domain object
        """
        return Match(
            id=match_orm.id,
            external_id=match_orm.external_id,
            league_id=match_orm.league_id,
            league_name=match_orm.league_name,
            fecha=match_orm.fecha,
            home_team=match_orm.home_team,
            away_team=match_orm.away_team,
            status=match_orm.status,
            round=match_orm.round,
            home_goals=match_orm.home_goals,
            away_goals=match_orm.away_goals,
            home_xg=float(match_orm.home_xg) if match_orm.home_xg is not None else None,
            away_xg=float(match_orm.away_xg) if match_orm.away_xg is not None else None,
            odds_over_25=float(match_orm.odds_over_25) if match_orm.odds_over_25 is not None else None,
            odds_under_25=float(match_orm.odds_under_25) if match_orm.odds_under_25 is not None else None,
            odds_timestamp=match_orm.odds_timestamp,
            created_at=match_orm.created_at,
            updated_at=match_orm.updated_at,
        )
