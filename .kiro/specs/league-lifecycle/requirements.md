# Requirements Document

## Introduction

League lifecycle management replaces the binary `is_active`/`is_sandbox` model with a 4-state machine (ACTIVE → WATCHLIST → SANDBOX → DISABLED) driven by observed performance metrics. Leagues start ACTIVE and degrade based on data. See [design-proposal.md](./design-proposal.md) for full state machine, thresholds, schema, and pseudocode.

## Glossary

- **Lifecycle_Evaluator**: Domain service that calculates health metrics and determines state transitions for canonical leagues.
- **League_State**: Enum on `canonical_leagues` with values: `active`, `watchlist`, `sandbox`, `disabled`.
- **Health_Evaluation**: Audit record in `league_health_evaluations` capturing metrics and transition reason at evaluation time.
- **Pick_Router**: Logic within the pick generation pipeline that routes picks to `value_picks` or `sandbox_picks` based on League_State.
- **Leagues_CLI**: CLI command group (`leagues`) for status display, evaluation trigger, and manual state overrides.

## Requirements

### Requirement 1: League State Model

**User Story:** As a system operator, I want each canonical league to have a lifecycle state, so that the system can manage leagues through graduated quality tiers instead of a binary active/sandbox flag.

#### Acceptance Criteria

1. THE League_State SHALL support exactly four values: `active`, `watchlist`, `sandbox`, `disabled`.
2. WHEN a new canonical league is onboarded, THE League_State SHALL default to `active`.
3. THE Lifecycle_Evaluator SHALL only apply transitions defined in the state machine: ACTIVE→WATCHLIST, WATCHLIST→ACTIVE, WATCHLIST→SANDBOX, SANDBOX→WATCHLIST, SANDBOX→DISABLED, DISABLED→SANDBOX (manual only), and any-state→DISABLED (critical failure).
4. WHEN a transition occurs, THE Lifecycle_Evaluator SHALL create a Health_Evaluation record with state_before, state_after, all metrics at evaluation time, and a human-readable transition_reason.

### Requirement 2: Health Evaluation Metrics and Thresholds

**User Story:** As a technical analyst, I want league health evaluated against defined metric thresholds, so that degradation and promotion decisions are data-driven and auditable.

#### Acceptance Criteria

1. THE Lifecycle_Evaluator SHALL calculate the following metrics per league: ROI, brier_score, odds_coverage, days_inactive, resolved_picks, and data_integrity_score, reusing `SandboxScorecardService` for ROI, brier_score, and odds_coverage.
2. WHILE a league has fewer than 30 resolved picks, THE Lifecycle_Evaluator SHALL skip degradation and promotion evaluation for that league.
3. WHEN evaluating ACTIVE→WATCHLIST, THE Lifecycle_Evaluator SHALL trigger on any of: ROI < -15% (≥30 picks), brier_score > 0.28 (≥30 picks), or odds_coverage < 30% (≥20 matches).
4. WHEN evaluating WATCHLIST→ACTIVE, THE Lifecycle_Evaluator SHALL require all of: ROI ≥ -5%, brier_score ≤ 0.26, odds_coverage ≥ 30% (all with ≥30 picks), and ≥14 days in WATCHLIST.
5. WHEN evaluating WATCHLIST→SANDBOX, THE Lifecycle_Evaluator SHALL trigger on any of: ROI < -25% (≥50 picks), brier_score > 0.32 (≥50 picks), or odds_coverage < 15% (≥30 matches).
6. WHEN evaluating SANDBOX→WATCHLIST, THE Lifecycle_Evaluator SHALL require all of: ROI ≥ 0%, brier_score ≤ 0.25, odds_coverage ≥ 25% (all with ≥30 picks).
7. WHEN evaluating any-state→DISABLED, THE Lifecycle_Evaluator SHALL trigger on any of: odds_coverage < 5% (≥30 matches), days_inactive ≥ 60, or data_integrity_score < 0.5.

### Requirement 3: Automated Evaluation Process

**User Story:** As a system operator, I want league health evaluated automatically after results sync, so that state transitions happen without manual intervention.

#### Acceptance Criteria

1. WHEN `leagues --evaluate` is executed, THE Lifecycle_Evaluator SHALL evaluate all canonical leagues with League_State not equal to `disabled`.
2. THE Lifecycle_Evaluator SHALL enforce a 7-day cooldown between evaluations for the same league.
3. WHEN a state transition is applied, THE Lifecycle_Evaluator SHALL persist a Health_Evaluation record with evaluation_type `scheduled` or `manual`.
4. WHEN no state transition is needed, THE Lifecycle_Evaluator SHALL log the evaluation without creating a transition record unless evaluation_type is `scheduled`.
5. IF the Lifecycle_Evaluator encounters an error calculating metrics for a league, THEN THE Lifecycle_Evaluator SHALL log the error and continue evaluating remaining leagues.

### Requirement 4: Pick Routing by League State

**User Story:** As a system operator, I want picks routed to the correct table based on league state, so that production performance metrics are not polluted by low-quality leagues.

#### Acceptance Criteria

1. WHILE a league has League_State `active`, THE Pick_Router SHALL route generated picks to `value_picks`.
2. WHILE a league has League_State `watchlist`, THE Pick_Router SHALL route generated picks to `value_picks` and log a warning indicating the league is under observation.
3. WHILE a league has League_State `sandbox`, THE Pick_Router SHALL route generated picks to `sandbox_picks`.
4. WHILE a league has League_State `disabled`, THE Pick_Router SHALL skip pick generation for that league.

### Requirement 5: CLI Commands

**User Story:** As a system operator, I want CLI commands to view league status, trigger evaluations, and manually override states, so that I have full visibility and control over the lifecycle.

#### Acceptance Criteria

1. WHEN `leagues --status` is executed, THE Leagues_CLI SHALL display all canonical leagues grouped by League_State, showing ROI, brier_score, resolved_picks count, and a status indicator per league.
2. WHEN `leagues --evaluate` is executed, THE Leagues_CLI SHALL trigger the Lifecycle_Evaluator and display a summary of transitions applied.
3. WHEN `leagues --set-state <slug> <state>` is executed, THE Leagues_CLI SHALL update the league's state and create a Health_Evaluation record with evaluation_type `manual`.
4. WHEN `leagues --history <slug>` is executed, THE Leagues_CLI SHALL display the evaluation history for the specified league ordered by date descending.
5. IF `leagues --set-state` is called with an invalid slug or state value, THEN THE Leagues_CLI SHALL display a descriptive error message and exit with a non-zero code.
