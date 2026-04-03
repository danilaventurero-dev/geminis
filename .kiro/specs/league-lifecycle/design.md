# Design Document — League Lifecycle Management

## Overview

Replaces the binary `is_active`/`is_sandbox` model with a 4-state machine (ACTIVE → WATCHLIST → SANDBOX → DISABLED) driven by observed performance metrics. Leagues start ACTIVE and degrade based on data.

Full state machine diagram, transition thresholds, and pseudocode are in [design-proposal.md](./design-proposal.md).

## Architecture

### Layer Mapping

| Component | Layer | File |
|-----------|-------|------|
| `LeagueState` enum, `HealthMetrics`, `HealthEvaluation` | Domain (models) | `src/domain/models/league_lifecycle.py` |
| `LeagueHealthEvaluator` | Domain (services) | `src/domain/services/league_health_evaluator.py` |
| `LeagueHealthRepository` (interface) | Domain (repositories) | `src/domain/repositories/league_health_repository.py` |
| `EvaluateLeaguesUseCase` | Application | `src/application/league_lifecycle/evaluate_leagues_use_case.py` |
| Pick routing changes | Application | `src/application/prediction/` (existing) |
| `LeagueHealthRepositoryImpl` | Infrastructure | `src/infrastructure/database/league_health_repository.py` |
| `leagues` CLI command group | Presentation | `src/presentation/cli/leagues_command.py` |

### Dependency Flow

```
leagues_command.py → evaluate_leagues_use_case.py → league_health_evaluator.py (pure domain)
                                                  → league_health_repository.py (interface)
                                                  ↑
                              league_health_repository_impl.py (infrastructure, implements interface)
```

## Components and Interfaces

### LeagueHealthEvaluator (Domain Service)

Pure domain service. No IO, no DB, no async. Takes metrics in, returns state transitions out.

```python
class LeagueHealthEvaluator:
    """Pure domain logic for league state transitions."""

    VALID_TRANSITIONS: Dict[LeagueState, Set[LeagueState]]  # state machine edges

    def determine_state(self, current: LeagueState, metrics: HealthMetrics,
                        days_in_current_state: int) -> LeagueState:
        """Apply transition rules. Returns current state if no transition needed."""

    def should_skip_evaluation(self, metrics: HealthMetrics) -> bool:
        """True if resolved_picks < MIN_SAMPLE (30)."""

    def build_reason(self, old: LeagueState, new: LeagueState,
                     metrics: HealthMetrics) -> str:
        """Human-readable transition reason."""
```

### LeagueHealthRepository (Domain Interface)

```python
class LeagueHealthRepository(ABC):
    async def get_evaluable_leagues(self) -> List[CanonicalLeague]: ...
    async def get_last_evaluation(self, league_id: UUID) -> Optional[HealthEvaluation]: ...
    async def save_evaluation(self, evaluation: HealthEvaluation) -> None: ...
    async def update_league_state(self, league_id: UUID, new_state: LeagueState) -> None: ...
    async def get_evaluation_history(self, league_id: UUID, limit: int = 20) -> List[HealthEvaluation]: ...
```

### EvaluateLeaguesUseCase (Application)

Orchestrates: fetch leagues → calculate metrics (reusing `SandboxScorecardService`) → call evaluator → persist transitions.

```python
class EvaluateLeaguesUseCase:
    async def execute(self, evaluation_type: str = "scheduled") -> List[StateTransition]: ...
```

### Pick Router Changes

In the existing pick generation pipeline, replace `is_sandbox` check with `league_state` routing:

```python
def route_pick(league_state: LeagueState) -> Optional[str]:
    """Returns target table name or None to skip."""
    if league_state in (LeagueState.ACTIVE, LeagueState.WATCHLIST):
        return "value_picks"
    elif league_state == LeagueState.SANDBOX:
        return "sandbox_picks"
    return None  # DISABLED → skip
```

## Data Models

### LeagueState Enum

```python
class LeagueState(str, Enum):
    ACTIVE = "active"
    WATCHLIST = "watchlist"
    SANDBOX = "sandbox"
    DISABLED = "disabled"
```

### HealthMetrics

```python
@dataclass(frozen=True)
class HealthMetrics:
    resolved_picks: int
    total_matches: int
    roi: Optional[float]
    brier_score: Optional[float]
    hit_rate: Optional[float]
    odds_coverage: Optional[float]
    days_inactive: int
    data_integrity_score: Optional[float]
```

### HealthEvaluation

```python
@dataclass(frozen=True)
class HealthEvaluation:
    id: UUID
    canonical_league_id: UUID
    state_before: LeagueState
    state_after: LeagueState
    transition_reason: str
    metrics: HealthMetrics
    evaluation_type: str          # "scheduled" | "manual"
    evaluated_at: datetime
```

### SQL Schema Changes

```sql
-- 1. New enum type
CREATE TYPE league_state AS ENUM ('active', 'watchlist', 'sandbox', 'disabled');

-- 2. Add column to canonical_leagues
ALTER TABLE canonical_leagues
    ADD COLUMN league_state league_state NOT NULL DEFAULT 'active';

-- 3. Migrate existing data
UPDATE canonical_leagues SET league_state = 'active' WHERE is_active = true;
UPDATE canonical_leagues SET league_state = 'disabled' WHERE is_active = false;

-- 4. Audit table
CREATE TABLE league_health_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
    state_before league_state NOT NULL,
    state_after league_state NOT NULL,
    transition_reason VARCHAR(500),
    resolved_picks INT NOT NULL,
    total_matches INT NOT NULL,
    roi NUMERIC(8,4),
    brier_score NUMERIC(6,4),
    hit_rate NUMERIC(6,4),
    odds_coverage NUMERIC(6,4),
    days_inactive INT NOT NULL,
    data_integrity_score NUMERIC(6,4),
    evaluation_type VARCHAR(20) NOT NULL,
    evaluated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_lhe_league ON league_health_evaluations(canonical_league_id);
CREATE INDEX idx_lhe_date ON league_health_evaluations(evaluated_at);
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Valid Transitions Only

*For any* current `LeagueState` and *any* `HealthMetrics`, `determine_state` SHALL only return a state that is a valid transition from the current state according to the state machine (ACTIVE→WATCHLIST, WATCHLIST→ACTIVE, WATCHLIST→SANDBOX, SANDBOX→WATCHLIST, any→DISABLED, or same state).

**Validates: Requirements 1.3**

### Property 2: Threshold-Driven Transitions Are Correct

*For any* `(LeagueState, HealthMetrics, days_in_current_state)` tuple, `determine_state` SHALL return a degraded state if and only if the metrics breach the defined thresholds for that transition (e.g., ACTIVE→WATCHLIST requires ROI < -15% OR brier > 0.28 OR odds_coverage < 30%), and SHALL return a promoted state if and only if all promotion thresholds are met.

**Validates: Requirements 2.3, 2.4, 2.5, 2.6, 2.7**

### Property 3: Minimum Sample Guard

*For any* `HealthMetrics` where `resolved_picks < 30`, `determine_state` SHALL return the current state unchanged (no degradation or promotion), regardless of how bad or good the other metrics are.

**Validates: Requirements 2.2**

### Property 4: Pick Routing by State

*For any* `LeagueState`, `route_pick` SHALL return `"value_picks"` for ACTIVE and WATCHLIST, `"sandbox_picks"` for SANDBOX, and `None` for DISABLED.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4**

### Property 5: Cooldown Enforcement

*For any* league whose last evaluation was fewer than 7 days ago, the evaluation orchestrator SHALL skip that league, regardless of its current metrics.

**Validates: Requirements 3.2**

### Property 6: Transition Audit Completeness

*For any* state transition produced by the evaluator, the resulting `HealthEvaluation` record SHALL contain non-null values for `state_before`, `state_after`, `transition_reason`, all metric fields, and `evaluation_type`.

**Validates: Requirements 1.4, 3.3**

### Property 7: DISABLED Is Absorbing for Automated Evaluation

*For any* league with `LeagueState.DISABLED` and *any* `HealthMetrics`, `determine_state` SHALL always return `DISABLED`. Only manual reactivation (not the evaluator) can move a league out of DISABLED.

**Validates: Requirements 1.3, 3.1**

## Error Handling

| Scenario | Behavior |
|----------|----------|
| Metrics calculation fails for a league | Log error with structlog, skip league, continue batch (Req 3.5) |
| Invalid state in `--set-state` CLI | Print error message, exit code 1 (Req 5.5) |
| Unknown slug in `--set-state` CLI | Print "league not found", exit code 1 (Req 5.5) |
| DB error during `save_evaluation` | Raise, let use case handle retry/skip |
| `resolved_picks < 30` | Skip evaluation silently, no error (Req 2.2) |

## Testing Strategy

### Property-Based Testing

Library: **Hypothesis** (already in project dependencies).

Each correctness property maps to a single Hypothesis test. Minimum 100 examples per test.

| Property | Test Strategy | Generator |
|----------|--------------|-----------|
| P1: Valid transitions | Generate random `(LeagueState, HealthMetrics)`, verify output is in `VALID_TRANSITIONS[current]` or same state | `st.sampled_from(LeagueState)` + `HealthMetrics` strategy |
| P2: Threshold correctness | Generate metrics that specifically breach/meet thresholds, verify correct transition | Custom strategy per transition type |
| P3: Minimum sample guard | Generate `HealthMetrics` with `resolved_picks < 30` and extreme metric values, verify no change | `st.integers(0, 29)` for resolved_picks |
| P4: Pick routing | Generate all `LeagueState` values, verify routing table | `st.sampled_from(LeagueState)` |
| P5: Cooldown | Generate random `(last_eval_date, now)` pairs with delta < 7 days, verify skip | `st.datetimes()` pairs |
| P6: Audit completeness | Generate random transitions, verify all fields populated | Reuse P1 generator |
| P7: DISABLED absorbing | Generate `HealthMetrics` with `current=DISABLED`, verify always returns DISABLED | Reuse P1 generator |

Tag format: `# Feature: league-lifecycle, Property {N}: {title}`

### Unit Tests

- Specific threshold boundary examples (ROI exactly -15%, brier exactly 0.28)
- Edge case: league with exactly 30 resolved picks (should evaluate)
- Edge case: league with 29 resolved picks (should skip)
- Edge case: WATCHLIST league at exactly 14 days (should allow promotion)
- `route_pick` with each state value
- `build_reason` produces non-empty string for each transition type
- CLI `--set-state` with invalid inputs

### Integration Tests

- `EvaluateLeaguesUseCase` end-to-end with test DB
- Migration script: verify `is_active` → `league_state` mapping
- Pick pipeline routing with real league states
