# Design Document: Automated Daily Workflow System

## Overview

The automated daily workflow system orchestrates the end-to-end process of identifying value betting opportunities in sports matches. The system operates as a scheduled pipeline that fetches odds data, generates predictions using an Expected Goals (xG) model, identifies positive edge opportunities, tracks results, and calculates performance metrics.

The system processes 1,512+ matches daily across 5 leagues (La Liga, Premier League, Bundesliga, Serie A, Champions League) and must handle dynamic goal lines (2.5, 3.5, etc.) since The Odds API does not provide Champions League Over/Under 2.5 data consistently.

### Key Design Principles

1. **Resilience**: Individual match failures should not halt the entire workflow
2. **Extensibility**: Support for multiple goal lines and future league additions
3. **Traceability**: Comprehensive logging for debugging and performance analysis
4. **Separation of Concerns**: Clear boundaries between odds fetching, prediction, and value detection
5. **Data Integrity**: Maintain referential integrity across matches, predictions, and bets

## Architecture

### System Components

The system follows a pipeline architecture with the following components:

```mermaid
graph TD
    A[Scheduler] --> B[Workflow Orchestrator]
    B --> C[Match Retriever]
    C --> D[Odds Fetcher]
    D --> E[Margin Remover]
    E --> F[Prediction Engine]
    F --> G[Value Detector]
    G --> H[Database]
    B --> I[Result Tracker]
    I --> H
    B --> J[Metrics Calculator]
    J --> H
    B --> K[Logger]
```

### Component Responsibilities

**Scheduler**
- Triggers the workflow once daily at a configured time
- Ensures only one workflow instance runs at a time
- Can be implemented using cron, systemd timers, or cloud scheduler

**Workflow Orchestrator**
- Coordinates the execution of all pipeline stages
- Manages error handling and retry logic
- Generates summary reports
- Tracks workflow state and progress

**Match Retriever**
- Queries the database for matches scheduled on the current date
- Filters matches by synced leagues (La Liga, Premier, Bundesliga, Serie A, Champions)
- Returns match metadata (match_id, home_team, away_team, competition, kickoff_time)

**Odds Fetcher**
- Retrieves opening odds from The Odds API
- Retrieves closing odds within 15 minutes of kickoff
- Handles multiple goal lines per match
- Implements fallback logic for missing data
- Stores odds data with match_id and goal_line

**Margin Remover**
- Calculates true implied probabilities from market odds
- Removes bookmaker margin using proportional method
- Applies to both opening and closing odds
- Stores margin-adjusted probabilities

**Prediction Engine**
- Wraps the existing ExpectedGoalsEngine
- Generates probability predictions for each goal line
- Uses the validated xG model (18% ROI on La Liga backtest)
- Stores predictions with match_id and goal_line

**Value Detector**
- Wraps the existing ValueBetDetector
- Calculates edge as (model_prob - implied_prob)
- Identifies bets with edge >= 5%
- Calculates stake using Kelly Criterion or fixed stake
- Stores value bets with all relevant metadata

**Result Tracker**
- Fetches final scores after match completion
- Determines outcome for each goal line (won/lost/void)
- Updates bet records with results
- Triggers metrics calculation

**Metrics Calculator**
- Calculates ROI: (total_profit / total_stake) * 100
- Calculates Yield: average profit per bet
- Calculates CLV: difference between opening and closing odds
- Calculates Calibration: alignment of predicted probabilities with outcomes
- Stores metrics with timestamps

**Logger**
- Centralized logging for all components
- Structured logging with severity levels
- Captures errors, warnings, and info messages
- Generates workflow summary reports

### Data Flow

1. **Morning Execution** (e.g., 9:00 AM daily)
   - Scheduler triggers Workflow Orchestrator
   - Match Retriever fetches today's matches
   - For each match:
     - Odds Fetcher retrieves opening odds for available goal lines
     - Margin Remover calculates implied probabilities
     - Prediction Engine generates model probabilities
     - Value Detector identifies positive edge opportunities
   - Logger generates summary report

2. **Pre-Match Execution** (15 minutes before each kickoff)
   - Odds Fetcher retrieves closing odds
   - Margin Remover processes closing odds
   - Database stores closing odds for CLV calculation

3. **Post-Match Execution** (after match completion)
   - Result Tracker fetches final scores
   - Result Tracker updates bet outcomes
   - Metrics Calculator computes performance metrics
   - Logger records results

### Odds Fetching Strategy

The system requires a flexible multi-source approach to handle odds fetching across all leagues and competitions:

**Multi-Source Strategy**

1. **Web Scraping (Primary Method)**
   - Scrape bookmaker websites (e.g., Betsson, Bet365, etc.)
   - Works for ALL leagues and competitions consistently
   - Extract: goal_line, over_odds, under_odds for each match
   - Advantages: 
     - Universal coverage (all leagues/competitions)
     - Direct access to same data bookmakers display
     - Can get multiple goal lines per match
   - Challenges: 
     - Fragile (website changes break scraper)
     - Requires maintenance
     - Potential legal/ToS concerns
     - Rate limiting / IP blocking risk
   - Mitigation:
     - Use rotating user agents
     - Add delays between requests (2-5 seconds)
     - Implement robust error handling
     - Cache results to minimize requests
     - Monitor for website structure changes

2. **Odds API (Optional Enhancement)**
   - Can be added later if a reliable API is found
   - Would serve as primary source if available
   - Scraping becomes fallback
   - Note: Most odds APIs have limitations (coverage, cost, rate limits)

3. **Manual Input (Fallback)**
   - If scraping fails for a match
   - Log missing odds for manual review
   - Provide simple interface to input odds manually
   - Track which matches need manual intervention
   - Essential for system reliability

**Implementation Priority**

**Phase 1 (MVP)**: 
- Implement web scraper for one bookmaker (e.g., Betsson)
- Manual input interface for failed scrapes
- This gets the system working for ALL leagues/competitions

**Phase 2 (Robustness)**:
- Add multiple scraping targets (Betsson, Bet365, etc.)
- Implement consensus mechanism (use median odds from multiple sources)
- Add automated alerts when scraper fails
- Improve scraper resilience

**Phase 3 (Optional API Integration)**:
- Evaluate available odds APIs
- Integrate API as primary source if suitable
- Keep scraping as fallback

**Goal Line Detection**
- Scraping: Parse HTML/JSON to identify all available goal lines (2.5, 3.5, 4.5, etc.)
- Extract dynamically - don't hardcode specific lines
- Store each goal line independently with match_id
- Handle cases where different matches have different available lines

**Scraping Architecture**

```python
class OddsScraper:
    """Base class for bookmaker scrapers."""
    
    def scrape_odds(self, match_id: str, home_team: str, 
                   away_team: str, match_date: datetime,
                   competition: str) -> List[OddsData]:
        """
        Scrape odds for a specific match.
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name
        
        Returns:
            List of OddsData objects, one per goal line
        """
        pass
    
    def _find_match_on_page(self, home_team: str, away_team: str,
                           competition: str) -> str:
        """Locate match on bookmaker website."""
        pass
    
    def _extract_goal_lines(self, match_url: str) -> List[GoalLineOdds]:
        """Extract all available goal lines and odds."""
        pass

class BetssonScraper(OddsScraper):
    """Scraper for Betsson website."""
    
    BASE_URL = "https://www.betsson.com"
    
    def scrape_odds(self, match_id: str, home_team: str,
                   away_team: str, match_date: datetime,
                   competition: str) -> List[OddsData]:
        # Implementation with Selenium or BeautifulSoup
        pass
```

**Scraping Best Practices**
- Use Selenium for JavaScript-heavy sites
- Use BeautifulSoup for static HTML
- Implement exponential backoff on failures
- Respect robots.txt
- Add User-Agent headers
- Log all scraping attempts for debugging
- Cache scraped data to avoid redundant requests
- Handle team name variations (e.g., "Atlético Madrid" vs "Atletico Madrid")
- Implement fuzzy matching for team names

## Components and Interfaces

### Workflow Orchestrator

```python
class WorkflowOrchestrator:
    def __init__(self, db_connection, logger, config):
        self.db = db_connection
        self.logger = logger
        self.config = config
        self.match_retriever = MatchRetriever(db_connection)
        self.odds_fetcher = OddsFetcher(config.api_key, logger)
        self.margin_remover = MarginRemover()
        self.prediction_engine = PredictionEngine(db_connection)
        self.value_detector = ValueDetector(config.edge_threshold)
        self.result_tracker = ResultTracker(db_connection, logger)
        self.metrics_calculator = MetricsCalculator(db_connection)
    
    def run_daily_workflow(self) -> WorkflowSummary:
        """Execute the complete daily workflow pipeline."""
        pass
    
    def run_closing_odds_collection(self, match_id: str) -> bool:
        """Collect closing odds for a specific match."""
        pass
    
    def run_result_tracking(self, match_id: str) -> bool:
        """Track results and calculate metrics for a completed match."""
        pass
```

### Odds Fetcher

```python
class OddsFetcher:
    def __init__(self, logger: Logger, config: dict):
        self.logger = logger
        self.config = config
        self.scrapers = {
            'betsson': BetssonScraper(logger),
            # Future: 'bet365': Bet365Scraper(logger),
        }
        self.primary_scraper = config.get('primary_scraper', 'betsson')
    
    def fetch_opening_odds(self, match_id: str, home_team: str, 
                          away_team: str, match_date: datetime,
                          competition: str) -> List[OddsData]:
        """
        Fetch opening odds using scraping strategy.
        
        Strategy:
        1. Try primary scraper (e.g., Betsson)
        2. If fails, try fallback scrapers (if configured)
        3. If all fail, return empty list and log for manual input
        
        Args:
            match_id: Internal match identifier
            home_team: Home team name
            away_team: Away team name
            match_date: Match kickoff time
            competition: League/competition name (e.g., "La Liga", "Champions League")
        
        Returns:
            List of OddsData objects, one per goal line
        """
        # Try primary scraper
        try:
            scraper = self.scrapers[self.primary_scraper]
            odds_data = scraper.scrape_odds(match_id, home_team, away_team, 
                                           match_date, competition)
            if odds_data:
                self.logger.info(f"Fetched odds from {self.primary_scraper} for match {match_id}")
                return odds_data
        except Exception as e:
            self.logger.warning(f"Primary scraper failed for match {match_id}: {e}")
        
        # Try fallback scrapers
        for scraper_name, scraper in self.scrapers.items():
            if scraper_name == self.primary_scraper:
                continue  # Already tried
            
            try:
                odds_data = scraper.scrape_odds(match_id, home_team, away_team,
                                               match_date, competition)
                if odds_data:
                    self.logger.info(f"Fetched odds from fallback {scraper_name} for match {match_id}")
                    return odds_data
            except Exception as e:
                self.logger.warning(f"Fallback scraper {scraper_name} failed for match {match_id}: {e}")
        
        # All scrapers failed
        self.logger.error(f"No odds available for match {match_id} ({home_team} vs {away_team}) - manual input required")
        return []
    
    def fetch_closing_odds(self, match_id: str, home_team: str,
                          away_team: str, match_date: datetime,
                          competition: str) -> List[OddsData]:
        """
        Fetch closing odds within 15 minutes of kickoff.
        Uses same scraping strategy as opening odds.
        """
        return self.fetch_opening_odds(match_id, home_team, away_team, 
                                      match_date, competition)
    
    def fetch_consensus_odds(self, match_id: str, home_team: str,
                            away_team: str, match_date: datetime,
                            competition: str) -> List[OddsData]:
        """
        Fetch odds from multiple scrapers and calculate consensus (median).
        Optional enhancement for Phase 2.
        """
        all_odds = []
        
        for scraper_name, scraper in self.scrapers.items():
            try:
                odds_data = scraper.scrape_odds(match_id, home_team, away_team,
                                               match_date, competition)
                if odds_data:
                    all_odds.append((scraper_name, odds_data))
            except Exception as e:
                self.logger.warning(f"Scraper {scraper_name} failed: {e}")
        
        if not all_odds:
            return []
        
        # Calculate consensus (median odds per goal line)
        return self._calculate_consensus(all_odds)
    
    def _calculate_consensus(self, all_odds: List[Tuple[str, List[OddsData]]]) -> List[OddsData]:
        """Calculate median odds from multiple sources."""
        # Group by goal line, calculate median
        pass
```

### Margin Remover

```python
class MarginRemover:
    def remove_margin(self, over_odds: float, under_odds: float) -> Tuple[float, float]:
        """
        Remove bookmaker margin using proportional method.
        
        Args:
            over_odds: Decimal odds for over
            under_odds: Decimal odds for under
        
        Returns:
            Tuple of (over_prob, under_prob) with margin removed
        """
        pass
    
    def _calculate_margin(self, over_odds: float, under_odds: float) -> float:
        """Calculate the bookmaker margin percentage."""
        pass
```

### Prediction Engine

```python
class PredictionEngine:
    def __init__(self, db_connection):
        self.db = db_connection
        self.xg_engine = ExpectedGoalsEngine(db_connection)
    
    def generate_prediction(self, match_id: str, goal_line: float) -> Prediction:
        """
        Generate probability prediction for a specific goal line.
        
        Args:
            match_id: Unique match identifier
            goal_line: Goal threshold (e.g., 2.5, 3.5)
        
        Returns:
            Prediction object with model_prob for over/under
        """
        pass
    
    def generate_predictions_all_lines(self, match_id: str, 
                                      goal_lines: List[float]) -> List[Prediction]:
        """Generate predictions for all available goal lines."""
        pass
```

### Value Detector

```python
class ValueDetector:
    def __init__(self, edge_threshold: float = 0.05):
        self.edge_threshold = edge_threshold
        self.value_bet_detector = ValueBetDetector()
    
    def detect_value(self, match_id: str, goal_line: float,
                    model_prob: float, implied_prob: float,
                    market_odds: float) -> Optional[ValueBet]:
        """
        Identify value betting opportunities.
        
        Args:
            match_id: Unique match identifier
            goal_line: Goal threshold
            model_prob: Model's probability estimate
            implied_prob: Market implied probability (margin-adjusted)
            market_odds: Opening odds
        
        Returns:
            ValueBet object if edge >= threshold, None otherwise
        """
        pass
    
    def calculate_edge(self, model_prob: float, implied_prob: float) -> float:
        """Calculate edge as difference between probabilities."""
        pass
    
    def calculate_stake(self, edge: float, odds: float, bankroll: float) -> float:
        """Calculate stake using Kelly Criterion or fixed percentage."""
        pass
```

### Result Tracker

```python
class ResultTracker:
    def __init__(self, db_connection, logger: Logger):
        self.db = db_connection
        self.logger = logger
    
    def fetch_result(self, match_id: str) -> MatchResult:
        """Fetch final score from data source."""
        pass
    
    def determine_outcome(self, goals_scored: int, goal_line: float,
                         bet_type: str) -> str:
        """
        Determine bet outcome (won/lost/void).
        
        Args:
            goals_scored: Total goals in match
            goal_line: Goal threshold
            bet_type: 'over' or 'under'
        
        Returns:
            'won', 'lost', or 'void'
        """
        pass
    
    def update_bet_results(self, match_id: str, goals_scored: int) -> int:
        """Update all bets for a match with results. Returns count updated."""
        pass
```

### Metrics Calculator

```python
class MetricsCalculator:
    def __init__(self, db_connection):
        self.db = db_connection
    
    def calculate_roi(self, start_date: Optional[date] = None,
                     end_date: Optional[date] = None) -> float:
        """Calculate ROI across all completed bets in date range."""
        pass
    
    def calculate_yield(self, start_date: Optional[date] = None,
                       end_date: Optional[date] = None) -> float:
        """Calculate average profit per bet."""
        pass
    
    def calculate_clv(self, bet_id: str) -> float:
        """Calculate CLV for a specific bet."""
        pass
    
    def calculate_calibration(self, start_date: Optional[date] = None,
                            end_date: Optional[date] = None) -> float:
        """Calculate calibration score across all bets."""
        pass
    
    def generate_metrics_report(self) -> MetricsReport:
        """Generate comprehensive performance metrics report."""
        pass
```

## Data Models

### Database Schema

**matches table** (existing)
```sql
CREATE TABLE matches (
    match_id VARCHAR(255) PRIMARY KEY,
    home_team VARCHAR(255) NOT NULL,
    away_team VARCHAR(255) NOT NULL,
    competition VARCHAR(100) NOT NULL,
    kickoff_time TIMESTAMP NOT NULL,
    home_score INTEGER,
    away_score INTEGER,
    status VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**match_predictions table** (existing)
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

**value_bets table** (existing)
```sql
CREATE TABLE value_bets (
    bet_id SERIAL PRIMARY KEY,
    match_id VARCHAR(255) REFERENCES matches(match_id),
    goal_line DECIMAL(3,1) NOT NULL,
    bet_type VARCHAR(10) NOT NULL, -- 'over' or 'under'
    model_prob DECIMAL(5,4) NOT NULL,
    market_odds DECIMAL(6,2) NOT NULL,
    implied_prob DECIMAL(5,4) NOT NULL,
    edge DECIMAL(5,4) NOT NULL,
    stake DECIMAL(10,2) NOT NULL,
    result VARCHAR(10), -- 'won', 'lost', 'void', NULL
    closing_odds DECIMAL(6,2),
    profit DECIMAL(10,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**odds_data table** (new)
```sql
CREATE TABLE odds_data (
    odds_id SERIAL PRIMARY KEY,
    match_id VARCHAR(255) REFERENCES matches(match_id),
    goal_line DECIMAL(3,1) NOT NULL,
    odds_type VARCHAR(10) NOT NULL, -- 'opening' or 'closing'
    over_odds DECIMAL(6,2) NOT NULL,
    under_odds DECIMAL(6,2) NOT NULL,
    bookmaker VARCHAR(100),
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(match_id, goal_line, odds_type)
);
```

**performance_metrics table** (new)
```sql
CREATE TABLE performance_metrics (
    metric_id SERIAL PRIMARY KEY,
    metric_date DATE NOT NULL,
    total_bets INTEGER NOT NULL,
    total_stake DECIMAL(10,2) NOT NULL,
    total_profit DECIMAL(10,2) NOT NULL,
    roi DECIMAL(6,2) NOT NULL,
    yield DECIMAL(6,2) NOT NULL,
    avg_clv DECIMAL(6,2),
    calibration_score DECIMAL(5,4),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**workflow_logs table** (new)
```sql
CREATE TABLE workflow_logs (
    log_id SERIAL PRIMARY KEY,
    workflow_date DATE NOT NULL,
    stage VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL, -- 'success', 'failure', 'partial'
    matches_processed INTEGER,
    bets_identified INTEGER,
    error_count INTEGER,
    message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Data Transfer Objects

**OddsData**
```python
@dataclass
class OddsData:
    match_id: str
    goal_line: float
    over_odds: float
    under_odds: float
    bookmaker: str
    odds_type: str  # 'opening' or 'closing'
    fetched_at: datetime
```

**Prediction**
```python
@dataclass
class Prediction:
    match_id: str
    goal_line: float
    model_prob_over: float
    model_prob_under: float
    created_at: datetime
```

**ValueBet**
```python
@dataclass
class ValueBet:
    match_id: str
    goal_line: float
    bet_type: str  # 'over' or 'under'
    model_prob: float
    market_odds: float
    implied_prob: float
    edge: float
    stake: float
```

**MatchResult**
```python
@dataclass
class MatchResult:
    match_id: str
    home_score: int
    away_score: int
    total_goals: int
```

**WorkflowSummary**
```python
@dataclass
class WorkflowSummary:
    workflow_date: date
    matches_retrieved: int
    matches_processed: int
    odds_fetched: int
    predictions_generated: int
    value_bets_identified: int
    errors: List[str]
    warnings: List[str]
```

**MetricsReport**
```python
@dataclass
class MetricsReport:
    report_date: date
    total_bets: int
    completed_bets: int
    total_stake: float
    total_profit: float
    roi: float
    yield_: float
    avg_clv: float
    calibration_score: float
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Match Retrieval Completeness

*For any* given date and set of synced leagues (La Liga, Premier League, Bundesliga, Serie A, Champions League), the Match Retriever should return all matches scheduled for that date from those leagues, with no duplicates or omissions.

**Validates: Requirements 1.2**

### Property 2: Pipeline Processing Completeness

*For any* set of matches retrieved by the workflow, all matches should be processed through the complete pipeline (odds fetching, margin removal, prediction generation, value detection), and for any match with multiple goal lines, each goal line should be processed independently.

**Validates: Requirements 1.3, 6.2, 9.2**

### Property 3: Odds Fetching Completeness

*For any* match with available goal lines, the Odds Fetcher should retrieve odds for all available goal lines and store each with the correct match_id and goal_line identifier.

**Validates: Requirements 2.1, 2.2, 2.3, 2.5**

### Property 4: Margin Removal Validity

*For any* pair of over/under odds, the Margin Remover should produce margin-adjusted probabilities that sum to 1.0 (within floating-point precision), and both probabilities should be in the range (0, 1).

**Validates: Requirements 4.1, 4.2, 4.3, 4.4**

### Property 5: Edge Calculation Correctness

*For any* model probability and margin-adjusted implied probability, the calculated edge should equal (model_prob - implied_prob), and the calculation should be consistent across all bet types.

**Validates: Requirements 5.1, 5.2**

### Property 6: Value Bet Classification

*For any* calculated edge value, a bet should be classified as a value bet if and only if edge >= 0.05 (5%), and non-value bets should not be stored in the value_bets table.

**Validates: Requirements 5.3**

### Property 7: Bet Data Completeness

*For any* value bet stored in the database, the record should contain all required fields: match_id, goal_line, bet_type, model_prob, market_odds, implied_prob, edge, and stake, with no null values for these fields.

**Validates: Requirements 5.4, 11.1**

### Property 8: Prediction Generation Completeness

*For any* match scheduled for analysis and any available goal line, the Prediction Engine should generate a prediction containing model_prob_over and model_prob_under that sum to 1.0 (within floating-point precision).

**Validates: Requirements 6.1, 6.3**

### Property 9: Closing Odds Retrieval Completeness

*For any* match with tracked goal lines, closing odds should be retrieved for all goal lines that had opening odds, and stored with the correct match_id, goal_line, and odds_type='closing'.

**Validates: Requirements 3.1, 3.2**

### Property 10: Outcome Determination Correctness

*For any* match result (total goals scored), goal line, and bet type (over/under), the determined outcome should be:
- 'won' if (bet_type='over' AND goals > goal_line) OR (bet_type='under' AND goals < goal_line)
- 'lost' if (bet_type='over' AND goals < goal_line) OR (bet_type='under' AND goals > goal_line)
- 'void' if goals = goal_line

**Validates: Requirements 7.2, 7.4**

### Property 11: Result Update Completeness

*For any* completed match with associated bets, all bets for that match should have their result field updated from NULL to a valid outcome ('won', 'lost', or 'void').

**Validates: Requirements 7.1, 7.3**

### Property 12: ROI Calculation Correctness

*For any* set of completed bets, the calculated ROI should equal ((sum of profits) / (sum of stakes)) * 100, where profit for each bet is calculated as (stake * odds - stake) for won bets, (-stake) for lost bets, and 0 for void bets.

**Validates: Requirements 8.1**

### Property 13: Yield Calculation Correctness

*For any* set of completed bets, the calculated yield should equal (sum of profits) / (number of bets), representing the average profit per bet.

**Validates: Requirements 8.2**

### Property 14: CLV Calculation Correctness

*For any* bet with both opening odds and closing odds, the calculated CLV should equal (closing_odds - opening_odds) / opening_odds, representing the percentage change in odds.

**Validates: Requirements 8.3**

### Property 15: Calibration Calculation Correctness

*For any* set of predictions with actual outcomes, the calibration score should measure the alignment between predicted probabilities and actual outcome frequencies, with a perfect calibration score indicating predicted probabilities match observed frequencies.

**Validates: Requirements 8.4**

### Property 16: Goal Line Detection Completeness

*For any* match processed by the workflow, the system should detect and store all goal lines available in the odds API response, with each goal line value correctly extracted and associated with the match.

**Validates: Requirements 9.1, 9.3**

### Property 17: Unique Identifier Assignment

*For any* bet record created in the database, the record should be assigned a unique bet_id and a created_at timestamp, and no two bet records should share the same bet_id.

**Validates: Requirements 11.4**

## Error Handling

The system implements comprehensive error handling to ensure resilience and observability:

### Error Handling Strategy

**Fail-Fast vs. Fail-Safe**
- Individual match failures: Fail-safe (log and continue)
- Critical system failures: Fail-fast (halt workflow and alert)
- Database connection failures: Retry with exponential backoff

**Error Categories**

1. **Transient Errors** (retry with backoff)
   - Network timeouts when fetching odds
   - Temporary database connection failures
   - API rate limiting

2. **Data Errors** (log and skip)
   - Missing odds for specific goal lines
   - Invalid match data
   - Prediction generation failures for individual matches

3. **Critical Errors** (halt and alert)
   - Database schema corruption
   - Authentication failures with external APIs
   - Configuration errors

### Error Handling by Component

**Odds Fetcher**
```python
try:
    odds_data = fetch_opening_odds(match_id, sport, home_team, away_team)
except APIRateLimitError as e:
    logger.warning(f"Rate limit hit for match {match_id}, retrying in {e.retry_after}s")
    time.sleep(e.retry_after)
    odds_data = fetch_opening_odds(match_id, sport, home_team, away_team)
except APIConnectionError as e:
    logger.error(f"Failed to fetch odds for match {match_id}: {e}")
    return None  # Continue processing other matches
except APIAuthenticationError as e:
    logger.critical(f"API authentication failed: {e}")
    raise  # Halt workflow
```

**Prediction Engine**
```python
try:
    prediction = generate_prediction(match_id, goal_line)
except ModelNotFoundError as e:
    logger.critical(f"xG model not found: {e}")
    raise  # Halt workflow
except PredictionError as e:
    logger.error(f"Failed to generate prediction for match {match_id}, goal_line {goal_line}: {e}")
    return None  # Continue processing other matches
```

**Database Operations**
```python
def execute_with_retry(operation, max_retries=3):
    for attempt in range(max_retries):
        try:
            return operation()
        except DatabaseConnectionError as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt  # Exponential backoff
                logger.warning(f"Database connection failed, retrying in {wait_time}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait_time)
            else:
                logger.critical(f"Database connection failed after {max_retries} attempts: {e}")
                raise
```

**Workflow Orchestrator**
```python
def run_daily_workflow(self) -> WorkflowSummary:
    summary = WorkflowSummary(workflow_date=date.today())
    
    try:
        matches = self.match_retriever.get_todays_matches()
        summary.matches_retrieved = len(matches)
        
        for match in matches:
            try:
                # Process match through pipeline
                self._process_match(match)
                summary.matches_processed += 1
            except Exception as e:
                summary.errors.append(f"Match {match.match_id}: {str(e)}")
                logger.error(f"Failed to process match {match.match_id}: {e}", exc_info=True)
                continue  # Continue with next match
        
        self._log_workflow_summary(summary)
        return summary
        
    except CriticalError as e:
        logger.critical(f"Critical error in workflow: {e}", exc_info=True)
        self._send_alert(f"Workflow failed: {e}")
        raise
```

### Logging Strategy

**Log Levels**
- **DEBUG**: Detailed information for debugging (e.g., API request/response details)
- **INFO**: General workflow progress (e.g., "Processing match X", "Identified Y value bets")
- **WARNING**: Recoverable issues (e.g., missing odds for a goal line, rate limiting)
- **ERROR**: Failed operations that don't halt workflow (e.g., prediction failure for one match)
- **CRITICAL**: System failures that halt workflow (e.g., database unavailable, authentication failure)

**Structured Logging Format**
```json
{
  "timestamp": "2024-01-15T09:30:45Z",
  "level": "ERROR",
  "component": "OddsFetcher",
  "match_id": "match_12345",
  "goal_line": 2.5,
  "message": "Failed to fetch odds: Connection timeout",
  "error_type": "APIConnectionError",
  "retry_count": 2
}
```

**Workflow Summary Report**
```
Daily Workflow Summary - 2024-01-15
=====================================
Matches Retrieved: 47
Matches Processed: 45
Odds Fetched: 43
Predictions Generated: 43
Value Bets Identified: 12

Errors (2):
- Match match_12345: Failed to fetch odds after 3 retries
- Match match_67890: Prediction generation failed: Invalid team data

Warnings (3):
- Match match_11111: No Over/Under 3.5 odds available
- Match match_22222: Rate limit hit, retried successfully
- Match match_33333: Closing odds unavailable

Execution Time: 4m 32s
Status: Partial Success
```

### Alerting

**Alert Triggers**
- Critical errors that halt workflow
- Database connection failures after all retries
- API authentication failures
- Workflow execution time exceeds threshold (e.g., > 30 minutes)
- Zero value bets identified for multiple consecutive days (potential model issue)

**Alert Channels**
- Email notifications for critical errors
- Slack/Discord webhooks for workflow summaries
- Log aggregation system (e.g., CloudWatch, Datadog) for monitoring

## Testing Strategy

The testing strategy employs a dual approach combining unit tests for specific scenarios and property-based tests for comprehensive coverage.

### Testing Approach

**Unit Tests**: Focus on specific examples, edge cases, and integration points
- Verify concrete scenarios with known inputs and outputs
- Test error handling paths
- Validate integration between components
- Test database schema and constraints

**Property-Based Tests**: Verify universal properties across randomized inputs
- Generate random matches, odds, predictions, and results
- Verify properties hold for all generated inputs
- Run minimum 100 iterations per property test
- Each test references its corresponding design property

### Property-Based Testing Framework

**Language**: Python
**Library**: Hypothesis (https://hypothesis.readthedocs.io/)

**Configuration**:
```python
from hypothesis import given, settings, strategies as st

@settings(max_examples=100)  # Minimum 100 iterations
@given(
    model_prob=st.floats(min_value=0.0, max_value=1.0),
    implied_prob=st.floats(min_value=0.0, max_value=1.0)
)
def test_edge_calculation_correctness(model_prob, implied_prob):
    """
    Feature: automated-daily-workflow, Property 5: Edge Calculation Correctness
    For any model probability and margin-adjusted implied probability,
    the calculated edge should equal (model_prob - implied_prob).
    """
    value_detector = ValueDetector()
    edge = value_detector.calculate_edge(model_prob, implied_prob)
    assert abs(edge - (model_prob - implied_prob)) < 1e-9
```

### Test Coverage by Component

**Workflow Orchestrator**
- Unit Tests:
  - Test workflow executes all stages in correct order
  - Test workflow summary report generation
  - Test error handling when individual matches fail
  - Test critical error handling halts workflow
- Property Tests:
  - Property 2: Pipeline processing completeness

**Match Retriever**
- Unit Tests:
  - Test retrieval for specific date with known matches
  - Test filtering by synced leagues
  - Test empty result when no matches scheduled
- Property Tests:
  - Property 1: Match retrieval completeness

**Odds Fetcher**
- Unit Tests:
  - Test API request formatting
  - Test response parsing for different goal lines
  - Test error handling for API failures
  - Test closing odds timing (within 15 minutes of kickoff)
- Property Tests:
  - Property 3: Odds fetching completeness
  - Property 9: Closing odds retrieval completeness

**Margin Remover**
- Unit Tests:
  - Test margin removal with known odds pairs
  - Test edge case: odds with zero margin
  - Test edge case: odds with very high margin
- Property Tests:
  - Property 4: Margin removal validity

**Prediction Engine**
- Unit Tests:
  - Test prediction generation for known match
  - Test integration with xG model
  - Test error handling when model unavailable
- Property Tests:
  - Property 8: Prediction generation completeness

**Value Detector**
- Unit Tests:
  - Test edge calculation with known values
  - Test value bet classification at threshold boundary (edge = 5%)
  - Test stake calculation with Kelly Criterion
- Property Tests:
  - Property 5: Edge calculation correctness
  - Property 6: Value bet classification
  - Property 7: Bet data completeness

**Result Tracker**
- Unit Tests:
  - Test outcome determination for specific goal counts
  - Test void outcome when goals equal goal line
  - Test result update for match with multiple bets
- Property Tests:
  - Property 10: Outcome determination correctness
  - Property 11: Result update completeness

**Metrics Calculator**
- Unit Tests:
  - Test ROI calculation with known bet results
  - Test yield calculation with mixed outcomes
  - Test CLV calculation with known odds pairs
  - Test calibration with known prediction/outcome pairs
- Property Tests:
  - Property 12: ROI calculation correctness
  - Property 13: Yield calculation correctness
  - Property 14: CLV calculation correctness
  - Property 15: Calibration calculation correctness

**Database Layer**
- Unit Tests:
  - Test schema creation and migrations
  - Test referential integrity constraints
  - Test unique constraints on composite keys
  - Test timestamp auto-generation
  - Test connection retry logic
- Property Tests:
  - Property 16: Goal line detection completeness
  - Property 17: Unique identifier assignment

### Integration Tests

**End-to-End Workflow Test**
```python
def test_complete_workflow_integration():
    """Test the complete workflow from match retrieval to metrics calculation."""
    # Setup: Insert test matches for today
    test_matches = create_test_matches(count=5)
    
    # Mock external APIs
    with mock_odds_api(), mock_results_api():
        # Execute workflow
        orchestrator = WorkflowOrchestrator(db, logger, config)
        summary = orchestrator.run_daily_workflow()
        
        # Verify workflow completed
        assert summary.matches_processed == 5
        assert summary.errors == []
        
        # Verify data persisted correctly
        assert count_odds_records() > 0
        assert count_predictions() > 0
        assert count_value_bets() >= 0
```

**Database Integration Test**
```python
def test_database_referential_integrity():
    """Test that foreign key constraints are enforced."""
    # Attempt to create bet with non-existent match_id
    with pytest.raises(IntegrityError):
        create_value_bet(match_id="nonexistent", goal_line=2.5, ...)
    
    # Verify cascade delete behavior
    match = create_test_match()
    create_prediction(match_id=match.match_id, ...)
    delete_match(match.match_id)
    assert count_predictions_for_match(match.match_id) == 0
```

### Test Data Generation

**Hypothesis Strategies for Domain Objects**
```python
from hypothesis import strategies as st

# Match strategy
matches = st.builds(
    Match,
    match_id=st.text(min_size=1, max_size=50),
    home_team=st.text(min_size=1, max_size=100),
    away_team=st.text(min_size=1, max_size=100),
    competition=st.sampled_from(['La Liga', 'Premier League', 'Bundesliga', 'Serie A', 'Champions League']),
    kickoff_time=st.datetimes(min_value=datetime(2024, 1, 1), max_value=datetime(2025, 12, 31))
)

# Odds strategy (valid decimal odds >= 1.01)
odds = st.floats(min_value=1.01, max_value=50.0)

# Goal line strategy
goal_lines = st.sampled_from([0.5, 1.5, 2.5, 3.5, 4.5, 5.5])

# Probability strategy
probabilities = st.floats(min_value=0.0, max_value=1.0)

# Goals scored strategy
goals_scored = st.integers(min_value=0, max_value=15)
```

### Continuous Integration

**CI Pipeline**
1. Run unit tests (fast feedback)
2. Run property-based tests with 100 iterations
3. Run integration tests
4. Generate coverage report (target: >80% coverage)
5. Run linting and type checking (mypy)

**Pre-commit Hooks**
- Run unit tests
- Run linting (flake8, black)
- Run type checking (mypy)

### Performance Testing

**Load Testing**
- Test workflow with 1,500+ matches (maximum expected daily load)
- Verify execution completes within 30 minutes
- Monitor memory usage and database connection pool

**Stress Testing**
- Test with API rate limiting
- Test with database connection failures
- Test with missing data for majority of matches

### Test Maintenance

**Property Test Failure Investigation**
- When a property test fails, Hypothesis provides a minimal failing example
- Investigate whether failure indicates a bug or an invalid property
- Add regression test for the specific failing case
- Update property if it was incorrectly specified

**Test Data Management**
- Use database transactions for test isolation
- Clean up test data after each test
- Use separate test database from production
- Seed test database with realistic data for integration tests
