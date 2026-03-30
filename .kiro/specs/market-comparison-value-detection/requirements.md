# Market Comparison & Value Detection - Requirements

## Epic Overview
Implement a system to compare model predictions with market odds, calculate implied probabilities, detect value bets, and recommend stake sizes based on edge.

## Business Context
The model generates probabilities (e.g., 58% for Over 2.5), but we need to compare these against market odds to identify profitable betting opportunities (value bets). A value bet exists when the model's probability is higher than the market's implied probability.

## User Stories

### US-1: Odds Normalization
**As a** betting analyst  
**I want** to normalize odds from different formats (decimal, fractional, american)  
**So that** I can work with a consistent format across all markets

**Acceptance Criteria:**
- Support decimal odds (e.g., 2.05)
- Support fractional odds (e.g., 21/20)
- Support american odds (e.g., +105)
- Convert all formats to decimal
- Validate odds are within reasonable ranges (1.01 - 100.0)

### US-2: Implied Probability Calculation
**As a** betting analyst  
**I want** to calculate implied probability from market odds  
**So that** I can compare market expectations with model predictions

**Acceptance Criteria:**
- Calculate implied probability: `1 / decimal_odds`
- Account for bookmaker margin (overround)
- Return probability as decimal (0.0 - 1.0)
- Handle edge cases (odds = 1.0, very high odds)

**Example:**
```
Odds: 2.05
Implied Probability: 1 / 2.05 = 0.488 (48.8%)
```

### US-3: Edge Calculation
**As a** betting analyst  
**I want** to calculate the edge between model probability and market probability  
**So that** I can identify value bets

**Acceptance Criteria:**
- Calculate edge: `model_prob - implied_prob`
- Return edge as percentage
- Support both positive and negative edges
- Calculate edge for both Over and Under markets

**Example:**
```
Model: 58% Over 2.5
Market: 48.8% Over 2.5 (odds 2.05)
Edge: 58% - 48.8% = +9.2%
```

### US-4: Value Bet Filtering
**As a** betting analyst  
**I want** to filter predictions by minimum edge threshold  
**So that** I only see bets with sufficient value

**Acceptance Criteria:**
- Filter by minimum edge (default: 5%)
- Support configurable thresholds
- Return only bets that meet criteria
- Sort by edge (highest first)

### US-5: Stake Recommendation
**As a** betting analyst  
**I want** to get stake recommendations based on edge  
**So that** I can size my bets appropriately

**Acceptance Criteria:**
- Implement simple stake sizing:
  - edge < 5% → 0 units (no bet)
  - 5-8% → 1 unit
  - 8-12% → 2 units
  - 12%+ → 3 units
- Return stake in units
- Support configurable unit size

### US-6: Value Bet Report
**As a** betting analyst  
**I want** to see a comprehensive report of value bets  
**So that** I can make informed betting decisions

**Acceptance Criteria:**
- Display for each match:
  - Match details (teams, date)
  - Expected goals (home, away, total)
  - Model probabilities (over, under)
  - Market odds (over, under)
  - Implied probabilities (over, under)
  - Edge (over, under)
  - Recommended stake
  - Confidence level
- Sort by edge or confidence
- Export to CSV/JSON

### US-7: Closing Line Value (CLV) Tracking
**As a** betting analyst  
**I want** to track closing line value for my bets  
**So that** I can measure if my model beats the market

**Acceptance Criteria:**
- Store opening odds (when bet is placed)
- Store closing odds (when market closes)
- Calculate CLV: `(closing_odds / opening_odds) - 1`
- Track CLV over time
- Report average CLV

**Example:**
```
Bet placed: Over 2.5 @ 2.10
Market closed: Over 2.5 @ 1.95
CLV: (1.95 / 2.10) - 1 = -7.1% (negative because odds dropped)

Note: Positive CLV means you got better odds than closing
```

## Technical Requirements

### TR-1: Data Models
- `MarketOdds`: Store odds for different markets
- `ValueBet`: Store identified value bets
- `BetRecommendation`: Store bet recommendations with stake
- `ClosingLineValue`: Store CLV tracking data

### TR-2: Performance
- Edge calculation: < 1ms per match
- Batch processing: 100 matches in < 100ms
- Database queries: < 50ms

### TR-3: Validation
- Odds must be >= 1.01
- Probabilities must sum to ~1.0 (accounting for margin)
- Edge must be calculated correctly

## Non-Functional Requirements

### NFR-1: Accuracy
- Implied probability calculations must be precise to 4 decimal places
- Edge calculations must be precise to 2 decimal places

### NFR-2: Configurability
- Minimum edge threshold configurable
- Stake sizing rules configurable
- Odds format configurable

### NFR-3: Auditability
- Log all value bet identifications
- Track all stake recommendations
- Store historical CLV data

## Out of Scope (Future Enhancements)
- Kelly Criterion stake sizing
- Multi-market arbitrage detection
- Real-time odds scraping
- Automated bet placement
- Advanced CLV analytics (by league, team, market)

## Success Metrics
- Identify value bets with edge >= 5%
- Average CLV > 0% over 100+ bets
- Stake recommendations align with edge
- Report generation < 1 second

## Dependencies
- Match Simulation Engine (for model probabilities)
- Database Manager (for storing odds and bets)
- Configuration Manager (for thresholds)

## Risks & Mitigations
- **Risk**: Market odds not available for all matches
  - **Mitigation**: Handle missing odds gracefully, skip those matches
- **Risk**: Bookmaker margin varies significantly
  - **Mitigation**: Calculate margin, adjust implied probabilities
- **Risk**: Odds change rapidly
  - **Mitigation**: Timestamp all odds, track changes

## Notes
- Start with manual odds input (no scraping yet)
- Focus on Over/Under 2.5 market only
- Simple stake sizing for v1 (no Kelly Criterion)
- CLV tracking is critical for long-term validation
