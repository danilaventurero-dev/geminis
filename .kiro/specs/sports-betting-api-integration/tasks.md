# Implementation Plan: Sports Betting API Integration

## Overview

Este plan implementa un sistema de integración con API-Football para recolectar y almacenar datos deportivos. El sistema utiliza un modelo simplificado con solo 2 tablas (leagues y matches) y 3 endpoints API principales.

Stack técnico: Python 3.11+, PostgreSQL, httpx, SQLAlchemy 2.0, structlog, Hypothesis para property-based testing.

## Tasks

- [x] 1. Set up project structure and dependencies
  - Create directory structure (src/, tests/, config/)
  - Create requirements.txt with dependencies: httpx, sqlalchemy[asyncio], asyncpg, structlog, pydantic, hypothesis, pytest, pytest-asyncio, pytest-postgresql, pytest-mock, httpx-mock
  - Create pyproject.toml for project configuration
  - Create .env.example with required environment variables
  - _Requirements: 8.1, 8.2_

- [x] 2. Implement Configuration Manager
  - [x] 2.1 Create configuration data models with Pydantic
    - Define APIConfig, DatabaseConfig, LoggingConfig classes
    - Add validation rules for required fields and types
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_
  
  - [x] 2.2 Implement ConfigurationManager class
    - Load configuration from YAML file and environment variables
    - Implement priority: environment variables override file config
    - Validate all required parameters on load
    - Fail fast if required configuration is missing
    - _Requirements: 8.1, 8.2, 8.3_
  
  - [x]* 2.3 Write property test for configuration validation
    - **Property 17: Configuration Validation**
    - **Validates: Requirements 8.2**
  
  - [x]* 2.4 Write unit tests for ConfigurationManager
    - Test loading from YAML file
    - Test loading from environment variables
    - Test environment variables override file config
    - Test failure with missing required parameter
    - _Requirements: 8.1, 8.2, 8.3_

- [ ] 3. Implement logging system
  - [ ] 3.1 Set up structlog configuration
    - Configure structured logging with JSON output
    - Add timestamp, log level, logger name to all logs
    - Configure log rotation (100 MB max file size)
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_
  
  - [ ] 3.2 Create logging utilities
    - Create helper functions for logging API requests
    - Create helper functions for logging database operations
    - Create helper functions for logging errors with stack traces
    - Add correlation ID support for request tracing
    - _Requirements: 7.1, 7.2, 7.3, 7.4_

- [ ] 4. Implement data models and database schema
  - [ ] 4.1 Create domain models
    - Define League, Match dataclasses
    - Add type hints for all fields
    - _Requirements: 4.1, 4.2, 4.5_
  
  - [ ] 4.2 Create SQLAlchemy ORM models
    - Define tables: leagues (league_id, name, country, season), matches (match_id, league_id, league_name, date, home_team, away_team, status, home_goals, away_goals, home_xg, away_xg, odds_over_25, odds_under_25, odds_timestamp)
    - Add indexes for league_id, match_id, status, date
    - Add foreign key constraint on matches.league_id referencing leagues.league_id
    - Add unique constraints for league_id and match_id
    - _Requirements: 4.1, 4.2, 4.6_
  
  - [ ]* 4.3 Write property test for unique identifier assignment
    - **Property 12: Unique Identifier Assignment**
    - **Validates: Requirements 5.6**
  
  - [ ]* 4.4 Write unit tests for data models
    - Test model instantiation with valid data
    - Test model validation with invalid data
    - _Requirements: 4.1, 4.2_

- [ ] 5. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 6. Implement Database Manager
  - [ ] 6.1 Create DatabaseManager class with connection pooling
    - Initialize asyncpg connection pool (min: 5, max: 20)
    - Implement create_tables method to initialize schema
    - Implement close method to cleanup connections
    - _Requirements: 4.3_
  
  - [ ] 6.2 Implement save methods with upsert logic
    - Implement save_league with INSERT ... ON CONFLICT UPDATE
    - Implement save_match with INSERT ... ON CONFLICT UPDATE
    - Add automatic timestamp recording (created_at, updated_at)
    - _Requirements: 4.2, 4.5, 4.6_
  
  - [ ] 6.3 Implement query methods
    - Implement get_league_by_id
    - Implement get_match_by_id
    - Implement get_matches_by_league
    - Implement get_matches_by_status
    - _Requirements: 4.2_
  
  - [ ] 6.4 Implement transaction support and error handling
    - Add transaction context manager
    - Implement retry logic for transient errors (max 3 attempts)
    - Implement automatic rollback on error
    - _Requirements: 4.4, 6.3_
  
  - [ ]* 6.5 Write property test for database round-trip
    - **Property 6: Database Storage Round-Trip**
    - **Validates: Requirements 4.2**
  
  - [ ]* 6.6 Write property test for automatic timestamps
    - **Property 7: Automatic Timestamp Recording**
    - **Validates: Requirements 4.5**
  
  - [ ]* 6.7 Write property test for upsert behavior
    - **Property 8: Upsert Behavior on Duplicates**
    - **Validates: Requirements 4.6**
  
  - [ ]* 6.8 Write property test for database operation logging
    - **Property 15: Database Operation Logging**
    - **Validates: Requirements 7.2**
  
  - [ ]* 6.9 Write unit tests for DatabaseManager
    - Test connection pool initialization
    - Test save operations with valid data
    - Test retry on transient error
    - Test rollback on transaction error
    - Test query methods return correct data
    - _Requirements: 4.2, 4.3, 4.4, 6.3_

- [ ] 7. Implement Data Mapper
  - [ ] 7.1 Create DataMapper class with transformation methods
    - Implement map_league to transform API response to League model
    - Implement map_match to transform API response to Match model
    - Implement map_odds to extract and transform odds data for matches
    - _Requirements: 5.1, 5.4_
  
  - [ ] 7.2 Implement normalization and validation
    - Normalize team and league names (remove extra whitespace, consistent capitalization)
    - Convert all dates to ISO 8601 format (UTC)
    - Validate all required fields are present
    - Reject transformation if required field is missing
    - _Requirements: 5.2, 5.3, 5.4, 5.5_
  
  - [ ]* 7.3 Write property test for field extraction and validation
    - **Property 9: Data Transformation Field Extraction and Validation**
    - **Validates: Requirements 5.1, 5.4**
  
  - [ ]* 7.4 Write property test for name normalization
    - **Property 10: Name Normalization**
    - **Validates: Requirements 5.2**
  
  - [ ]* 7.5 Write property test for ISO 8601 date conversion
    - **Property 11: ISO 8601 Date Conversion**
    - **Validates: Requirements 5.3**
  
  - [ ]* 7.6 Write unit tests for DataMapper
    - Test transformation with complete API response
    - Test transformation with missing required field
    - Test name normalization with multiple spaces
    - Test date conversion from various formats
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

- [x] 8. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 9. Implement rate limiting
  - [ ] 9.1 Create RateLimiter class with token bucket algorithm
    - Track request count per time window
    - Implement check_and_wait method to enforce rate limit
    - Throttle requests when 90% of limit is reached
    - Wait when rate limit is exceeded
    - _Requirements: 3.1, 3.2, 3.3_
  
  - [ ] 9.2 Add rate limit metrics logging
    - Log current request count, limit threshold, and action taken
    - _Requirements: 3.4_
  
  - [ ]* 9.3 Write property test for request tracking
    - **Property 4: Rate Limit Request Tracking**
    - **Validates: Requirements 3.1**
  
  - [ ]* 9.4 Write property test for metrics logging
    - **Property 5: Rate Limit Metrics Logging**
    - **Validates: Requirements 3.4**
  
  - [ ]* 9.5 Write unit tests for RateLimiter
    - Test request tracking increments correctly
    - Test throttling at 90% of limit
    - Test waiting when limit exceeded
    - _Requirements: 3.1, 3.2, 3.3_

- [ ] 10. Implement error handling utilities
  - [ ] 10.1 Create retry decorator with exponential backoff
    - Implement retry logic: 1s, 2s, 4s, 8s, 16s delays
    - Add jitter to prevent thundering herd
    - Support max_retries parameter (default: 5)
    - _Requirements: 3.5, 6.1_
  
  - [ ] 10.2 Create CircuitBreaker class
    - Implement states: CLOSED, OPEN, HALF_OPEN
    - Open circuit after 5 consecutive failures
    - Close circuit after 2 consecutive successes in HALF_OPEN
    - Timeout 60 seconds before transitioning to HALF_OPEN
    - _Requirements: 6.1, 6.5_
  
  - [ ]* 10.3 Write property test for error logging
    - **Property 13: Error Logging with Stack Trace**
    - **Validates: Requirements 6.4**
  
  - [ ]* 10.4 Write unit tests for error handling
    - Test retry with exponential backoff
    - Test circuit breaker state transitions
    - Test error logging includes stack trace
    - _Requirements: 3.5, 6.1, 6.4_

- [x] 11. Implement API Client
  - [x] 11.1 Create APIClient class with httpx
    - Initialize httpx.AsyncClient with connection pooling
    - Add authentication token to all request headers
    - Set timeouts: 5s connection, 30s read
    - _Requirements: 1.1, 1.4, 1.5_
  
  - [x] 11.2 Implement credential validation
    - Validate credentials on initialization
    - Log error and raise exception if credentials invalid
    - _Requirements: 1.2, 1.3_
  
  - [x] 11.3 Implement API endpoint methods
    - Implement get_leagues() - fetch available leagues
    - Implement get_fixtures(league_id, season, from_date, to_date) - supports incremental updates
    - Implement get_fixture_odds(fixture_id) - fetch odds for specific fixture
    - All methods use GET HTTP method
    - _Requirements: 2.1, 2.2_
  
  - [x] 11.4 Implement response parsing and error handling
    - Parse JSON responses
    - Handle malformed JSON with error logging
    - Return specific error codes for different failure types
    - Implement timeout handling (30s max)
    - Implement 429 error handling with exponential backoff
    - _Requirements: 2.2, 2.3, 3.5, 6.2_
  
  - [x] 11.5 Integrate rate limiting
    - Call rate limiter before each request
    - _Requirements: 3.1, 3.2, 3.3_
  
  - [x] 11.6 Integrate circuit breaker
    - Wrap API calls with circuit breaker
    - _Requirements: 6.1, 6.5_
  
  - [x] 11.7 Add request logging and metrics
    - Log each request with timestamp, endpoint, method, status code
    - Record performance metrics: start time, end time, duration
    - _Requirements: 7.1, 7.4_
  
  - [x]* 11.8 Write property test for authentication token inclusion
    - **Property 1: Authentication Token Inclusion**
    - **Validates: Requirements 1.4**
  
  - [x]* 11.9 Write property test for HTTP method correctness
    - **Property 2: HTTP Method Correctness**
    - **Validates: Requirements 2.1**
  
  - [x]* 11.10 Write property test for JSON parsing round-trip
    - **Property 3: JSON Parsing Round-Trip**
    - **Validates: Requirements 2.2**
  
  - [x]* 11.11 Write property test for API request logging
    - **Property 14: API Request Logging**
    - **Validates: Requirements 7.1**
  
  - [x]* 11.12 Write property test for performance metrics recording
    - **Property 16: Performance Metrics Recording**
    - **Validates: Requirements 7.4**
  
  - [x]* 11.13 Write unit tests for APIClient
    - Test initialization with valid credentials
    - Test initialization with invalid credentials
    - Test GET request to each endpoint
    - Test 429 error handling with backoff
    - Test timeout after 30 seconds
    - Test circuit breaker opens after failures
    - Test malformed JSON response handling
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3, 3.5, 6.2_

- [x] 12. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 13. Implement Sync Orchestrator
  - [x] 13.1 Create SyncOrchestrator class
    - Initialize with APIClient, DataMapper, DatabaseManager
    - _Requirements: 2.1, 2.2, 4.2, 5.1_
  
  - [x] 13.2 Implement sync_leagues method
    - Fetch leagues from API using get_leagues
    - Transform leagues using DataMapper
    - Save leagues to DB
    - _Requirements: 2.1, 2.2, 4.2, 5.1_
  
  - [x] 13.3 Implement sync_matches method with incremental updates
    - Query DB for last sync date
    - Fetch only fixtures from last sync date using from_date parameter
    - Transform matches using DataMapper
    - Upsert matches to DB (update existing, insert new)
    - _Requirements: 2.1, 2.2, 2.5, 4.2, 4.6, 5.1_
  
  - [x] 13.4 Implement sync_odds method
    - Query DB for matches needing odds updates
    - For each match, fetch odds from API using get_fixture_odds
    - Transform odds using DataMapper
    - Update match records with odds data
    - _Requirements: 2.1, 2.2, 4.2, 5.1_
  
  - [x] 13.5 Add error handling and logging
    - Continue processing other entities when one fails
    - Log all sync operations with counts
    - _Requirements: 6.5, 7.1, 7.2_
  
  - [x]* 13.6 Write integration tests for SyncOrchestrator
    - Test sync_leagues fetches and saves correctly
    - Test sync_matches with incremental update
    - Test sync_odds updates match records
    - Test error in one entity doesn't stop processing others
    - _Requirements: 2.1, 2.2, 2.5, 4.2, 4.6, 5.1, 6.5_

- [x] 14. Create main entry point and CLI
  - [x] 14.1 Create main.py with CLI interface
    - Add command: sync-leagues
    - Add command: sync-matches --league-id --season
    - Add command: sync-odds
    - Load configuration on startup
    - Initialize all components
    - Handle graceful shutdown
    - _Requirements: 8.1, 8.2_
  
  - [x]* 14.2 Write integration tests for CLI
    - Test each CLI command executes successfully
    - Test error handling when configuration is missing
    - _Requirements: 8.1, 8.2, 8.3_

- [x] 15. Final checkpoint - Ensure all tests pass
  - Run full test suite including all unit tests and property tests
  - Verify test coverage meets targets (80% line coverage, 75% branch coverage)
  - Ensure all 17 correctness properties have corresponding tests
  - Ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- The implementation uses a simplified data model with only 2 tables (leagues, matches)
- API Client has 3 main methods: get_leagues, get_fixtures, get_fixture_odds
- Data Mapper has 3 transformation methods: map_league, map_match, map_odds
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- All async code uses Python's asyncio with proper error handling
- The system is designed to be resilient with retry logic, circuit breakers, and comprehensive logging
