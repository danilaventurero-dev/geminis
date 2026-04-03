# Technology Stack

## Build System

- **Python:** 3.9+
- **Package Manager:** pip
- **Virtual Environment:** venv

## Languages & Frameworks

- **Python 3.9+:** Main language
- **AsyncIO:** Asynchronous execution model
- **SQLAlchemy:** ORM for PostgreSQL
- **Structlog:** Structured logging

## Key Libraries

- **Database:** SQLAlchemy, asyncpg, psycopg2
- **HTTP:** aiohttp (async API client)
- **Data:** pandas, numpy
- **Math:** scipy (statistical distributions)
- **Testing:** pytest, hypothesis
- **Environment:** python-dotenv

## Development Environment

- IDE: Visual Studio Code with Kiro AI assistant
- MCP: Disabled (configured in .vscode/settings.json)
- Database: PostgreSQL 14+
- Python: 3.9+

## Execution Model (Critical)

The system operates as:

- CLI-driven batch system
- Asynchronous IO for external calls (APIs, DB)
- Deterministic execution for model calculations
- Reproducible runs (same inputs → same outputs)

### Rules

- IO operations must be async
- CPU-heavy calculations must not block the event loop
- Side effects must be explicit and controlled
- Execution must be traceable through logs

## Architecture Patterns

- **Hexagonal Architecture:** Layer separation (Domain, Application, Infrastructure, Presentation)
- **Repository Pattern:** Data access abstraction
- **Service Layer Pattern:** Business logic encapsulation
- **Command Pattern:** CLI commands

## Core Pipeline Mapping

Pipeline stages must map to implementation layers:

| Stage                  | Implementation |
|------------------------|---------------|
| Data ingestion         | infrastructure/api |
| Data persistence       | infrastructure/database |
| xG calculation         | domain/services |
| Poisson model          | domain/services |
| Calibration            | domain/services |
| Edge calculation       | domain/services |
| Pick selection         | domain/services |
| Orchestration          | application |
| Execution (CLI)        | presentation |

### Rules

- Statistical logic is restricted to Domain
- Application orchestrates only
- Infrastructure provides data, not decisions
- CLI must remain thin

## Technical Rules (Critical)

- Domain must not depend on SQLAlchemy or external APIs
- Infrastructure must not implement business logic
- Application must not implement statistical calculations
- Async must be used for all IO-bound operations
- Avoid mixing sync and async code paths
- Model calculations must remain deterministic
- Logging must be structured and consistent

## Pipeline de Produccion (FROZEN)

### Version: Pipeline D — Calibration + Context (Filter)

Validated with backtest over 65 resolved picks.

**Flow:**

    Poisson -> p_raw -> Calibration (over_global) -> p_cal -> Edge -> Context filter -> Pick

### FROZEN Rules (do not modify without backtest)

- LambdaConfig V2.0.0 — no changes
- Dixon-Coles disabled (rho=0.0)
- Calibration: only `over_global` active (min_samples_specific=50, min_samples_global=30)
- Under uses raw (under_global N=20 < 30)
- Context acts ONLY as decision filter, does NOT modify probabilities
- confidence_penalty = 1.0 (no multiplicative penalty)
- Context thresholds:
  - league = 0.08
  - cup_domestic = 0.10
  - cup_international = 0.10
  - qualifier = 0.12
  - friendly = excluded
- Calibration sanity checks:
  - reject if collapsed range
  - reject if Brier worse than raw

### Backtest Results (D vs alternatives)

- D: 19 picks, HR 52.6%, ROI +11.11%
- B (cal only): 17 picks, HR 47.1%, ROI +4.06%
- C (cal + penalty): 17 picks, HR 47.1%, ROI -4.82%
- A (raw): 45 picks, HR 44.4%, ROI -5.62%

### Auto-retrain Calibration

- Trigger: every 30 new resolved picks
- min_samples: 50 specific, 30 global

Manual command:

    py scripts/train_calibrators.py --min-samples 50 --min-samples-global 30

## Common Commands

### Setup

    pip install -r requirements.txt
    cp .env.example .env

### Run (Unified CLI)

    py cli.py predict --high-confidence
    py cli.py sync --update-results
    py cli.py performance
    py cli.py backtest --config conservative

### Legacy Scripts (still supported)

    py workflow_con_odds_automaticas.py --high-confidence
    py auto_update_system.py
    py view_performance.py

### Test

    pytest
    pytest --cov=src
    pytest tests/test_xg_calculator.py

### Database

    psql -h localhost -U postgres -d sports_betting
    pg_dump -h localhost -U postgres sports_betting > backup.sql
    psql -h localhost -U postgres sports_betting < backup.sql

## Critical Anti-Patterns

Avoid:

- statistical logic outside Domain
- mixing sync/async execution
- hidden side effects in pipeline
- modifying pipeline without versioning
- embedding business logic in SQL queries
- bypassing calibration layer