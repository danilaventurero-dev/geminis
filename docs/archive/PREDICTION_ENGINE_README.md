# Goals Prediction Engine - Implementation Summary

## Overview

The Goals Prediction Engine (Step 2 of the roadmap) calculates Expected Goals (xG) for future matches using historical team and league statistics. This system provides the foundation for match outcome simulation.

## Architecture

### Components Implemented

1. **Data Models** (`src/prediction_models.py`)
   - `TeamSeasonStatistics` - Season-long performance metrics (home/away separated)
   - `TeamRecentForm` - Last 5 matches performance
   - `LeagueAverages` - League-wide averages for normalization
   - `TeamRatings` - Attack and defense ratings
   - `ExpectedGoalsResult` - Prediction output
   - `MatchPredictionRequest` - Input request format

2. **Team Statistics Service** (`src/team_statistics_service.py`)
   - Calculates season statistics (home/away context)
   - Calculates recent form (last 5 matches)
   - Handles null xG values appropriately
   - Returns null for teams without history

3. **League Statistics Service** (`src/league_statistics_service.py`)
   - Calculates league-wide averages
   - Normalizes team performance by league context
   - Handles missing data gracefully

4. **Rating Calculator** (`src/rating_calculator.py`)
   - Pure functions for rating calculations
   - Attack Rating: `0.6 * season + 0.4 * recent`
   - Defense Rating: `0.6 * season + 0.4 * recent`
   - Weighted formulas: `0.7 * xG + 0.3 * goals`

5. **Expected Goals Calculator** (`src/expected_goals_calculator.py`)
   - Pure function for xG calculation
   - Home: `league_avg * home_attack * away_defense * 1.10`
   - Away: `league_avg * away_attack * home_defense`
   - Home advantage factor: 1.10

6. **Expected Goals Engine** (`src/expected_goals_engine.py`)
   - Orchestrates the complete calculation flow
   - Async batch processing for multiple matches
   - Error handling and logging
   - Performance metrics tracking

## CLI Commands

### Calculate Expected Goals for Single Match

```bash
# By match ID
python main.py calculate-xg --match-id <external_id>

# By team names
python main.py calculate-xg \
  --home-team "Team A" \
  --away-team "Team B" \
  --league-id <uuid> \
  --reference-date "2024-01-01 00:00:00"
```

### Batch Calculate Expected Goals

```bash
# Calculate for all matches with status NS (not started)
python main.py batch-calculate-xg \
  --league-id <uuid> \
  --status NS \
  --reference-date "2024-01-01 00:00:00"
```

## Key Features

### Reproducibility
- Uses `reference_date` to simulate historical knowledge
- Same inputs always produce same outputs
- Supports backtesting with historical dates

### Performance
- Target: < 50ms per match calculation
- Batch processing: 100 matches in < 5s
- Async/await for concurrent operations

### Null Handling
- Teams without history return null values
- Leagues without data return null averages
- Graceful degradation for missing xG data

### Formulas

**Attack Rating:**
```
weighted_season = (0.7 * avg_xg + 0.3 * avg_goals) / league_avg_xg
weighted_recent = (0.7 * last5_xg + 0.3 * last5_goals) / league_avg_xg
attack_rating = 0.6 * weighted_season + 0.4 * weighted_recent
```

**Defense Rating:**
```
weighted_season = (0.7 * avg_xga + 0.3 * avg_goals_conceded) / league_avg_xga
weighted_recent = (0.7 * last5_xga + 0.3 * last5_goals_conceded) / league_avg_xga
defense_rating = 0.6 * weighted_season + 0.4 * weighted_recent
```

**Expected Goals:**
```
expected_home_goals = league_avg_home_goals * home_attack * away_defense * 1.10
expected_away_goals = league_avg_away_goals * away_attack * home_defense
```

## Database Usage

The system uses the existing `matches` table from Step 1:
- No new tables created
- Queries filtered by `status='finished'`
- Indexes on `home_team`, `away_team`, `league_id`, `fecha`, `status`

## Testing

Unit tests created for:
- `tests/test_team_statistics_service.py` - Team statistics calculations
- `tests/test_rating_calculator.py` - Rating formulas
- `tests/test_expected_goals_calculator.py` - xG calculations

Run tests with:
```bash
pytest tests/test_team_statistics_service.py tests/test_rating_calculator.py tests/test_expected_goals_calculator.py -v
```

## Integration with Step 1

The prediction engine seamlessly integrates with the data collection system:
- Uses `DatabaseManager` from Step 1
- Queries `matches` table populated by sync orchestrator
- Leverages existing configuration and logging infrastructure

## Next Steps (Step 3)

The Expected Goals Engine provides the foundation for:
- Match outcome simulation (Monte Carlo)
- Probability distributions for scores
- Betting value calculations
- Portfolio optimization

## Files Created

### Core Implementation
- `src/prediction_models.py` - Data models
- `src/team_statistics_service.py` - Team statistics
- `src/league_statistics_service.py` - League statistics
- `src/rating_calculator.py` - Rating calculations
- `src/expected_goals_calculator.py` - xG calculations
- `src/expected_goals_engine.py` - Orchestrator

### CLI
- `main.py` - Added `calculate-xg` and `batch-calculate-xg` commands

### Tests
- `tests/test_team_statistics_service.py`
- `tests/test_rating_calculator.py`
- `tests/test_expected_goals_calculator.py`

### Documentation
- `PREDICTION_ENGINE_README.md` - This file
- `validate_implementation.py` - Import validation script

## Usage Example

```python
from src.expected_goals_engine import ExpectedGoalsEngine
from src.prediction_models import MatchPredictionRequest
from datetime import datetime
from uuid import UUID

# Initialize engine (with all services)
engine = ExpectedGoalsEngine(
    team_stats_service,
    league_stats_service,
    rating_calculator,
    xg_calculator
)

# Create request
request = MatchPredictionRequest(
    home_team="Manchester City",
    away_team="Liverpool",
    league_id=UUID("..."),
    reference_date=datetime(2024, 1, 1)
)

# Calculate
result = await engine.calculate_expected_goals(request)

print(f"Expected Home Goals: {result.expected_home_goals}")
print(f"Expected Away Goals: {result.expected_away_goals}")
```

## Status

✅ All tasks completed
✅ All modules syntactically validated
✅ CLI commands implemented
✅ Unit tests created
✅ Ready for integration testing with real data
