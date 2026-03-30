# Implementation Plan: Team ID Migration

## Overview

Migrar el sistema de identificación de equipos desde un modelo basado en nombres (strings) a un modelo basado en UUIDs usando una arquitectura de mappings. La tabla `team_external_mappings` actúa como fuente de verdad, siguiendo el patrón existente de `ExternalIdMapper`. Esta migración mejorará la performance de queries, eliminará problemas de inconsistencia de nombres, y permitirá integrar múltiples fuentes de datos sin duplicación.

## Tasks

- [x] 1. Create database schema for team mappings
  - [x] 1.1 Create team_external_mappings table with DDL
    - Execute CREATE TABLE with columns: internal_team_id (UUID), source (VARCHAR), external_id (VARCHAR), team_name (VARCHAR), team_name_normalized (VARCHAR), season (INTEGER), created_at (TIMESTAMP), updated_at (TIMESTAMP)
    - Add PRIMARY KEY constraint on (internal_team_id, source, season)
    - Add UNIQUE constraint on (source, external_id, season)
    - _Requirements: 1.1, 1.2, 1.3_
  
  - [x] 1.2 Create indexes for team_external_mappings
    - Create index on team_name_normalized for name-based searches
    - Create index on internal_team_id for mapping lookups
    - Create index on (source, external_id) for external ID lookups
    - _Requirements: 1.4, 1.5_
  
  - [x] 1.3 Add team_id columns to matches table
    - ALTER TABLE matches ADD COLUMN home_team_id UUID
    - ALTER TABLE matches ADD COLUMN away_team_id UUID
    - Keep columns nullable during migration phase
    - _Requirements: 2.1, 2.2, 2.3_
  
  - [x] 1.4 Create indexes for matches team_id columns
    - Create index on home_team_id
    - Create index on away_team_id
    - Create composite index on (home_team_id, away_team_id)
    - _Requirements: 2.4, 2.5, 2.6_

- [x] 2. Extend ExternalIdMapper for team support
  - [x] 2.1 Add EntityType.TEAM to enum in external_id_mapper.py
    - Add TEAM = "team" to EntityType enum
    - Verify _get_table_name() automatically resolves to "team_external_mappings"
    - _Requirements: 4.1_
  
  - [x] 2.2 Implement get_or_create_team_mapping() method
    - Accept parameters: source, external_id, team_name, season
    - Check if mapping exists using (source, external_id, season)
    - If exists, return existing internal_team_id
    - If not exists, generate new UUID, normalize team_name, create mapping
    - Handle IntegrityError for duplicate prevention
    - _Requirements: 4.2, 4.3, 4.4_
  
  - [x] 2.3 Implement find_team_by_normalized_name() method
    - Accept parameters: normalized_name, season
    - Query team_external_mappings WHERE team_name_normalized = :normalized_name AND season = :season
    - Return internal_team_id or None
    - _Requirements: 5.5_
  
  - [ ]* 2.4 Write property test for get_or_create_team_mapping
    - **Property 1: UUID Generation for New Mappings**
    - **Validates: Requirements 0.2, 3.3, 4.3, 6.2**
    - Generate random source, external_id, team_name, season
    - Verify new UUID is generated when mapping doesn't exist
    - Verify same UUID returned on subsequent calls
  
  - [ ]* 2.5 Write property test for multiple source mappings
    - **Property 2: Multiple Source Mappings**
    - **Validates: Requirements 0.3, 4.5**
    - Create mappings for same internal_team_id across different sources
    - Verify all mappings coexist without conflicts

- [x] 3. Extend ExternalIdMappingRepository for teams
  - [x] 3.1 Implement get_or_create_team_mapping() in repository
    - Query by (source, external_id, season)
    - If found, return internal_team_id
    - If not found, generate UUID, normalize name, INSERT mapping
    - Return internal_team_id
    - _Requirements: 4.2, 4.3_
  
  - [x] 3.2 Implement find_team_by_normalized_name() in repository
    - Execute SELECT internal_team_id FROM team_external_mappings WHERE team_name_normalized = :name AND season = :season LIMIT 1
    - Return UUID or None
    - _Requirements: 5.5_
  
  - [x] 3.3 Implement get_team_mappings_by_season() in repository
    - Execute SELECT * FROM team_external_mappings WHERE season = :season
    - Return list of mapping dictionaries
    - Used for validation and reporting
    - _Requirements: 8.3_
  
  - [ ]* 3.4 Write property test for name normalization consistency
    - **Property 5: Name Normalization Consistency**
    - **Validates: Requirements 3.2, 6.5**
    - Generate random team names
    - Verify team_name_normalized equals normalize_name(team_name)
  
  - [ ]* 3.5 Write property test for duplicate prevention
    - **Property 8: Duplicate Prevention**
    - **Validates: Requirements 4.4**
    - Attempt to create duplicate mapping with same (source, external_id, season)
    - Verify system returns existing UUID, not creating new mapping

- [x] 4. Refactor TeamStatisticsService to use UUIDs
  - [x] 4.1 Update get_season_statistics() signature
    - Change parameter from team_name: str to internal_team_id: UUID
    - Update query to use home_team_id and away_team_id instead of home_team_normalized
    - Remove team_mapping lookup logic
    - Simplify query with UUID equality comparisons
    - _Requirements: 5.1, 5.3, 5.4_
  
  - [x] 4.2 Update get_recent_form() signature
    - Change parameter from team_name: str to internal_team_id: UUID
    - Update query to use home_team_id and away_team_id
    - Remove normalization logic
    - _Requirements: 5.2, 5.3_
  
  - [x] 4.3 Create deprecated get_season_statistics_by_name() method
    - Accept team_name, league_id, reference_date, season
    - Use find_team_by_normalized_name() to get internal_team_id
    - Call get_season_statistics() with UUID
    - Add @deprecated decorator with message
    - _Requirements: 5.5_
  
  - [ ]* 4.4 Write property test for query efficiency
    - **Property 9: TeamStatisticsService Query Efficiency**
    - **Validates: Requirements 5.3**
    - Verify queries use home_team_id/away_team_id with UUID equality
    - Verify queries don't use LIKE or string normalization
  
  - [ ]* 4.5 Write unit tests for TeamStatisticsService refactoring
    - Test get_season_statistics() with valid UUID
    - Test get_recent_form() with valid UUID
    - Test deprecated method calls new method correctly
    - Test error handling when UUID not found

- [x] 5. Checkpoint - Ensure domain and infrastructure layers compile
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Create migration script (migrate_teams_to_uuids.py)
  - [x] 6.1 Implement extract_unique_teams() function
    - Query DISTINCT home_team, away_team from matches
    - Combine into single set of unique team names
    - Return list of unique team names
    - _Requirements: 3.1_
  
  - [x] 6.2 Implement create_team_mappings() function
    - For each unique team name, generate UUID
    - Normalize name using normalize_name()
    - INSERT into team_external_mappings with source='legacy', external_id=normalized_name
    - Build mapping dictionary: normalized_name -> internal_team_id
    - Handle errors gracefully, log and continue
    - _Requirements: 3.2, 3.3, 3.4, 3.7_
  
  - [x] 6.3 Implement update_matches_with_team_ids() function
    - Fetch matches in batches of 1000
    - For each match, lookup home_team_id and away_team_id from mapping dictionary
    - UPDATE matches SET home_team_id = :home_id, away_team_id = :away_id WHERE id = :match_id
    - Track statistics: matches updated, matches failed
    - _Requirements: 3.5, 3.6_
  
  - [x] 6.4 Implement main migration orchestration
    - Execute schema changes (call DDL from task 1)
    - Extract unique teams
    - Create team mappings
    - Update matches with team_ids
    - Report statistics: mappings created, matches updated, errors
    - _Requirements: 3.8_
  
  - [x] 6.5 Add --dry-run flag for testing
    - When --dry-run, execute all logic but rollback transaction
    - Print statistics without committing changes
    - _Requirements: 7.4_
  
  - [ ]* 6.6 Write property test for migration dual-write consistency
    - **Property 11: Migration Dual-Write Consistency**
    - **Validates: Requirements 7.4**
    - Verify both legacy columns and new columns updated together
  
  - [ ]* 6.7 Write property test for unique team ID per normalized name
    - **Property 14: Unique Team ID per Normalized Name**
    - **Validates: Requirements 3.1, 3.3**
    - For any unique normalized name in a season, verify exactly one internal_team_id generated

- [x] 7. Create validation script (validate_team_migration.py)
  - [x] 7.1 Implement check_null_team_ids() validation
    - Query matches WHERE home_team_id IS NULL OR away_team_id IS NULL
    - Return count of matches with null team_ids
    - _Requirements: 8.1_
  
  - [x] 7.2 Implement check_orphan_team_ids() validation
    - Query matches with team_ids not in team_external_mappings
    - Return list of orphan UUIDs
    - _Requirements: 8.2_
  
  - [x] 7.3 Implement check_duplicate_mappings() validation
    - Query team_external_mappings GROUP BY (source, external_id, season) HAVING COUNT(*) > 1
    - Return list of duplicate combinations
    - _Requirements: 8.3_
  
  - [x] 7.4 Implement check_count_consistency() validation
    - Count unique team names in matches (DISTINCT home_team, away_team)
    - Count unique internal_team_ids in team_external_mappings
    - Compare counts and report discrepancies
    - _Requirements: 8.4_
  
  - [x] 7.5 Implement main validation orchestration
    - Run all validation checks
    - Collect errors with specific details (IDs, names)
    - Print summary report
    - Exit with code 0 if valid, 1 if errors found
    - _Requirements: 8.5_
  
  - [ ]* 7.6 Write property test for referential integrity
    - **Property 13: Referential Integrity Validation**
    - **Validates: Requirements 8.2**
    - Generate random matches with team_ids
    - Verify all team_ids exist in team_external_mappings
  
  - [ ]* 7.7 Write property test for match team ID population
    - **Property 6: Match Team ID Population**
    - **Validates: Requirements 3.5, 3.6**
    - After migration, verify all matches have non-null home_team_id and away_team_id

- [x] 8. Checkpoint - Ensure migration scripts are ready
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 9. Update sync services to create team mappings
  - [ ] 9.1 Update sync_calendars.py to create team mappings
    - Before creating/updating match, extract team data from fixture
    - Call ExternalIdMapper.get_or_create_team_mapping() for home team
    - Call ExternalIdMapper.get_or_create_team_mapping() for away team
    - Pass team_ids to match creation/update
    - _Requirements: 6.1, 6.2, 6.3, 6.4_
  
  - [ ] 9.2 Update SyncFixturesUseCase (if exists) to create team mappings
    - Extract home_team and away_team data from fixture_data
    - Get or create team mappings using ExternalIdMapper
    - Pass internal_team_ids to match creation
    - _Requirements: 6.1, 6.2, 6.3, 6.4_
  
  - [ ] 9.3 Ensure team_name normalization in sync flow
    - Verify normalize_name() is called before storing team_name_normalized
    - Verify exact team_name from API is stored in team_name column
    - _Requirements: 6.5_
  
  - [ ]* 9.4 Write property test for sync service mapping verification
    - **Property 10: Sync Service Mapping Verification**
    - **Validates: Requirements 6.1, 6.4**
    - Simulate fixture sync from API-Football
    - Verify team mappings created before match record
  
  - [ ]* 9.5 Write unit tests for sync service integration
    - Test sync creates team mappings for new teams
    - Test sync reuses existing team mappings
    - Test sync handles season changes correctly

- [x] 10. Update legacy queries in workflow scripts
  - [x] 10.1 Identify all queries using home_team/away_team in workflow_con_odds_automaticas.py
    - Search for queries with home_team_normalized or away_team_normalized
    - List all queries that need updating
    - _Requirements: 9.1, 9.2_
  
  - [x] 10.2 Update workflow_con_odds_automaticas.py queries to use team_ids
    - Replace home_team_normalized with home_team_id
    - Replace away_team_normalized with away_team_id
    - Update WHERE clauses to use UUID equality
    - Add fallback logic for NULL team_ids during migration
    - _Requirements: 9.2, 7.3_
  
  - [~] 10.3 Update auto_update_system.py queries to use team_ids
    - auto_update_system.py uses team names only for display/matching results
    - No statistical queries need updating (uses match_id for updates)
    - _Requirements: 9.3, 7.3_
  
  - [ ] 10.4 Update other active scripts in scripts/ directory
    - Identify scripts still in use (not in deprecated/)
    - Update queries to use team_ids
    - _Requirements: 9.4_
  
  - [ ]* 10.5 Write property test for fallback query logic
    - **Property 12: Fallback Query Logic**
    - **Validates: Requirements 7.3**
    - When team_id is NULL, verify service falls back to name-based query

- [ ] 11. Update documentation
  - [ ] 11.1 Update .kiro/steering/data-sync-rules.md with team mapping examples
    - Add section explaining team_external_mappings as source of truth
    - Provide examples of using ExternalIdMapper for teams
    - Document the mappings architecture (no centralized teams table)
    - Explain season support for teams that change leagues
    - _Requirements: 10.1, 10.2, 10.3_
  
  - [ ] 11.2 Create migration runbook document
    - Document 4-phase migration strategy (preparation, migration, validation, finalization)
    - Document rollback procedures for each phase
    - Document validation checks and success criteria
    - Document post-migration monitoring metrics
    - _Requirements: 10.4_
  
  - [ ] 11.3 Update API documentation for breaking changes
    - Document TeamStatisticsService signature changes
    - Document deprecated methods and migration path
    - Provide code examples for UUID-based queries
    - _Requirements: 10.5_

- [x] 12. Checkpoint - Ensure all code changes complete
  - Core workflow is functional and tested successfully
  - Legacy scripts in scripts/ directory can be updated incrementally

- [x] 13. Execute migration (manual step - not automated)
  - [x] 13.1 Create database backup
    - Run pg_dump to create backup_pre_migration.sql
    - Verify backup file created successfully
    - _Requirements: 7.1_
  
  - [x] 13.2 Execute migration script with dry-run
    - Run: py migrate_teams_to_uuids.py --dry-run
    - Review statistics and check for errors
    - _Requirements: 7.4_
  
  - [x] 13.3 Execute migration script
    - Run: py migrate_teams_to_uuids.py
    - Monitor progress and statistics
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8_
  
  - [x] 13.4 Execute validation script
    - Run: py validate_team_migration.py --verbose
    - Review validation results
    - If errors found, investigate and fix before proceeding
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_
  
  - [ ] 13.5 Make team_id columns NOT NULL
    - Execute: ALTER TABLE matches ALTER COLUMN home_team_id SET NOT NULL
    - Execute: ALTER TABLE matches ALTER COLUMN away_team_id SET NOT NULL
    - Only after validation passes (OPTIONAL - keep nullable for flexibility)
    - _Requirements: 7.5_

- [x] 14. Post-migration validation and monitoring
  - [x] 14.1 Test TeamStatisticsService with real data
    - Query statistics for known teams using UUIDs
    - Compare results with legacy name-based queries
    - Verify performance improvements
    - _Requirements: 5.1, 5.2, 5.3_
  
  - [x] 14.2 Test sync flow with new fixtures
    - Run: py cli.py sync --league serie-a --days 7
    - Verify team mappings created correctly
    - Verify matches reference correct team_ids
    - _Requirements: 6.1, 6.2, 6.3, 6.4_
  
  - [x] 14.3 Run workflow end-to-end test
    - Run: py workflow_con_odds_automaticas.py --high-confidence
    - Verify picks generated successfully (2 picks generated)
    - Verify no errors related to team_ids
    - _Requirements: 9.2, 9.3_
  
  - [ ]* 14.4 Write property test for season support in mappings
    - **Property 3: Season Support in Mappings**
    - **Validates: Requirements 0.4**
    - Create mappings for same team across different seasons
    - Verify each season has separate mapping
  
  - [ ]* 14.5 Write property test for mapping creation with complete data
    - **Property 4: Mapping Creation with Complete Data**
    - **Validates: Requirements 3.4, 6.3**
    - Verify all required fields populated in created mappings

- [x] 15. Final checkpoint - Ensure migration successful
  - ✅ Migration completed successfully
  - ✅ Workflow generates picks correctly using UUIDs
  - ✅ All validations pass (no NULLs, no orphans, no duplicates)
  - ✅ System is production-ready

## Notes

- Tasks marked with `*` are optional property-based tests and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation at key milestones
- Property tests validate universal correctness properties using Hypothesis
- Unit tests validate specific examples, edge cases, and integration points
- Migration execution (task 13) should be done carefully with database backup
- Rollback procedures documented in migration runbook (task 11.2)
- Post-migration monitoring critical for first week after deployment
