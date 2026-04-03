# Implementation Plan: Canonical League Identity

## Overview

Phased implementation of a canonical identity layer for leagues, teams, and matches. Each phase delivers independent value with clear exit criteria. Tasks follow the dependency order within each phase as defined in the design document.

## Tasks

### Phase 1: Canonical Leagues + Season Resolution (R1-R6, R8)

- [x] 1. Create domain models and repository interfaces for canonical leagues
  - [x] 1.1 Create frozen dataclasses in `src/domain/models/canonical_identity.py`
    - Implement `CanonicalLeague`, `LeagueSourceMapping`, `LeagueAlias` as frozen dataclasses
    - Fields per design: UUID id, slug, display_name, country, season_type, current_season, provider_current_season, season_last_checked_at, competition_type, team_type, importance, is_active
    - _Requirements: 1.1, 1.2, 1.5, 1.6, 8.5_

  - [ ]* 1.2 Write property test for frozen domain models (Property 19)
    - **Property 19: Frozen domain models**
    - Verify that attempting to modify any attribute on CanonicalLeague, LeagueSourceMapping, or LeagueAlias raises FrozenInstanceError
    - Test file: `tests/test_canonical_models.py`
    - **Validates: Requirements 8.5**

  - [x] 1.3 Create `CanonicalLeagueRepository` interface in `src/domain/repositories/canonical_league_repository.py`
    - Define abstract methods: get_by_id, get_by_slug, get_active_leagues, save, update_current_season, update_provider_season, find_mapping, find_mapping_any_season, save_mapping, update_mapping_provider_name, update_mapping_reconciled_at, find_alias, save_alias, get_aliases_for_league
    - _Requirements: 8.2, 8.3_

  - [x] 1.4 Implement `CanonicalLeagueRepositoryImpl` in `src/infrastructure/database/canonical_league_repository.py`
    - PostgreSQL implementation using SQLAlchemy async
    - Create SQLAlchemy table models for `canonical_leagues`, `league_source_mappings`, `league_aliases`
    - Include all indexes and unique constraints from design schema
    - _Requirements: 8.3_

- [x] 2. Implement LeagueResolutionService and season utilities
  - [x] 2.1 Implement `LeagueResolutionService` in `src/domain/services/league_resolution_service.py`
    - Resolution strategy: (1) find mapping by (source, external_id, season), (2) fallback to any season and create new mapping, (3) if not found at all → return None
    - Naming drift detection: if provider_league_name changed → update mapping + create alias
    - `resolve_by_name()` fallback via display_name and aliases
    - _Requirements: 1.3, 2.3, 2.4, 2.5, 3.2, 3.4, 6.1, 6.2, 6.3_

  - [ ]* 2.2 Write property test for cross-season league resolution (Property 1)
    - **Property 1: Cross-season league resolution stability**
    - For any canonical league and two seasons S1, S2 with mapping for S1, resolving (source, external_id, S2) yields the same canonical_league_id
    - Test file: `tests/test_league_resolution_service.py`
    - **Validates: Requirements 1.3, 2.3, 2.4, 6.3**

  - [ ]* 2.3 Write property test for league alias resolution (Property 2)
    - **Property 2: League alias resolution fallback**
    - resolve_by_name(alias) returns correct canonical league; unknown strings return None
    - Test file: `tests/test_league_resolution_service.py`
    - **Validates: Requirements 3.2, 3.4**

  - [ ]* 2.4 Write property test for provider name preservation (Property 3)
    - **Property 3: Provider name preservation (round-trip)**
    - Stored provider_league_name is returned exactly as originally stored, no modification
    - Test file: `tests/test_league_resolution_service.py`
    - **Validates: Requirements 2.6, 10.6**

  - [ ]* 2.5 Write property test for league naming drift detection (Property 4)
    - **Property 4: League naming drift detection**
    - When provider_league_name changes for same (source, external_id, season), mapping is updated and old name becomes alias
    - Test file: `tests/test_reconciliation.py`
    - **Validates: Requirements 6.1, 6.2, 11.2, 15.1, 15.2**

  - [x] 2.6 Update `get_season_start_date` in `src/season_utils.py`
    - Accept `season_type: str` parameter ('calendar' or 'cross_year') instead of checking `CALENDAR_LEAGUES` set
    - Maintain backward compatibility with existing `league_external_id` parameter
    - _Requirements: 5.1, 5.4, 5.8_

  - [ ]* 2.7 Write property test for season start date calculation (Property 6)
    - **Property 6: Season start date calculation**
    - calendar → Jan 1 of season-1; cross_year → Jul 1 of season
    - Test file: `tests/test_season_utils.py`
    - **Validates: Requirements 5.4, 5.8**

- [x] 3. Implement season check use case and CLI commands
  - [x] 3.1 Implement `SeasonCheckUseCase` in `src/application/sync/season_check_use_case.py`
    - Query API-Football `/leagues?id=X` for active canonical leagues
    - Find season where `current = true`, store in `provider_current_season`
    - Update `season_last_checked_at`
    - Throttle: skip if `season_last_checked_at` within last 24 hours
    - Report discrepancies where `provider_current_season != current_season`
    - _Requirements: 5.5, 5.6, 5.9, 5.12_

  - [ ]* 3.2 Write property test for season drift flagging (Property 7)
    - **Property 7: Season drift flagging (no auto-update)**
    - When provider_current_season != current_season, discrepancy is reported but current_season is NOT modified
    - Test file: `tests/test_season_check.py`
    - **Validates: Requirements 5.6, 14.3**

  - [ ]* 3.3 Write property test for season check throttling (Property 8)
    - **Property 8: Season check throttling**
    - If season_last_checked_at is within 24 hours, API call is skipped
    - Test file: `tests/test_season_check.py`
    - **Validates: Requirements 5.12**

  - [ ]* 3.4 Write property test for new mapping season update (Property 9)
    - **Property 9: New mapping triggers season update**
    - When new LeagueSourceMapping is created for season S2 != current_season S1, current_season updates to S2
    - Test file: `tests/test_league_resolution_service.py`
    - **Validates: Requirements 5.10**

  - [x] 3.5 Add CLI commands for season management
    - Add `sync --check-seasons` command in `src/presentation/cli/` that calls `SeasonCheckUseCase`
    - Add `sync --update-season <league-slug> <season>` command to manually update `current_season`
    - _Requirements: 5.7_

- [x] 4. Migrate existing league data to canonical model
  - [x] 4.1 Create database migration script `scripts/migrate_canonical_leagues.py`
    - Create `canonical_leagues`, `league_source_mappings`, `league_aliases` tables (DDL from design)
    - Add `canonical_league_id` nullable FK column to `matches` table
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

  - [x] 4.2 Implement `MigrationService` (league portion) in `src/application/sync/migration_service.py`
    - Group existing `leagues` rows by `external_id` → create one CanonicalLeague per group
    - Create LeagueSourceMapping for each (external_id, season) pair
    - Populate LeagueAlias from distinct league_name values in matches that differ from display_name
    - Migrate data from legacy `league_mapping` table into new structures
    - Backfill `matches.canonical_league_id` via league_id → LeagueSourceMapping → canonical_league_id
    - Log unresolvable records and continue
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

  - [ ]* 4.3 Write property test for league migration grouping (Property 5)
    - **Property 5: League migration grouping**
    - Leagues sharing external_id across seasons produce exactly one CanonicalLeague, one mapping per (external_id, season), and aliases for name variants
    - Test file: `tests/test_migration_service.py`
    - **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5**

- [x] 5. Make sync_calendars.py data-driven
  - [x] 5.1 Update `sync_calendars.py` to read leagues from database
    - Read all CanonicalLeagues where `is_active = true` with their `current_season`
    - Replace hardcoded `leagues_config` dictionary
    - Use `LeagueResolutionService.resolve()` for each fixture during sync
    - Detect naming drift inline during sync (compare provider name with stored name)
    - _Requirements: 5.3, 5.11, 6.1, 6.2, 6.3, 15.1_

  - [x] 5.2 Update `LeagueStatisticsService` in `src/league_statistics_service.py`
    - Resolve related league IDs through LeagueSourceMapping + CanonicalLeague instead of legacy `league_mapping` table
    - _Requirements: 7.2_

  - [ ]* 5.3 Write property test for dual-mode resolution (Property 20)
    - **Property 20: Dual-mode resolution (transitional)**
    - canonical_league_id takes precedence when available; falls back to league_name when NULL
    - Test file: `tests/test_identity_audit.py`
    - **Validates: Requirements 7.2, 7.5**

- [x] 6. Phase 1 Checkpoint
  - Ensure all tests pass, ask the user if questions arise.
  - Verify: all existing leagues have CanonicalLeague + LeagueSourceMapping
  - Verify: matches.canonical_league_id backfilled for >99% of matches
  - Verify: sync_calendars.py reads leagues from DB
  - Verify: season_utils.py accepts season_type string
  - Verify: LeagueStatisticsService uses canonical model

### Phase 2: Canonical Teams (R9-R12)

- [x] 7. Create domain models and repository interfaces for canonical teams
  - [x] 7.1 Add team domain models to `src/domain/models/canonical_identity.py`
    - Add `CanonicalTeam`, `TeamSourceMapping`, `TeamAlias` frozen dataclasses
    - Fields per design: UUID id, slug, display_name, country, is_active for CanonicalTeam; source, external_id, season, provider_team_name, provider_team_name_normalized for TeamSourceMapping
    - _Requirements: 9.1, 9.2, 10.1, 11.1, 8.5_

  - [x] 7.2 Create `CanonicalTeamRepository` interface in `src/domain/repositories/canonical_team_repository.py`
    - Define abstract methods: get_by_id, get_by_slug, save, find_mapping, find_mapping_any_season, save_mapping, update_mapping_provider_name, find_alias_by_normalized, save_alias
    - _Requirements: 8.2, 8.3_

  - [x] 7.3 Implement `CanonicalTeamRepositoryImpl` in `src/infrastructure/database/canonical_team_repository.py`
    - PostgreSQL implementation using SQLAlchemy async
    - Create SQLAlchemy table models for `canonical_teams`, `team_source_mappings`, `team_aliases`
    - Include all indexes and unique constraints from design schema
    - _Requirements: 8.3_

- [x] 8. Implement TeamResolutionService
  - [x] 8.1 Implement `TeamResolutionService` in `src/domain/services/team_resolution_service.py`
    - Resolution strategy: (1) find mapping by (source, external_id) any season, (2) if found → use same canonical_team, create mapping for new season if needed, (3) if not found → create new CanonicalTeam + mapping
    - Naming drift detection: if provider_team_name changed → update mapping + create alias
    - Ambiguous team flagging: different external_id but same normalized name + country → flag for manual review, do NOT auto-merge
    - _Requirements: 9.3, 9.4, 10.3, 10.4, 10.5, 11.2_

  - [ ]* 8.2 Write property test for cross-season team resolution (Property 10)
    - **Property 10: Cross-season team resolution stability**
    - For any canonical team and two seasons, resolving same (source, external_id) yields same canonical_team_id and creates new mapping if needed
    - Test file: `tests/test_team_resolution_service.py`
    - **Validates: Requirements 9.3, 10.3, 10.5**

  - [ ]* 8.3 Write property test for unknown team creation (Property 11)
    - **Property 11: Unknown team creates new canonical entity**
    - (source, external_id) with no existing mapping creates new CanonicalTeam + TeamSourceMapping
    - Test file: `tests/test_team_resolution_service.py`
    - **Validates: Requirements 10.4**

  - [ ]* 8.4 Write property test for ambiguous team flagging (Property 12)
    - **Property 12: Ambiguous team flagging (no auto-merge)**
    - Different external_ids with same normalized name + country remain separate canonical teams
    - Test file: `tests/test_team_resolution_service.py`
    - **Validates: Requirements 9.4**

- [x] 9. Migrate existing team data to canonical model
  - [x] 9.1 Create database migration for team tables in `scripts/migrate_canonical_teams.py`
    - Create `canonical_teams`, `team_source_mappings`, `team_aliases` tables (DDL from design)
    - _Requirements: 12.1, 12.2_

  - [x] 9.2 Implement MigrationService (team portion) in `src/application/sync/migration_service.py`
    - Group `team_external_mappings` by `external_id` → create one CanonicalTeam per group
    - Create TeamSourceMapping for each (external_id, season) pair
    - Update `matches.home_team_id` and `matches.away_team_id` to point to canonical_teams.id UUIDs
    - Populate TeamAlias from distinct home_team/away_team values in matches that differ from display_name
    - Log unresolvable records and continue
    - _Requirements: 12.1, 12.2, 12.3, 12.5, 11.4_

  - [ ]* 9.3 Write property test for team migration grouping (Property 13)
    - **Property 13: Team migration grouping**
    - team_external_mappings sharing external_id across seasons produce exactly one CanonicalTeam and one TeamSourceMapping per (external_id, season)
    - Test file: `tests/test_migration_service.py`
    - **Validates: Requirements 12.1, 12.2, 12.3, 9.5**

- [x] 10. Wire team resolution into sync workflows
  - [x] 10.1 Update `sync_new_competition.py` to use `TeamResolutionService`
    - Resolve teams via canonical model instead of generating UUIDs directly
    - `matches.home_team_id` / `away_team_id` point to `canonical_teams.id`
    - _Requirements: 10.3, 10.4, 10.5_

  - [x] 10.2 Update `sync_calendars.py` to resolve teams via canonical model
    - Use `TeamResolutionService` when creating new matches during sync
    - Detect team naming drift during sync
    - _Requirements: 10.3, 11.2, 15.2_

  - [x] 10.3 Update `external_id_mapper.py` to delegate to `TeamResolutionService`
    - `get_or_create_team_mapping()` delegates to TeamResolutionService
    - _Requirements: 10.3_

  - [ ]* 10.4 Write property test for cross-season team query completeness (Property 14)
    - **Property 14: Cross-season team query completeness**
    - Querying matches by canonical_team.id returns matches from all seasons
    - Test file: `tests/test_cross_season_queries.py`
    - **Validates: Requirements 12.4**

- [x] 11. Phase 2 Checkpoint
  - Ensure all tests pass, ask the user if questions arise.
  - Verify: all teams with external_id have CanonicalTeam + TeamSourceMapping
  - Verify: matches.home_team_id / away_team_id point to canonical_teams.id for >99% of matches
  - Verify: sync_new_competition.py uses TeamResolutionService
  - Verify: xG calculation works cross-season without PASO 0D hack

### Phase 3: Match-Level Integrity + Workflow Migration (R7, R13)

- [x] 12. Enforce match-level integrity
  - [x] 12.1 Make `canonical_league_id` NOT NULL on matches table
    - Verify backfill is >99.9% complete before ALTER
    - Handle remaining unresolved matches (log and assign manually or skip)
    - Add pre-persist validation in sync: reject fixtures that cannot resolve to canonical league + two canonical teams
    - _Requirements: 13.1, 13.2, 13.3_

  - [ ]* 12.2 Write property test for post-migration match integrity (Property 15)
    - **Property 15: Post-migration match integrity**
    - Fixtures that cannot resolve to valid CanonicalLeague + two CanonicalTeams are rejected; all created matches have non-null canonical_league_id, home_team_id, away_team_id
    - Test file: `tests/test_match_integrity.py`
    - **Validates: Requirements 13.2, 13.3**

  - [ ]* 12.3 Write property test for match system invariants (Property 16)
    - **Property 16: Match system invariants**
    - NS matches have fecha within 7 days; all matches have match_external_mappings entry
    - Test file: `tests/test_match_integrity.py`
    - **Validates: Requirements 13.4, 13.5**

- [ ] 13. Migrate workflows from league_name to canonical_league_id
  - [x] 13.1 Update `workflow_con_odds_automaticas.py`
    - Filter by `canonical_league_id` instead of `league_name`
    - High-confidence query uses canonical model
    - _Requirements: 7.1_

  - [x] 13.2 Update `MatchRetriever` in `src/workflow/match_retriever.py`
    - Accept `canonical_league_ids: List[UUID]` instead of `synced_competitions: List[str]`
    - Support transitional dual-mode: canonical_league_ids takes precedence, fall back to league_name
    - _Requirements: 7.1, 7.5_

  - [x] 13.3 Update `performance_analyzer.py` in `src/backtest/`
    - Group picks by `canonical_league_id` / slug instead of `league_name`
    - _Requirements: 7.3_

  - [x] 13.4 Update `coverage_analyzer.py` in `src/backtest/`
    - Report coverage per CanonicalLeague instead of per `leagues.name`
    - _Requirements: 7.4_

  - [x] 13.5 Deprecate `league_mapping` table
    - Remove all reads from `league_mapping` in `LeagueStatisticsService` and other consumers
    - Add deprecation comment to table, do NOT drop yet
    - _Requirements: 4.5_

- [x] 14. Phase 3 Checkpoint
  - Ensure all tests pass, ask the user if questions arise.
  - Verify: canonical_league_id is NOT NULL on matches
  - Verify: workflow_con_odds_automaticas.py uses canonical_league_id
  - Verify: MatchRetriever filters by canonical_league_id
  - Verify: LeagueStatisticsService does not use league_mapping
  - Verify: sync rejects fixtures without canonical league/team resolution
  - Verify: `py cli.py predict --high-confidence` pipeline works correctly

### Phase 4: Audit and Continuous Reconciliation (R14, R15)

- [x] 15. Implement Identity Audit
  - [x] 15.1 Create `IdentityHealthReport`, `SeasonDriftEntry`, `AuditAnomaly` models in `src/domain/models/identity_audit.py`
    - Frozen dataclasses per design
    - _Requirements: 14.2_

  - [x] 15.2 Implement `IdentityAuditUseCase` in `src/application/identity_audit_use_case.py`
    - `generate_report()`: count canonical leagues/teams, mappings, matches with/without canonical refs, ghost matches, name mismatches
    - `detect_anomalies()`: season drift, fragmented teams, naming drift, orphan matches
    - `auto_fix()`: update league_name to canonical display_name, remap fragmented team_ids, remove ghost matches
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6_

  - [ ]* 15.3 Write property test for staleness detection (Property 17)
    - **Property 17: Staleness detection**
    - Active canonical leagues with all LeagueSourceMapping.last_reconciled_at older than 30 days (or NULL) are flagged as stale
    - Test file: `tests/test_identity_audit.py`
    - **Validates: Requirements 15.4**

  - [x] 15.4 Add CLI commands for identity audit
    - Add `audit --identity` command in `src/presentation/cli/audit_command.py`
    - Add `audit --identity --fix` command for auto-fix
    - Output format with ✅ ⚠️ ❌ status indicators per design
    - _Requirements: 14.1, 14.6, 14.7_

- [x] 16. Implement continuous reconciliation during sync
  - [x] 16.1 Add reconciliation logic to `sync_calendars.py`
    - Compare provider league name and season with stored LeagueSourceMapping and CanonicalLeague
    - Log discrepancies found
    - Update `last_reconciled_at` on LeagueSourceMapping after each successful sync
    - _Requirements: 15.1, 15.3_

  - [x] 16.2 Add team name drift detection to `sync_new_competition.py`
    - Compare provider team names with stored TeamSourceMappings
    - Create TeamAliases for name changes detected
    - _Requirements: 15.2_

  - [ ]* 16.3 Write property test for non-destructive reconciliation (Property 18)
    - **Property 18: Non-destructive reconciliation**
    - Set of canonical_leagues and canonical_teams records is identical before and after reconciliation (no deletions, no ID changes); only new mappings, aliases, and name/timestamp updates
    - Test file: `tests/test_reconciliation.py`
    - **Validates: Requirements 15.5**

- [x] 17. Final Checkpoint
  - Ensure all tests pass, ask the user if questions arise.
  - Verify: `py cli.py audit --identity` generates complete report
  - Verify: `py cli.py audit --identity --fix` corrects auto-fixable anomalies
  - Verify: sync detects and logs naming drift
  - Verify: last_reconciled_at updates on each sync
  - Verify: staleness detection works for leagues not reconciled in 30+ days
  - Verify: full production pipeline `py cli.py predict --high-confidence` works end-to-end

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation between phases
- Property tests validate universal correctness properties from the design document (20 total)
- Migration scripts (tasks 4.1, 4.2, 9.1, 9.2) are separated from code tasks due to data risk
- Phase order is strict: Phase 2 depends on Phase 1, Phase 3 depends on Phases 1+2, Phase 4 depends on all previous
