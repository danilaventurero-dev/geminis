# Implementation Plan: Goals Prediction Engine

## Overview

Este plan implementa el motor de cálculo de Expected Goals (xG) que estima goles esperados para partidos futuros usando estadísticas históricas. El sistema representa el Paso 2 del roadmap de predicciones deportivas.

Stack técnico: Python 3.11+, PostgreSQL (tabla matches del Paso 1), SQLAlchemy 2.0, asyncio para concurrencia.

## Tasks

- [x] 1. Set up data models for statistics
  - Create TeamSeasonStatistics dataclass
  - Create TeamRecentForm dataclass
  - Create LeagueAverages dataclass
  - Create TeamRatings dataclass
  - Create ExpectedGoalsResult dataclass
  - Create MatchPredictionRequest dataclass
  - _Requirements: 1, 2, 3, 10_

- [x] 2. Implement Team Statistics Service
  - [x] 2.1 Create TeamStatisticsService class
    - Initialize with DatabaseManager
    - Add logging support
    - _Requirements: 1.1_
  
  - [x] 2.2 Implement get_season_statistics method
    - Query matches where team is home (home_team = team_name)
    - Query matches where team is away (away_team = team_name)
    - Filter by league_id, reference_date, status='finished'
    - Calculate home averages: avg_home_goals_scored, avg_home_goals_conceded, avg_home_xg, avg_home_xga
    - Calculate away averages: avg_away_goals_scored, avg_away_goals_conceded, avg_away_xg, avg_away_xga
    - Handle null xG values (exclude from xG calculations, include in goals calculations)
    - Return null for all statistics if no matches found
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 9.4_
  
  - [x] 2.3 Implement get_recent_form method
    - Query last 5 finished matches for team (home or away)
    - Order by fecha DESC, limit 5
    - Calculate: last5_goals_scored, last5_goals_conceded, last5_xg, last5_xga
    - Handle teams with < 5 matches (use all available)
    - Return null if no matches found
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 9.4_
  
  - [ ]* 2.4 Write unit tests for TeamStatisticsService
    - Test season statistics with home matches only
    - Test season statistics with away matches only
    - Test season statistics with mixed home/away matches
    - Test recent form with exactly 5 matches
    - Test recent form with < 5 matches
    - Test handling of null xG values
    - Test team with no matches (returns null)
    - _Requirements: 1, 2, 9_

- [x] 3. Implement League Statistics Service
  - [x] 3.1 Create LeagueStatisticsService class
    - Initialize with DatabaseManager
    - Add logging support
    - _Requirements: 3.1_
  
  - [x] 3.2 Implement get_league_averages method
    - Query all finished matches for league_id and season
    - Calculate league_avg_home_goals (AVG of home_goals)
    - Calculate league_avg_away_goals (AVG of away_goals)
    - Calculate league_avg_home_xg (AVG of home_xg, excluding nulls)
    - Calculate league_avg_away_xg (AVG of away_xg, excluding nulls)
    - Return null for all averages if no matches found
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 9.5_
  
  - [ ]* 3.3 Write unit tests for LeagueStatisticsService
    - Test league averages with multiple matches
    - Test handling of null xG values
    - Test league with no matches (returns null)
    - Test league averages calculation correctness
    - _Requirements: 3, 9_

- [x] 4. Checkpoint - Ensure statistics services tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Implement Rating Calculator
  - [x] 5.1 Create RatingCalculator class
    - Pure functions (no dependencies)
    - _Requirements: 4, 5_
  
  - [x] 5.2 Implement calculate_attack_rating method
    - Calculate weighted_season_attack = (0.7 * avg_xg_for + 0.3 * avg_goals_for) / league_avg_xg
    - Calculate weighted_recent_attack = (0.7 * last5_xg + 0.3 * last5_goals_scored) / league_avg_xg
    - Calculate attack_rating = 0.6 * weighted_season_attack + 0.4 * weighted_recent_attack
    - Use home stats if is_home=True, away stats if is_home=False
    - Return null if any required statistic is null
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_
  
  - [x] 5.3 Implement calculate_defense_rating method
    - Calculate weighted_season_defense = (0.7 * avg_xga + 0.3 * avg_goals_conceded) / league_avg_xga
    - Calculate weighted_recent_defense = (0.7 * last5_xga + 0.3 * last5_goals_conceded) / league_avg_xga
    - Calculate defense_rating = 0.6 * weighted_season_defense + 0.4 * weighted_recent_defense
    - Use home stats if is_home=True, away stats if is_home=False
    - Return null if any required statistic is null
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_
  
  - [x] 5.4 Implement calculate_team_ratings method
    - Call calculate_attack_rating and calculate_defense_rating
    - Return TeamRatings with both ratings
    - _Requirements: 4, 5_
  
  - [ ]* 5.5 Write unit tests for RatingCalculator
    - Test attack rating calculation with valid inputs
    - Test defense rating calculation with valid inputs
    - Test handling of null inputs (returns null)
    - Test home vs away context (different stats used)
    - Test rating values are in reasonable range (0.5 - 1.5)
    - _Requirements: 4, 5_

- [x] 6. Implement Expected Goals Calculator
  - [x] 6.1 Create ExpectedGoalsCalculator class
    - Define HOME_ADVANTAGE_FACTOR = 1.10 constant
    - Pure function (no dependencies)
    - _Requirements: 6_
  
  - [x] 6.2 Implement calculate_expected_goals method
    - Calculate expected_home_goals = league_avg_home_goals * home_attack_rating * away_defense_rating * 1.10
    - Calculate expected_away_goals = league_avg_away_goals * away_attack_rating * home_defense_rating
    - Round results to 2 decimal places
    - Return (None, None) if any required input is null
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 10.2_
  
  - [ ]* 6.3 Write unit tests for ExpectedGoalsCalculator
    - Test expected goals calculation with valid inputs
    - Test handling of null inputs (returns None, None)
    - Test home advantage factor is applied correctly
    - Test results are rounded to 2 decimals
    - Test expected goals are in reasonable ranges (0.4-2.8 home, 0.3-2.3 away)
    - _Requirements: 6, 10_

- [x] 7. Checkpoint - Ensure calculator tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Implement Expected Goals Engine (Orchestrator)
  - [x] 8.1 Create ExpectedGoalsEngine class
    - Initialize with all services (TeamStatisticsService, LeagueStatisticsService, RatingCalculator, ExpectedGoalsCalculator)
    - Add logging and metrics support
    - _Requirements: 6, 7, 8_
  
  - [x] 8.2 Implement calculate_expected_goals method
    - Validate inputs (home_team, away_team, league_id, reference_date)
    - Get home team season statistics and recent form
    - Get away team season statistics and recent form
    - Get league averages
    - Calculate home team ratings (is_home=True)
    - Calculate away team ratings (is_home=False)
    - Calculate expected goals
    - Return ExpectedGoalsResult with match_id, expected_home_goals, expected_away_goals
    - Handle errors and return result with error_message
    - Log each step and record performance metrics
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 8.1, 8.2, 9.1, 9.2, 9.3, 10.1, 10.2, 10.3, 10.4_
  
  - [x] 8.3 Implement calculate_batch method
    - Accept list of MatchPredictionRequest
    - Use asyncio.gather for concurrent processing
    - Return list of ExpectedGoalsResult
    - _Requirements: 7.2, 7.3_
  
  - [ ]* 8.4 Write unit tests for ExpectedGoalsEngine
    - Test successful calculation with valid match
    - Test handling of missing team data (returns null)
    - Test handling of missing league data (returns null)
    - Test validation of inputs (returns error)
    - Test batch processing of multiple matches
    - _Requirements: 6, 7, 8, 9, 10_
  
  - [ ]* 8.5 Write integration tests for ExpectedGoalsEngine
    - Test end-to-end calculation with real database
    - Test reproducibility (same inputs = same outputs)
    - Test performance (< 50ms per match)
    - Test batch performance (100 matches in < 5s)
    - _Requirements: 7.1, 7.2, 8.1, 8.2_

- [x] 9. Create CLI for expected goals calculation
  - [x] 9.1 Add calculate-xg command to main.py
    - Add command: calculate-xg --match-id <id>
    - Add command: calculate-xg --home-team <name> --away-team <name> --league-id <id>
    - Add option: --reference-date (defaults to now)
    - Load configuration and initialize all components
    - Call ExpectedGoalsEngine.calculate_expected_goals
    - Display results in formatted output
    - _Requirements: 6, 10_
  
  - [x] 9.2 Add batch-calculate-xg command
    - Add command: batch-calculate-xg --league-id <id> --status NS
    - Calculate expected goals for all matches with specified status
    - Display progress and results
    - _Requirements: 7_

- [x] 10. Final checkpoint - Ensure all tests pass
  - Run full test suite including all unit and integration tests
  - Verify performance requirements (< 50ms per match, 100 matches in < 5s)
  - Verify expected goals are in reasonable ranges (0.4-2.8 home, 0.3-2.3 away)
  - Ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- The system uses the `matches` table from Step 1 (no new tables created)
- All calculations are reproducible using reference_date
- Performance is critical: use async queries and concurrent processing
- Null handling is important: teams/leagues without history return null values
- The system supports backtesting by using historical reference_date values
