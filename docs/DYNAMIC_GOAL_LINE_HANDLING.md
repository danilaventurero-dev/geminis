# Dynamic Goal Line Handling

## Overview

The automated daily workflow system implements dynamic goal line handling to support multiple Over/Under markets (2.5, 3.5, 4.5 goals, etc.) for each match. This document explains how the system detects, processes, and stores data for different goal lines.

## Requirements

This implementation satisfies Requirements 9.1-9.4:

- **9.1**: Detect which goal lines are available for each match
- **9.2**: Process each goal line independently through the pipeline
- **9.3**: Store goal_line value with each prediction and bet record
- **9.4**: Adapt to available markets (different leagues/matches may have different goal lines)

## Architecture

### Data Flow

```
1. Scraper detects available goal lines
   ↓
2. OddsFetcher stores odds for each goal line
   ↓
3. MarginRemover processes each goal line
   ↓
4. PredictionEngine generates predictions for each goal line
   ↓
5. ValueDetector identifies value bets for each goal line
   ↓
6. Database stores records with goal_line identifier
```

### Key Components

#### 1. OddsData Model

```python
@dataclass
class OddsData:
    match_id: str
    goal_line: float        # ← Goal line identifier (2.5, 3.5, etc.)
    over_odds: float
    under_odds: float
    bookmaker: str
    odds_type: str
    fetched_at: datetime
```

The `goal_line` field uniquely identifies which Over/Under market the odds belong to.

#### 2. BetssonScraper

The scraper's `_extract_goal_lines()` method dynamically detects all available goal lines:

```python
def _extract_goal_lines(self, match_url: str) -> List[dict]:
    """
    Extract all available goal lines and odds from match page.
    
    Returns:
        List of dicts with goal_line, over_odds, under_odds
    """
    # Finds all goal line options on the page
    # Returns: [
    #   {'goal_line': 2.5, 'over_odds': 1.85, 'under_odds': 2.05},
    #   {'goal_line': 3.5, 'over_odds': 2.75, 'under_odds': 1.45},
    #   ...
    # ]
```

**Key Features:**
- Dynamically detects available goal lines (doesn't hardcode 2.5)
- Extracts odds for each goal line independently
- Returns a list of goal line data (one entry per line)

#### 3. OddsFetcher

Orchestrates odds fetching and storage:

```python
async def fetch_opening_odds(self, match_id: str, ...) -> List[OddsData]:
    """
    Fetch opening odds using scraping strategy.
    
    Returns:
        List of OddsData objects, one per goal line
    """
    # Scraper returns multiple goal lines
    odds_data = scraper.scrape_odds(...)
    
    # Store each goal line in database
    await self._store_odds(odds_data)
    
    return odds_data  # List with multiple goal lines
```

**Database Storage:**

```sql
INSERT INTO odds_data 
(match_id, goal_line, odds_type, over_odds, under_odds, ...)
VALUES 
(:match_id, :goal_line, :odds_type, :over_odds, :under_odds, ...)
ON CONFLICT (match_id, goal_line, odds_type)
DO UPDATE SET ...
```

The unique constraint `(match_id, goal_line, odds_type)` ensures each goal line is stored separately.

#### 4. WorkflowOrchestrator

Processes each goal line independently:

```python
async def _process_match(self, match: MatchInfo, summary: WorkflowSummary):
    """Process a single match through the pipeline."""
    
    # Fetch odds (returns list of goal lines)
    odds_data_list = await self.odds_fetcher.fetch_opening_odds(...)
    
    # Process each goal line independently
    for odds_data in odds_data_list:
        try:
            await self._process_goal_line(match, odds_data, summary)
        except Exception as e:
            # Error in one goal line doesn't affect others
            self.logger.error(f"Failed to process goal line {odds_data.goal_line}: {e}")
            continue
```

**Key Features:**
- Loops through all available goal lines
- Processes each goal line independently
- Errors in one goal line don't affect others (fail-safe)

#### 5. PredictionEngine

Generates predictions for each goal line:

```python
async def generate_prediction(self, match_id: UUID, ..., goal_line: float) -> Prediction:
    """Generate probability prediction for a specific goal line."""
    
    # Calculate expected goals
    xg_result = await self.xg_engine.calculate_expected_goals(...)
    lambda_total = xg_result.expected_home_goals + xg_result.expected_away_goals
    
    # Calculate probabilities using Poisson distribution
    prob_over, prob_under = self._calculate_poisson_over_under(lambda_total, goal_line)
    
    # Store prediction with goal_line identifier
    prediction = Prediction(
        match_id=str(match_id),
        goal_line=goal_line,  # ← Stored with prediction
        model_prob_over=prob_over,
        model_prob_under=prob_under,
        created_at=datetime.utcnow()
    )
    
    await self._store_prediction(prediction, ...)
    return prediction
```

**Poisson Calculation:**

For a given goal line (e.g., 2.5):
- P(under) = sum of P(k) for k = 0, 1, 2 goals
- P(over) = 1 - P(under)

Different goal lines produce different probabilities from the same expected goals.

#### 6. ValueDetector

Identifies value bets for each goal line:

```python
async def detect_value(self, match_id: UUID, ..., goal_line: float, ...) -> Optional[ValueBet]:
    """Identify value betting opportunities."""
    
    # Calculate edges for this specific goal line
    edge_over = self.calculate_edge(model_prob_over, implied_prob_over)
    edge_under = self.calculate_edge(model_prob_under, implied_prob_under)
    
    # Determine if there's value
    if edge_over >= self.edge_threshold:
        value_bet = ValueBet(
            match_id=str(match_id),
            goal_line=goal_line,  # ← Stored with bet
            bet_type='over',
            ...
        )
        await self._store_value_bet(value_bet, ...)
        return value_bet
```

## Database Schema

### odds_data Table

```sql
CREATE TABLE odds_data (
    odds_id SERIAL PRIMARY KEY,
    match_id VARCHAR(255) REFERENCES matches(match_id),
    goal_line DECIMAL(3,1) NOT NULL,
    odds_type VARCHAR(10) NOT NULL,
    over_odds DECIMAL(6,2) NOT NULL,
    under_odds DECIMAL(6,2) NOT NULL,
    bookmaker VARCHAR(100),
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(match_id, goal_line, odds_type)
);
```

### match_predictions Table

```sql
CREATE TABLE match_predictions (
    prediction_id SERIAL PRIMARY KEY,
    match_id VARCHAR(255) REFERENCES matches(match_id),
    goal_line DECIMAL(3,1) NOT NULL,
    model_prob_over DECIMAL(5,4) NOT NULL,
    model_prob_under DECIMAL(5,4) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(match_id, goal_line)
);
```

### value_bets Table

```sql
CREATE TABLE value_bets (
    bet_id SERIAL PRIMARY KEY,
    match_id VARCHAR(255) REFERENCES matches(match_id),
    goal_line DECIMAL(3,1) NOT NULL,
    bet_type VARCHAR(10) NOT NULL,
    model_prob DECIMAL(5,4) NOT NULL,
    market_odds DECIMAL(6,2) NOT NULL,
    implied_prob DECIMAL(5,4) NOT NULL,
    edge DECIMAL(5,4) NOT NULL,
    stake DECIMAL(10,2) NOT NULL,
    result VARCHAR(10),
    closing_odds DECIMAL(6,2),
    profit DECIMAL(10,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## Example Workflow

### Match: Barcelona vs Real Madrid

**Step 1: Scraper detects 3 goal lines**

```python
[
    {'goal_line': 2.5, 'over_odds': 1.85, 'under_odds': 2.05},
    {'goal_line': 3.5, 'over_odds': 2.75, 'under_odds': 1.45},
    {'goal_line': 4.5, 'over_odds': 4.50, 'under_odds': 1.20}
]
```

**Step 2: OddsFetcher stores 3 records**

```
odds_data table:
| match_id | goal_line | over_odds | under_odds |
|----------|-----------|-----------|------------|
| match_1  | 2.5       | 1.85      | 2.05       |
| match_1  | 3.5       | 2.75      | 1.45       |
| match_1  | 4.5       | 4.50      | 1.20       |
```

**Step 3: PredictionEngine generates 3 predictions**

Expected goals: Home 1.8, Away 1.5 (Total: 3.3)

```
match_predictions table:
| match_id | goal_line | model_prob_over | model_prob_under |
|----------|-----------|-----------------|------------------|
| match_1  | 2.5       | 0.6201          | 0.3799           |
| match_1  | 3.5       | 0.3528          | 0.6472           |
| match_1  | 4.5       | 0.1557          | 0.8443           |
```

**Step 4: ValueDetector identifies 1 value bet**

```
value_bets table:
| match_id | goal_line | bet_type | edge  | stake |
|----------|-----------|----------|-------|-------|
| match_1  | 3.5       | under    | 0.067 | 2     |
```

Only the 3.5 under bet has sufficient edge (6.7% > 5% threshold).

## Handling Different Leagues

### Champions League

- May have 2.5, 3.5, 4.5 goal lines available
- System detects all available lines
- Processes each independently

### La Liga

- Typically has 2.5 and 3.5 goal lines
- System adapts to available markets
- No hardcoded assumptions

### Lower Leagues

- May only have 2.5 goal line
- System processes whatever is available
- No errors if fewer lines exist

## Error Handling

### Missing Goal Lines

If a goal line fails to process:

```python
for odds_data in odds_data_list:
    try:
        await self._process_goal_line(match, odds_data, summary)
    except Exception as e:
        # Log error but continue with other goal lines
        self.logger.error(f"Failed to process goal line {odds_data.goal_line}: {e}")
        continue
```

**Result:** Other goal lines are still processed successfully.

### No Odds Available

If scraper finds no goal lines:

```python
if not odds_data_list:
    warning_msg = f"No odds available for {match.home_team} vs {match.away_team}"
    summary.warnings.append(warning_msg)
    return  # Skip this match
```

**Result:** Match is skipped, workflow continues with other matches.

## Testing

See `tests/test_dynamic_goal_lines.py` for comprehensive tests:

- ✓ OddsData stores goal_line value
- ✓ Prediction stores goal_line value
- ✓ ValueBet stores goal_line value
- ✓ Multiple goal lines detection
- ✓ Independent goal line processing
- ✓ Goal line uniqueness per match

## Benefits

1. **Flexibility**: Adapts to any goal line (2.5, 3.5, 4.5, etc.)
2. **Robustness**: Errors in one goal line don't affect others
3. **Scalability**: Easy to add new goal lines or markets
4. **Accuracy**: Each goal line has independent probabilities and edges
5. **Traceability**: All records include goal_line identifier for analysis

## Future Enhancements

1. **Asian Handicap**: Extend to support Asian Handicap markets (0.0, 0.5, 1.0, etc.)
2. **Both Teams to Score**: Add BTTS market with similar architecture
3. **Correct Score**: Support multiple correct score markets
4. **Dynamic Thresholds**: Different edge thresholds per goal line
5. **Market Correlation**: Analyze correlations between different goal lines

## Summary

The system implements comprehensive dynamic goal line handling:

✅ **Detection**: Scrapers dynamically detect all available goal lines  
✅ **Storage**: Database stores goal_line with each record  
✅ **Processing**: Each goal line processed independently through pipeline  
✅ **Adaptation**: System adapts to different markets per league/match  
✅ **Error Handling**: Failures in one goal line don't affect others  
✅ **Testing**: Comprehensive test coverage validates functionality  

The implementation satisfies all requirements (9.1-9.4) and provides a robust foundation for multi-market betting analysis.
