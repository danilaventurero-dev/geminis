# Tasks: Match Simulation Engine

## Phase 1: Core Mathematical Components

### Task 1.1: Implement GoalDistributionService
- [ ] 1.1.1 Create `src/goal_distribution_service.py` with GoalDistribution dataclass
- [ ] 1.1.2 Implement `calculate_poisson_distribution()` method with Poisson formula
- [ ] 1.1.3 Add input validation (0.1 <= expected_goals <= 5.0)
- [ ] 1.1.4 Implement normalization logic when sum < 0.999
- [ ] 1.1.5 Add unit tests for Poisson calculations
- [ ] 1.1.6 Add property-based test for distribution normalization (Property 1)

### Task 1.2: Implement ScoreMatrixBuilder
- [ ] 1.2.1 Create `src/score_matrix_builder.py` with ScoreMatrix dataclass
- [ ] 1.2.2 Implement `build_score_matrix()` method to create 7x7 matrix
- [ ] 1.2.3 Calculate probabilities using independence: P(i,j) = P(i) * P(j)
- [ ] 1.2.4 Implement top 10 most likely scores extraction
- [ ] 1.2.5 Add consistency check (sum ≈ 1.0)
- [ ] 1.2.6 Add unit tests for matrix construction
- [ ] 1.2.7 Add property-based test for score independence (Property 2, 7)

### Task 1.3: Implement MarketProbabilityAggregator
- [ ] 1.3.1 Create `src/market_probability_aggregator.py` with MarketProbabilities dataclass
- [ ] 1.3.2 Implement `aggregate_1x2_market()` method
- [ ] 1.3.3 Implement `aggregate_over_under_market()` method
- [ ] 1.3.4 Implement `aggregate_btts_market()` method
- [ ] 1.3.5 Implement `aggregate_all_markets()` orchestrator method
- [ ] 1.3.6 Add consistency checks for each market (sum ≈ 1.0)
- [ ] 1.3.7 Add unit tests for each aggregation method
- [ ] 1.3.8 Add property-based tests for market consistency (Properties 3, 4, 5)

## Phase 2: Orchestration and Storage

### Task 2.1: Create Database Schema
- [ ] 2.1.1 Create migration file for `match_simulations` table
- [ ] 2.1.2 Add columns for all market probabilities
- [ ] 2.1.3 Add score_matrix_json JSONB column
- [ ] 2.1.4 Add CHECK constraints for probability consistency
- [ ] 2.1.5 Create indexes on match_id and simulation_timestamp
- [ ] 2.1.6 Create UNIQUE constraint on match_id
- [ ] 2.1.7 Run migration and verify schema

### Task 2.2: Implement MatchSimulationEngine
- [ ] 2.2.1 Create `src/match_simulation_engine.py` with SimulationResult dataclass
- [ ] 2.2.2 Implement constructor with dependency injection
- [ ] 2.2.3 Implement `simulate_match()` method with full orchestration flow
- [ ] 2.2.4 Add input validation for ExpectedGoalsResult
- [ ] 2.2.5 Add error handling with try/except blocks
- [ ] 2.2.6 Add logging for each step of simulation
- [ ] 2.2.7 Implement `simulate_batch()` method with asyncio.gather
- [ ] 2.2.8 Implement `store_simulation()` method with UPSERT logic
- [ ] 2.2.9 Add unit tests for orchestration logic
- [ ] 2.2.10 Add property-based test for reproducibility (Property 6)

### Task 2.3: Add Performance Monitoring
- [ ] 2.3.1 Add timing metrics for each simulation step
- [ ] 2.3.2 Add throughput metrics for batch processing
- [ ] 2.3.3 Add logging for performance statistics
- [ ] 2.3.4 Create performance benchmark tests (< 100ms per match)

## Phase 3: CLI Integration

### Task 3.1: Implement simulate-match Command
- [ ] 3.1.1 Add `simulate-match` command to `main.py`
- [ ] 3.1.2 Add --home-xg and --away-xg arguments
- [ ] 3.1.3 Format output with market probabilities as percentages
- [ ] 3.1.4 Display top 5 most likely scorelines
- [ ] 3.1.5 Add error handling and user-friendly messages
- [ ] 3.1.6 Test command manually with various inputs

### Task 3.2: Implement batch-simulate Command
- [ ] 3.2.1 Add `batch-simulate` command to `main.py`
- [ ] 3.2.2 Add --league-id and --status arguments
- [ ] 3.2.3 Integrate with ExpectedGoalsEngine to get xG values
- [ ] 3.2.4 Call simulate_batch() for all matches
- [ ] 3.2.5 Display summary table with all matches
- [ ] 3.2.6 Add progress indicator for batch processing
- [ ] 3.2.7 Test command with real league data

### Task 3.3: Implement Utility Commands
- [ ] 3.3.1 Add `list-simulations` command to view recent simulations
- [ ] 3.3.2 Add `resimulate` command to re-run simulation for a match
- [ ] 3.3.3 Add --format option for JSON output
- [ ] 3.3.4 Test all utility commands

## Phase 4: Testing and Validation

### Task 4.1: Property-Based Tests
- [ ] 4.1.1 Write test for Property 1 (Distribution Normalization)
- [ ] 4.1.2 Write test for Property 2 (Score Matrix Completeness)
- [ ] 4.1.3 Write test for Property 3 (1X2 Market Consistency)
- [ ] 4.1.4 Write test for Property 4 (Over/Under Market Consistency)
- [ ] 4.1.5 Write test for Property 5 (BTTS Market Consistency)
- [ ] 4.1.6 Write test for Property 6 (Reproducibility)
- [ ] 4.1.7 Write test for Property 7 (Score Matrix Independence)
- [ ] 4.1.8 Write test for Property 8 (Probability Bounds)
- [ ] 4.1.9 Write test for Property 9 (Market Aggregation Correctness)
- [ ] 4.1.10 Write test for Property 10 (Input Validation)

### Task 4.2: Integration Tests
- [ ] 4.2.1 Write test for database UPSERT behavior
- [ ] 4.2.2 Write test for foreign key constraints
- [ ] 4.2.3 Write test for probability CHECK constraints
- [ ] 4.2.4 Write test for JSON serialization/deserialization
- [ ] 4.2.5 Write end-to-end test from ExpectedGoalsResult to database
- [ ] 4.2.6 Write test for batch processing with database

### Task 4.3: Performance Tests
- [ ] 4.3.1 Write benchmark test for single simulation (< 100ms)
- [ ] 4.3.2 Write benchmark test for batch 100 simulations (< 10s)
- [ ] 4.3.3 Write benchmark test for Poisson calculation (< 10ms)
- [ ] 4.3.4 Write load test for concurrent simulations
- [ ] 4.3.5 Profile memory usage under load

## Phase 5: Documentation and Deployment

### Task 5.1: Documentation
- [ ] 5.1.1 Add docstrings to all public methods
- [ ] 5.1.2 Create README.md with usage examples
- [ ] 5.1.3 Document mathematical formulas in code comments
- [ ] 5.1.4 Add examples of CLI commands to documentation
- [ ] 5.1.5 Document integration points with Steps 2 and 4

### Task 5.2: Code Quality
- [ ] 5.2.1 Run type checker (mypy) and fix issues
- [ ] 5.2.2 Run linter (ruff) and fix issues
- [ ] 5.2.3 Ensure test coverage > 90%
- [ ] 5.2.4 Review and refactor for code clarity

### Task 5.3: Deployment Preparation
- [ ] 5.3.1 Update requirements.txt with new dependencies
- [ ] 5.3.2 Test migration on staging database
- [ ] 5.3.3 Create rollback plan for database migration
- [ ] 5.3.4 Verify integration with existing Steps 1 and 2
- [ ] 5.3.5 Run full test suite in CI/CD pipeline
