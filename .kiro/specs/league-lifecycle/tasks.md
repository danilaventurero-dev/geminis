# Tasks — League Lifecycle Management

## Task 1: Domain Models
- [x] 1.1 Create `src/domain/models/league_lifecycle.py` with `LeagueState` enum, `HealthMetrics`, and `HealthEvaluation` dataclasses
- [x] 1.2 Add `league_state: LeagueState` field to `CanonicalLeague` dataclass in `canonical_identity.py` (default `ACTIVE`)

## Task 2: LeagueHealthEvaluator Domain Service
- [x] 2.1 Create `src/domain/services/league_health_evaluator.py` with `VALID_TRANSITIONS` map, `determine_state()`, `should_skip_evaluation()`, and `build_reason()`
- [x] 2.2 Write Hypothesis property tests for Properties 1-4 and 7 in `tests/test_league_health_evaluator.py`

## Task 3: Repository Interface and Implementation
- [x] 3.1 Create `src/domain/repositories/league_health_repository.py` with `LeagueHealthRepository` ABC
- [x] 3.2 Create `src/infrastructure/database/league_health_repository.py` implementing the interface with SQLAlchemy async queries

## Task 4: Database Migration
- [x] 4.1 Create SQL migration: add `league_state` enum and column to `canonical_leagues`, create `league_health_evaluations` table
- [x] 4.2 Create data migration script: map existing `is_active`/`is_sandbox` values to `league_state`

## Task 5: EvaluateLeaguesUseCase
- [x] 5.1 Create `src/application/league_lifecycle/evaluate_leagues_use_case.py` with cooldown enforcement, metrics calculation (reusing `SandboxScorecardService`), and batch evaluation loop
- [ ] 5.2 Write Hypothesis property test for Property 5 (cooldown) and unit tests for error handling (Req 3.5)

## Task 6: Pick Routing Changes
- [x] 6.1 Add `route_pick(league_state)` function and integrate into existing pick generation pipeline, replacing `is_sandbox` checks
- [ ] 6.2 Write Hypothesis property test for Property 4 (routing) and unit tests for watchlist warning logging

## Task 7: CLI Commands
- [x] 7.1 Create `src/presentation/cli/leagues_command.py` with `--status`, `--evaluate`, `--set-state`, `--history` subcommands
- [ ] 7.2 Write unit tests for CLI validation (invalid slug, invalid state) and `--set-state` manual evaluation_type

## Task 8: Integration Tests
- [ ] 8.1 Write integration test for full evaluate flow: seed DB → run use case → verify state transitions and audit records
- [ ] 8.2 Write integration test for pick routing with real league states in test DB

## Task 9: Migration Execution and Deprecation
- [ ] 9.1 Run migration on dev DB, verify data integrity, update all queries that reference `is_active` or `is_sandbox` to use `league_state`
- [ ] 9.2 Add deprecation comments to `is_active` and `is_sandbox` columns; update `DataQualityConfig.is_league_active` to delegate to `league_state`
