"""
Unit tests for DatabaseManager.

These tests verify the database operations including connection pooling,
save operations, query methods, retry logic, and transaction handling.

Requirements: 4.2, 4.3, 4.4, 6.3
"""

import pytest
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import AsyncMock, patch, MagicMock

from sqlalchemy.exc import OperationalError, IntegrityError

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.models import League, Match


@pytest.fixture
def db_config():
    """Provide a test database configuration."""
    return DatabaseConfig(
        host="localhost",
        port=5432,
        database="test_db",
        user="test_user",
        password="test_password",
        min_pool_size=5,
        max_pool_size=20,
        query_timeout=30,
    )


@pytest.fixture
async def db_manager(db_config):
    """Provide a DatabaseManager instance for testing."""
    manager = DatabaseManager(db_config)
    yield manager
    await manager.close()


@pytest.fixture
def sample_league():
    """Provide a sample League object."""
    return League(
        id=uuid4(),
        external_id=39,
        name="Premier League",
        country="England",
        season=2023,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def sample_match():
    """Provide a sample Match object."""
    league_id = uuid4()
    return Match(
        id=uuid4(),
        external_id=867946,
        league_id=league_id,
        league_name="Premier League",
        fecha=datetime(2023, 8, 11, 19, 0, 0, tzinfo=timezone.utc),
        home_team="Manchester United",
        away_team="Newcastle",
        status="FT",
        home_goals=1,
        away_goals=0,
        home_xg=1.5,
        away_xg=0.8,
        odds_over_25=1.85,
        odds_under_25=2.00,
        odds_timestamp=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


class TestDatabaseManagerInitialization:
    """Test DatabaseManager initialization and connection pooling."""
    
    def test_init_creates_connection_url(self, db_config):
        """Test that initialization creates the correct connection URL."""
        manager = DatabaseManager(db_config)
        
        expected_url = (
            f"postgresql+asyncpg://{db_config.user}:{db_config.password}"
            f"@{db_config.host}:{db_config.port}/{db_config.database}"
        )
        assert manager._connection_url == expected_url
    
    @pytest.mark.asyncio
    async def test_initialize_creates_engine_and_session_factory(self, db_manager):
        """Test that initialize creates engine and session factory."""
        await db_manager.initialize()
        
        assert db_manager._engine is not None
        assert db_manager._session_factory is not None
    
    @pytest.mark.asyncio
    async def test_initialize_idempotent(self, db_manager):
        """Test that calling initialize multiple times is safe."""
        await db_manager.initialize()
        engine1 = db_manager._engine
        
        await db_manager.initialize()
        engine2 = db_manager._engine
        
        assert engine1 is engine2
    
    @pytest.mark.asyncio
    async def test_close_disposes_engine(self, db_manager):
        """Test that close disposes the engine."""
        await db_manager.initialize()
        assert db_manager._engine is not None
        
        await db_manager.close()
        assert db_manager._engine is None
        assert db_manager._session_factory is None


class TestDatabaseManagerRetry:
    """Test retry logic for transient errors."""
    
    @pytest.mark.asyncio
    async def test_retry_on_operational_error(self, db_manager):
        """Test that operations are retried on OperationalError."""
        call_count = 0
        
        async def failing_operation():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise OperationalError("Connection lost", None, None)
            return "success"
        
        result = await db_manager._retry_on_transient_error(failing_operation, max_retries=3)
        
        assert result == "success"
        assert call_count == 3
    
    @pytest.mark.asyncio
    async def test_retry_exhausted_raises_exception(self, db_manager):
        """Test that exception is raised when retries are exhausted."""
        async def always_failing_operation():
            raise OperationalError("Connection lost", None, None)
        
        with pytest.raises(OperationalError):
            await db_manager._retry_on_transient_error(always_failing_operation, max_retries=3)
    
    @pytest.mark.asyncio
    async def test_retry_on_integrity_error(self, db_manager):
        """Test that operations are retried on IntegrityError."""
        call_count = 0
        
        async def failing_operation():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise IntegrityError("Constraint violation", None, None)
            return "success"
        
        result = await db_manager._retry_on_transient_error(failing_operation, max_retries=3)
        
        assert result == "success"
        assert call_count == 2


class TestDatabaseManagerSaveOperations:
    """Test save operations with upsert logic."""
    
    @pytest.mark.asyncio
    async def test_save_league_calls_retry(self, db_manager, sample_league):
        """Test that save_league uses retry logic."""
        with patch.object(db_manager, '_retry_on_transient_error', new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = None
            
            await db_manager.save_league(sample_league)
            
            mock_retry.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_save_match_calls_retry(self, db_manager, sample_match):
        """Test that save_match uses retry logic."""
        with patch.object(db_manager, '_retry_on_transient_error', new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = None
            
            await db_manager.save_match(sample_match)
            
            mock_retry.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_update_match_odds_calls_retry(self, db_manager):
        """Test that update_match_odds uses retry logic."""
        match_id = uuid4()
        odds_timestamp = datetime.now(timezone.utc)
        
        with patch.object(db_manager, '_retry_on_transient_error', new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = None
            
            await db_manager.update_match_odds(match_id, 1.85, 2.00, odds_timestamp)
            
            mock_retry.assert_called_once()


class TestDatabaseManagerQueryMethods:
    """Test query methods return correct data."""
    
    @pytest.mark.asyncio
    async def test_match_orm_to_domain_conversion(self, db_manager):
        """Test conversion from ORM to domain model."""
        from src.db_models import MatchORM
        from decimal import Decimal
        
        match_orm = MatchORM(
            id=uuid4(),
            external_id=12345,
            league_id=uuid4(),
            league_name="Test League",
            fecha=datetime(2023, 1, 1, tzinfo=timezone.utc),
            home_team="Team A",
            away_team="Team B",
            status="FT",
            home_goals=2,
            away_goals=1,
            home_xg=Decimal("1.5"),
            away_xg=Decimal("0.8"),
            odds_over_25=Decimal("1.85"),
            odds_under_25=Decimal("2.00"),
            odds_timestamp=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        
        match = db_manager._match_orm_to_domain(match_orm)
        
        assert match.id == match_orm.id
        assert match.external_id == match_orm.external_id
        assert match.home_team == match_orm.home_team
        assert match.away_team == match_orm.away_team
        assert match.home_xg == 1.5
        assert match.away_xg == 0.8
        assert match.odds_over_25 == 1.85
        assert match.odds_under_25 == 2.00
    
    @pytest.mark.asyncio
    async def test_match_orm_to_domain_with_none_values(self, db_manager):
        """Test conversion handles None values correctly."""
        from src.db_models import MatchORM
        
        match_orm = MatchORM(
            id=uuid4(),
            external_id=12345,
            league_id=uuid4(),
            league_name="Test League",
            fecha=datetime(2023, 1, 1, tzinfo=timezone.utc),
            home_team="Team A",
            away_team="Team B",
            status="NS",
            home_goals=None,
            away_goals=None,
            home_xg=None,
            away_xg=None,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        
        match = db_manager._match_orm_to_domain(match_orm)
        
        assert match.home_goals is None
        assert match.away_goals is None
        assert match.home_xg is None
        assert match.away_xg is None
        assert match.odds_over_25 is None
        assert match.odds_under_25 is None
        assert match.odds_timestamp is None
