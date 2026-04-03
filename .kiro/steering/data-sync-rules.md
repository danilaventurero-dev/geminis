---
inclusion: always
---

# Data Synchronization Rules

## Scope

These rules define the current production ingestion constraints and must be respected by all synchronization flows.

They do not replace future canonical data modeling decisions, but they must be followed for all current data ingestion and processing.

---

## Core Principles

### 1. Current Source of Truth (Production Constraint)

**API-Football is currently the ONLY active data source for entity creation and synchronization.**

- All matches, teams, and leagues are created from API-Football
- No other provider is allowed to create entities in the system
- Additional sources may be introduced in the future, but must follow canonical mapping rules

### 2. Timezone Handling

**The database ALWAYS stores timestamps in UTC.**

All queries and filters must use Chile-local time converted to UTC ranges.

```python
# CORRECT
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

today_chile = get_chile_today()
start_utc, end_utc = get_chile_day_range_utc(today_chile)

query = text("""
    SELECT * FROM matches 
    WHERE fecha >= :start_utc AND fecha <= :end_utc
""")
```

```python
# INCORRECT
today = date.today()  # Server date, not Chile
query = text("SELECT * FROM matches WHERE fecha::date = :today")
```

### 3. External ID Mapping (Critical)

**ALL external identifiers must be mapped through structured mapping logic.**

- Never rely on team or league names for matching
- Always use `ExternalIdMapper`
- Always check for existing mappings before creating entities

This is mandatory to prevent duplication and inconsistent identities.

### 4. Canonical Identity vs Provider Data

**Provider data must be preserved, but must NOT define system identity.**

- API-Football names must be stored exactly as received
- Do NOT modify, translate, or normalize provider names
- Provider names are NOT reliable identifiers
- Canonical entities (future) must be independent from provider naming

This ensures compatibility with multi-source ingestion in the future.

### 5. No Hardcoded Mapping Logic

**Mapping must NEVER be implemented with hardcoded conditions.**

Always use structured mapping tables and services.

### 6. API Efficiency (Critical)

**API calls are a limited resource. Every script and feature must minimize API usage.**

Rules:
- Prefer bulk endpoints over individual lookups (e.g., `/teams?league=X` instead of `/teams?search=name` per team)
- Cache API responses when possible
- Never loop over hundreds of entities making individual API calls
- Batch operations: get all teams for a league in 1 call, then process locally
- Preflight auto-fixes should use at most 1 API call per match, not per team
- Scripts that need to fix many records must use bulk strategies first, API as last resort

Example — fixing team mappings:
```
WRONG: for each team -> call /teams?search=name (685 calls)
RIGHT: for each league -> call /teams?league=X&season=Y (15 calls) -> match locally
```

### 7. The Odds API Status

**The Odds API is currently disabled due to data inconsistency issues.**

- It caused duplicate matches and inconsistent team identities
- It must NOT be used for entity creation
- It may be reintroduced only under a canonical mapping model

---

## Architecture Alignment

### Layer Structure (Hexagonal Architecture)

```
Presentation -> Application -> Domain <- Infrastructure
```

### Responsibilities

- **Infrastructure** retrieves raw provider data
- **Domain** defines identity, mapping logic, and validation rules
- **Application** orchestrates synchronization flow
- **Presentation** triggers execution only

---

## Synchronization Flow

### Match Synchronization (API-Football)

```python
async def sync_matches_from_api_football():
    fixtures = await api_football.get_fixtures(league_id, season)
    
    for fixture in fixtures:
        fixture_season = fixture['league']['season']
        fixture_league_id = fixture['league']['id']
        
        if fixture_season != expected_season:
            continue
        if fixture_league_id != expected_league_id:
            continue
        
        match_id = await dedup_service.get_or_create_match_from_api_football(
            api_football_id=fixture['fixture']['id'],
            match_data=fixture
        )
```

### Match Retrieval Constraint

`MatchRetriever` must ONLY return matches that:
- Have valid API-Football mappings
- Exist in `match_external_mappings`

This avoids processing orphan or inconsistent data.

### Duplicate Prevention (Critical)

```python
internal_id = await mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    external_id=api_football_id
)

if internal_id:
    await update_match(internal_id, data)
else:
    internal_id = await create_match(data)
    await mapper.create_mapping(...)
```

Rules:
- Always check mapping BEFORE creating entities
- Always create mapping AFTER entity creation
- Never create entities without mapping

---

## Module Consistency Rules

The following modules must ALL follow these rules:

- **CLI** (`cli.py`, `src/presentation/cli/`)
- **Workflow** (`workflow_con_odds_automaticas.py`)
- **Auto Update** (`auto_update_system.py`)

Required behavior:
- Use `get_chile_day_range_utc()` for all date filtering
- Use `ExternalIdMapper` for identity resolution
- Use API-Football as the only entity source
- Respect mapping and deduplication rules
- Respect architecture boundaries

---

## New Competition Onboarding

To add a new competition, use the automated script:

```bash
# Discover competitions not yet in DB
py scripts/sync_new_competition.py --discover-tomorrow

# Sync end-to-end (league + history + team_ids + mappings)
py scripts/sync_new_competition.py --league-id <ID> --season <SEASON>
```

This handles: league creation, context classification, historical fixture import, team UUID resolution, and external mapping creation.

---

## Data Integrity Risks

The system is highly sensitive to:

- Inconsistent team or league identities
- Duplicate matches from multiple sources
- Incorrect timezone filtering
- Missing or broken mappings
- Name-based matching logic
- Rescheduled matches with stale dates in DB

### Risk Handling Rules

- Never trust names as identifiers
- Always validate mappings before processing
- Reject ambiguous or incomplete mappings
- Prefer missing data over incorrect identity
- Sync must update both status AND date for existing matches

---

## Implementation Checklist

Before implementing any sync logic:

- Am I using API-Football as the source?
- Am I checking mappings before creating entities?
- Am I using ExternalIdMapper correctly?
- Am I preventing duplicate entities?
- Am I using correct timezone conversion?
- Am I avoiding name-based matching?
- Am I respecting architecture boundaries?
- Does sync update both status AND date?

---

## Future Compatibility (Important)

This system is expected to evolve into:

- Multi-provider ingestion
- Canonical entity model (teams, leagues)
- Structured alias and mapping tables

All current implementations must avoid blocking this evolution.
