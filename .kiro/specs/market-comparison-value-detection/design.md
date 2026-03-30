# Market Comparison & Value Detection - Design

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Value Detection Flow                      │
└─────────────────────────────────────────────────────────────┘

1. Match Simulation → Model Probabilities
2. Market Odds Input → Odds Normalization
3. Implied Probability Calculation
4. Edge Calculation
5. Value Bet Filtering
6. Stake Recommendation
7. Report Generation

┌──────────────────┐
│ Match Simulation │
│   prob_over_25   │──┐
│  prob_under_25   │  │
└──────────────────┘  │
                      │
┌──────────────────┐  │    ┌──────────────────┐
│  Market Odds     │  │    │ Edge Calculator  │
│  odds_over_25    │──┼───→│  model - market  │
│ odds_under_25    │  │    └──────────────────┘
└──────────────────┘  │              │
                      │              ↓
┌──────────────────┐  │    ┌──────────────────┐
│ Odds Normalizer  │  │    │ Value Bet Filter │
│ decimal/frac/am  │──┘    │   edge >= 5%     │
└──────────────────┘       └──────────────────┘
                                     │
                                     ↓
                           ┌──────────────────┐
                           │ Stake Calculator │
                           │  units by edge   │
                           └──────────────────┘
                                     │
                                     ↓
                           ┌──────────────────┐
                           │  Value Bet       │
                           │    Report        │
                           └──────────────────┘
```

## Component Design

### 1. OddsNormalizer
**Purpose:** Convert odds from any format to decimal

```python
class OddsNormalizer:
    def normalize(self, odds: str | float, format: str = "decimal") -> float:
        """
        Convert odds to decimal format.
        
        Args:
            odds: Odds value
            format: "decimal", "fractional", or "american"
        
        Returns:
            Decimal odds (e.g., 2.05)
        """
        
    def validate_odds(self, odds: float) -> bool:
        """Validate odds are in reasonable range (1.01 - 100.0)"""
```

**Examples:**
- Decimal: 2.05 → 2.05
- Fractional: "21/20" → 2.05
- American: +105 → 2.05

### 2. ImpliedProbabilityCalculator
**Purpose:** Calculate implied probability from odds

```python
class ImpliedProbabilityCalculator:
    def calculate_implied_probability(self, odds: float) -> float:
        """
        Calculate implied probability from decimal odds.
        
        Formula: 1 / odds
        
        Args:
            odds: Decimal odds
        
        Returns:
            Probability (0.0 - 1.0)
        """
    
    def calculate_margin(self, odds_list: List[float]) -> float:
        """
        Calculate bookmaker margin (overround).
        
        Formula: sum(1/odds for each outcome) - 1
        
        Returns:
            Margin as decimal (e.g., 0.05 = 5%)
        """
    
    def remove_margin(self, implied_probs: List[float]) -> List[float]:
        """
        Remove bookmaker margin from implied probabilities.
        
        Normalize probabilities to sum to 1.0
        """
```

**Example:**
```
Over 2.5: 2.05 → 1/2.05 = 0.488 (48.8%)
Under 2.5: 1.85 → 1/1.85 = 0.541 (54.1%)
Margin: 0.488 + 0.541 - 1.0 = 0.029 (2.9%)
```

### 3. EdgeCalculator
**Purpose:** Calculate edge between model and market

```python
class EdgeCalculator:
    def calculate_edge(
        self,
        model_probability: float,
        implied_probability: float
    ) -> float:
        """
        Calculate edge.
        
        Formula: model_prob - implied_prob
        
        Returns:
            Edge as decimal (e.g., 0.092 = 9.2%)
        """
    
    def calculate_expected_value(
        self,
        model_probability: float,
        odds: float
    ) -> float:
        """
        Calculate expected value (EV).
        
        Formula: (model_prob * (odds - 1)) - (1 - model_prob)
        
        Returns:
            EV as decimal
        """
```

**Example:**
```
Model: 58% Over 2.5
Market: 48.8% Over 2.5 (odds 2.05)
Edge: 0.58 - 0.488 = 0.092 (9.2%)
EV: (0.58 * 1.05) - 0.42 = 0.189 (18.9% return per unit)
```

### 4. ValueBetFilter
**Purpose:** Filter bets by minimum edge

```python
class ValueBetFilter:
    def __init__(self, min_edge: float = 0.05):
        self.min_edge = min_edge
    
    def filter_value_bets(
        self,
        predictions: List[ValueBetCandidate]
    ) -> List[ValueBet]:
        """
        Filter predictions by minimum edge.
        
        Returns only bets with edge >= min_edge
        """
    
    def rank_by_edge(self, value_bets: List[ValueBet]) -> List[ValueBet]:
        """Sort value bets by edge (highest first)"""
    
    def rank_by_confidence(self, value_bets: List[ValueBet]) -> List[ValueBet]:
        """Sort value bets by model confidence"""
```

### 5. StakeCalculator
**Purpose:** Recommend stake size based on edge

```python
class StakeCalculator:
    def calculate_stake(self, edge: float) -> int:
        """
        Calculate stake in units based on edge.
        
        Rules:
        - edge < 5% → 0 units (no bet)
        - 5-8% → 1 unit
        - 8-12% → 2 units
        - 12%+ → 3 units
        
        Returns:
            Stake in units
        """
    
    def calculate_kelly_stake(
        self,
        edge: float,
        odds: float,
        bankroll: float,
        kelly_fraction: float = 0.25
    ) -> float:
        """
        Calculate Kelly Criterion stake (future enhancement).
        
        Formula: (edge / (odds - 1)) * kelly_fraction
        """
```

### 6. ValueBetReportGenerator
**Purpose:** Generate comprehensive value bet reports

```python
class ValueBetReportGenerator:
    def generate_report(
        self,
        value_bets: List[ValueBet],
        format: str = "console"
    ) -> str:
        """
        Generate value bet report.
        
        Formats: "console", "csv", "json"
        """
    
    def generate_summary(self, value_bets: List[ValueBet]) -> dict:
        """
        Generate summary statistics.
        
        Returns:
        - Total value bets
        - Average edge
        - Total recommended stake
        - Edge distribution
        """
```

### 7. ClosingLineValueTracker
**Purpose:** Track CLV for placed bets

```python
class ClosingLineValueTracker:
    def record_bet(
        self,
        match_id: UUID,
        market: str,
        opening_odds: float,
        stake: float
    ) -> UUID:
        """Record a placed bet with opening odds"""
    
    def record_closing_odds(
        self,
        bet_id: UUID,
        closing_odds: float
    ):
        """Record closing odds when market closes"""
    
    def calculate_clv(self, bet_id: UUID) -> float:
        """
        Calculate CLV for a bet.
        
        Formula: (closing_odds / opening_odds) - 1
        
        Positive CLV = got better odds than closing
        """
    
    def get_average_clv(self, filters: dict = None) -> float:
        """Calculate average CLV across multiple bets"""
```

## Data Models

### MarketOdds
```python
@dataclass
class MarketOdds:
    match_id: UUID
    market_type: str  # "over_under_25"
    odds_over: Optional[float]
    odds_under: Optional[float]
    bookmaker: str
    timestamp: datetime
```

### ValueBet
```python
@dataclass
class ValueBet:
    match_id: UUID
    home_team: str
    away_team: str
    match_date: datetime
    
    # Model predictions
    expected_home_goals: float
    expected_away_goals: float
    expected_total_goals: float
    model_prob_over: float
    model_prob_under: float
    confidence: float  # abs(prob_over - prob_under)
    
    # Market data
    market_odds_over: float
    market_odds_under: float
    implied_prob_over: float
    implied_prob_under: float
    
    # Value calculation
    edge_over: float
    edge_under: float
    recommended_market: str  # "OVER" or "UNDER"
    recommended_odds: float
    recommended_stake: int  # units
    
    # Metadata
    created_at: datetime
```

### BetRecord
```python
@dataclass
class BetRecord:
    id: UUID
    match_id: UUID
    market: str
    selection: str  # "OVER" or "UNDER"
    opening_odds: float
    closing_odds: Optional[float]
    stake: float
    result: Optional[str]  # "WON", "LOST", "VOID"
    profit: Optional[float]
    clv: Optional[float]
    placed_at: datetime
    settled_at: Optional[datetime]
```

## Database Schema

```sql
-- Market odds table
CREATE TABLE market_odds (
    id UUID PRIMARY KEY,
    match_id UUID REFERENCES matches(id),
    market_type VARCHAR(50) NOT NULL,
    odds_over DECIMAL(6,2),
    odds_under DECIMAL(6,2),
    bookmaker VARCHAR(100),
    timestamp TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Value bets table
CREATE TABLE value_bets (
    id UUID PRIMARY KEY,
    match_id UUID REFERENCES matches(id),
    expected_total_goals DECIMAL(4,2),
    model_prob_over DECIMAL(5,4),
    model_prob_under DECIMAL(5,4),
    confidence DECIMAL(5,4),
    market_odds_over DECIMAL(6,2),
    market_odds_under DECIMAL(6,2),
    edge_over DECIMAL(5,4),
    edge_under DECIMAL(5,4),
    recommended_market VARCHAR(10),
    recommended_stake INTEGER,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Bet records table
CREATE TABLE bet_records (
    id UUID PRIMARY KEY,
    match_id UUID REFERENCES matches(id),
    market VARCHAR(50),
    selection VARCHAR(10),
    opening_odds DECIMAL(6,2),
    closing_odds DECIMAL(6,2),
    stake DECIMAL(10,2),
    result VARCHAR(10),
    profit DECIMAL(10,2),
    clv DECIMAL(6,4),
    placed_at TIMESTAMP,
    settled_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_value_bets_match ON value_bets(match_id);
CREATE INDEX idx_bet_records_match ON bet_records(match_id);
CREATE INDEX idx_market_odds_match ON market_odds(match_id);
```

## Configuration

```yaml
value_detection:
  min_edge: 0.05  # 5%
  min_confidence: 0.10  # 10%
  
  stake_sizing:
    no_bet_threshold: 0.05
    one_unit: [0.05, 0.08]
    two_units: [0.08, 0.12]
    three_units: 0.12
  
  odds:
    default_format: "decimal"
    min_odds: 1.01
    max_odds: 100.0
  
  clv:
    track_enabled: true
    alert_threshold: -0.05  # Alert if CLV < -5%
```

## Error Handling

- Missing odds → Skip match, log warning
- Invalid odds → Raise validation error
- Negative edge → Include in report but don't recommend
- Calculation errors → Log error, return None

## Testing Strategy

- Unit tests for each calculator
- Integration tests for full flow
- Edge cases: extreme odds, missing data
- Performance tests: 1000 matches in < 1s

## Future Enhancements

- Kelly Criterion stake sizing
- Multiple bookmaker comparison
- Real-time odds scraping
- Automated bet placement
- Advanced CLV analytics
- Machine learning for odds prediction
