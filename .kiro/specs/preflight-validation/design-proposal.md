# Preflight Validation System — Design Proposal

Author: data-platform-architect agent
Date: 2026-04-01

---

## 1. Error Taxonomy

### Category A: Auto-Correctable (fix and continue)

| Error | Detection | Auto-Fix |
|-------|-----------|----------|
| Match missing team_id (NULL) | `home_team_id IS NULL` | Resolve from API-Football `/fixtures?id=X`, create team_external_mapping |
| League missing external mapping | `NOT EXISTS in league_external_mappings` | Create from `leagues.external_id` |
| Match date stale (rescheduled) | API date != DB date | Update `matches.fecha` from API |
| Match missing league context | `leagues.competition_type IS NULL` | Classify with `CompetitiveContextClassifier` |

### Category B: Requires Sync (needs API call, then auto-fix)

| Error | Detection | Action |
|-------|-----------|--------|
| New competition not in DB | Fixture references unknown league | Run `sync_new_competition.py --league-id X --season Y` |
| Team has 0 historical matches | `COUNT(FT matches) = 0` for team_id | Backfill historical fixtures for that league |
| Team has <5 matches (insufficient for xG) | `COUNT(FT) < 5` | Flag as low-confidence, still process |

### Category C: Requires Human (cannot auto-fix)

| Error | Detection | Action |
|-------|-----------|--------|
| Team exists in multiple leagues with different IDs | Duplicate team_external_mappings | Log incident, skip match |
| API returns no odds for fixture | `/odds?fixture=X` returns empty | Log, cannot fix |
| Match has conflicting data (goals but status NS) | Integrity check | Log incident |

---

## 2. Preflight Validation Design

### New Stage: PASO 0-PRE (Preflight)

Runs BEFORE the current PASO 0A. Operates on all NS matches for today.

```
PASO 0-PRE: PREFLIGHT VALIDATION
  |
  +-- Check 1: All matches have team_ids
  |     -> Auto-fix: resolve from API
  |
  +-- Check 2: All leagues have external mappings
  |     -> Auto-fix: create from leagues.external_id
  |
  +-- Check 3: All leagues have competitive context
  |     -> Auto-fix: classify with CompetitiveContextClassifier
  |
  +-- Check 4: Match dates are current (not stale)
  |     -> Auto-fix: update from API
  |
  +-- Check 5: Teams have sufficient historical data
  |     -> Flag: low-confidence if <5 FT matches
  |     -> Escalate: if 0 FT matches, suggest sync
  |
  +-- Check 6: Unknown competitions detected
  |     -> Escalate: print sync command
  |
  +-- Summary: X matches ready, Y auto-fixed, Z need attention
```

### Function Signature

```python
async def run_preflight_validation(
    db: DatabaseManager,
    api: APIClient,
    target_date: date,
) -> PreflightResult:
    """
    Returns:
        PreflightResult with:
            - ready_matches: list of match_ids ready to process
            - auto_fixed: list of (match_id, fix_type, details)
            - needs_attention: list of (match_id, issue_type, details)
            - blocked: list of (match_id, reason)
    """
```

---

## 3. Database Schema for Incidents

```sql
CREATE TABLE IF NOT EXISTS match_readiness (
    id SERIAL PRIMARY KEY,
    match_id UUID NOT NULL REFERENCES matches(id),
    check_date DATE NOT NULL,
    
    -- Readiness status
    is_ready BOOLEAN NOT NULL DEFAULT FALSE,
    
    -- Individual checks
    has_team_ids BOOLEAN DEFAULT FALSE,
    has_league_mapping BOOLEAN DEFAULT FALSE,
    has_league_context BOOLEAN DEFAULT FALSE,
    has_sufficient_history BOOLEAN DEFAULT FALSE,
    home_ft_count INTEGER DEFAULT 0,
    away_ft_count INTEGER DEFAULT 0,
    date_is_current BOOLEAN DEFAULT FALSE,
    
    -- Actions taken
    auto_fixes_applied TEXT[],  -- e.g. ['team_id_resolved', 'date_updated']
    
    -- Issues found
    issues TEXT[],  -- e.g. ['no_historical_data_home', 'league_mapping_missing']
    
    -- Metadata
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    UNIQUE(match_id, check_date)
);

CREATE INDEX idx_readiness_date ON match_readiness(check_date);
CREATE INDEX idx_readiness_ready ON match_readiness(check_date, is_ready);
```

This table serves as:
- Audit trail of what was checked and when
- Quick lookup for "what failed today"
- Historical data for tracking data quality trends

---

## 4. Auto-Correction Rules

### Rule 1: Missing team_id
```python
# Trigger: match.home_team_id IS NULL or match.away_team_id IS NULL
# Fix: Query API /fixtures?id=<external_id>, get teams.home.id and teams.away.id
# Then: Resolve UUID from team_external_mappings or create new mapping
# Already implemented in: scripts/fix_ns_team_ids.py
```

### Rule 2: Missing league_external_mapping
```python
# Trigger: league has no row in league_external_mappings
# Fix: INSERT INTO league_external_mappings using leagues.external_id
# Already implemented in: scripts/fix_league_mappings.py
```

### Rule 3: Missing league context
```python
# Trigger: leagues.competition_type IS NULL
# Fix: Classify with CompetitiveContextClassifier using API /leagues?id=X
# Already implemented in: scripts/backfill_league_context.py
```

### Rule 4: Stale match date
```python
# Trigger: API fixture date != DB match fecha
# Fix: UPDATE matches SET fecha = api_date
# Already implemented in: sync_calendars.py (recently fixed)
```

### Rule 5: Insufficient history (0 FT matches)
```python
# Trigger: team has 0 FT matches in any national_team league
# Fix: Run sync_new_competition for the league
# Semi-auto: print the command, let operator confirm
```

---

## 5. Integration Strategy

### Approach: Embedded in predict (automatic, invisible to operator)

The preflight runs as the FIRST internal step of `py cli.py predict`, before any xG calculation or odds fetching. The operator's workflow stays exactly the same:

```bash
py cli.py sync --update-results
py cli.py predict --high-confidence
py cli.py performance
```

No new commands. No extra steps.

### How it works inside predict

```
py cli.py predict
  |
  +-- PASO 0-PRE: PREFLIGHT (new, automatic)
  |     -> Run all readiness checks on today's NS matches
  |     -> Auto-fix what can be fixed (team_ids, mappings, dates, context)
  |     -> Classify matches as READY / LOW_CONFIDENCE / BLOCKED
  |     -> Register results in match_readiness table
  |     -> Print summary: "X ready, Y auto-fixed, Z blocked"
  |     -> Filter: only READY matches continue to next steps
  |
  +-- PASO 0A: Validation (existing, now operates on pre-filtered matches)
  +-- PASO 0B: Sync calendars (existing)
  +-- PASO 0C: Ghost cleanup (existing)
  +-- PASO 0D: Team ID resolution (existing, now mostly redundant)
  +-- PASO 1+: Odds, xG, picks (existing, only processes READY matches)
```

### Optional diagnostic mode

For debugging, an optional standalone command may exist:

```bash
py cli.py preflight  # diagnostic only, does not generate picks
```

This is NOT required for daily operation. It exists only for investigation.

### Tradeoffs

| Aspect | Embedded (chosen) | Separate command |
|--------|-------------------|-----------------|
| Operator simplicity | Same 3 commands | 4th command required |
| API calls | Adds ~10-30 calls to predict | Separate API budget |
| Execution time | Predict takes ~30s longer | Two separate runs |
| Failure isolation | Preflight failure blocks predict | Independent |
| Data freshness | Always current | Could be stale |

The tradeoff is that predict takes slightly longer, but the operator experience stays simple and data is always fresh.

---

## 6. Critical Assessment of Current Design

### What's fundamentally wrong

1. **Detection happens at consumption time, not at ingestion time.** When `sync_calendars` creates a match without team_ids, that's the moment the problem should be flagged — not 12 hours later when predict runs.

2. **No readiness gate.** The predict pipeline processes ALL NS matches regardless of data quality. There's no concept of "this match is ready to be predicted" vs "this match has data gaps."

3. **Auto-fixes are scattered across one-off scripts.** `fix_ns_team_ids.py`, `fix_league_mappings.py`, `fix_premature_prematch_odds.py` — these are manual scripts that solve problems that should be prevented or auto-fixed at sync time.

4. **sync_calendars creates incomplete entities.** It creates matches without team_ids, without league context, sometimes without correct dates. The entity is born broken and needs fixing later.

### Structural changes to prevent problems

1. **sync_calendars should create complete entities or not create them at all.** If it can't resolve team_ids, it should flag the match as `status='PENDING_DATA'` instead of `NS`.

2. **A readiness check should be a first-class concept.** Every match should have a readiness score before predict touches it.

3. **The preflight should consolidate all the fix scripts into one automated pass.** Instead of 5 separate scripts, one preflight that runs all checks and fixes in sequence.

---

## Implementation Priority

1. **Phase 1 (immediate):** Create `match_readiness` table + preflight function embedded in predict workflow
2. **Phase 2 (consolidation):** Merge existing PASO 0A/0C/0D into preflight (they become redundant)
3. **Phase 3 (future):** Move auto-fixes into sync_calendars so matches are born complete

### Phase 1 deliverable

After Phase 1, running `py cli.py predict` will:
- Automatically run preflight checks on all NS matches for today
- Auto-fix missing team_ids, league mappings, stale dates, missing context
- Skip blocked matches with clear message
- Only process READY matches through xG/odds/picks pipeline
- Print readiness summary at the start
- Register all checks in match_readiness table

The operator workflow stays: sync -> predict -> performance. Nothing changes.
