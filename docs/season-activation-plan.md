# Season Activation Standard - Implementation Plan

## Overview

Create a centralized `SeasonActivationService` that standardizes how the system detects and activates new seasons. This resolves the current fragmentation between legacy `LeagueORM.season` and the canonical `CanonicalLeague.current_season` systems.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    SeasonActivationService                   │
├─────────────────────────────────────────────────────────────┤
│  - activate_season(league_slug, season)                     │
│  - detect_pending_transitions() → List[PendingTransition]   │
│  - get_current_season(league_slug) → SeasonInfo             │
│  - sync_season_data(league_slug, season)                   │
└─────────────────────────────────────────────────────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
   ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
   │ Canonical   │     │ Legacy      │     │ API-Football│
   │ League      │     │ LeagueORM   │     │ Sync        │
   └─────────────┘     └─────────────┘     └─────────────┘
```

## Task List

### Task 1: Define SeasonActivationService interface

**File**: `src/domain/services/season_activation_service.py`

```python
@dataclass
class SeasonInfo:
    league_slug: str
    season: int
    season_type: str  # 'calendar' or 'cross_year'
    season_start: datetime
    is_current: bool
    external_id: int  # API-Football league ID

@dataclass
class PendingTransition:
    league_slug: str
    current_season: int
    expected_next_season: int
    reason: str

class SeasonActivationService:
    async def get_current_season(self, league_slug: str) → SeasonInfo
    async def activate_season(self, league_slug: str, season: int) → SeasonInfo
    async def detect_pending_transitions(self) → List[PendingTransition]
    async def sync_season_data(self, league_slug: str, season: int) → SyncResult
```

**Acceptance criteria**:
- [ ] Service interface defined with typed inputs/outputs
- [ ] `SeasonInfo` dataclass includes all required fields
- [ ] `PendingTransition` dataclass for pending activations

**Estimated scope**: S (1 file)

---

### Task 2: Implement SeasonActivationService

**File**: `src/domain/services/season_activation_service.py`

Implement the service that:
1. Queries canonical league to get current season
2. Creates `LeagueSourceMapping` for new season if needed
3. Updates `current_season` on canonical league
4. Uses existing sync infrastructure to pull data for new season

**Acceptance criteria**:
- [ ] `get_current_season` returns correct season for league
- [ ] `activate_season` creates mapping and updates current_season
- [ ] `activate_season` is idempotent (re-activating same season is no-op)
- [ ] `detect_pending_transitions` identifies leagues needing season bump

**Estimated scope**: M (1 file, ~150 lines)

---

### Task 3: Create use case for season activation

**File**: `src/application/season/use_cases.py`

Wrap the service in an application layer use case with validation.

**Acceptance criteria**:
- [ ] `ActivateSeasonUseCase` validates league exists
- [ ] Validates season is valid for league's season_type
- [ ] Returns structured response with success/error

**Estimated scope**: S (1 file)

---

### Task 4: Add CLI command

**File**: `cli.py`

```bash
# Manual activation
python cli.py --activate-season premier-league 2025

# Check pending transitions
python cli.py --check-season-transitions
```

**Acceptance criteria**:
- [ ] `--activate-season` calls use case
- [ ] `--check-season-transitions` shows pending activations
- [ ] Output is human-readable

**Estimated scope**: S (add to existing cli.py)

---

### Task 5: Integrate with daily sync

**File**: `scripts/daily_sync.py` (or similar)

Add automatic detection to the daily sync process:
1. Run `detect_pending_transitions` at start of daily sync
2. Auto-activate if confidence is high (e.g., league season ended + new season data available)
3. Flag for manual review if uncertain

**Acceptance criteria**:
- [ ] Daily sync checks for pending transitions
- [ ] Clear logging of what was/wasn't auto-activated
- [ ] Manual override flag available

**Estimated scope**: M (1 script)

---

### Task 6: Write tests

**File**: `tests/test_season_activation.py`

**Acceptance criteria**:
- [ ] Test `get_current_season` for various league types
- [ ] Test `activate_season` creates correct mappings
- [ ] Test `activate_season` is idempotent
- [ ] Test `detect_pending_transitions` for calendar vs cross-year

**Estimated scope**: M (1 test file)

---

### Task 7: Verify with European leagues 2025/2026

Use the new system to activate:
- Premier League (external_id=39) → season 2025
- Bundesliga (external_id=78) → season 2025  
- La Liga (external_id=140) → season 2025

**Acceptance criteria**:
- [ ] All three leagues activated successfully
- [ ] Can query matches for new season
- [ ] Prediction pipeline works with new season data

**Estimated scope**: S (manual verification)

---

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| Keep legacy `LeagueORM.season` for backward compat | Don't break existing queries during migration |
| Canonical league is source of truth for "current season" | Single source of truth for UI and business logic |
| Idempotent activation | Safe to retry, no partial state |
| Season type stored once on canonical league | Avoids inconsistency |

## Open Questions

1. Should we auto-migrate existing `LeagueORM.season` → `CanonicalLeague.current_season`?
2. How to handle leagues that skip seasons (e.g., World Cup year)?
3. Should season activation trigger re-calculation of historical xG?

## Checkpoints

### After Tasks 1-2 (Service)
- [ ] Type checking passes
- [ ] Service interface is stable (won't need refactoring for Task 3)

### After Tasks 3-4 (Use Case + CLI)
- [ ] Can activate a season via CLI
- [ ] Error handling for invalid league/season

### After Tasks 5-6 (Integration + Tests)
- [ ] All tests pass
- [ ] Daily sync can detect pending transitions

### Final
- [ ] European leagues 2025/2026 activated and working
- [ ] Prediction pipeline verified end-to-end
