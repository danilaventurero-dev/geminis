# Project Structure

## Directory Organization

predi/
├── cli.py # Single entry point of the system
│
├── src/
│ ├── presentation/ # Presentation layer (CLI)
│ │ └── cli/ # CLI commands
│ │
│ ├── application/ # Application layer (use cases)
│ │ ├── sync/ # Data synchronization
│ │ ├── prediction/ # Pick generation
│ │ └── performance/ # Metrics and reporting
│ │
│ ├── domain/ # Domain layer (business logic)
│ │ ├── models/ # Domain entities
│ │ ├── services/ # Domain services
│ │ └── repositories/ # Repository interfaces
│ │
│ ├── infrastructure/ # Infrastructure layer (adapters)
│ │ ├── database/ # Database access
│ │ └── api/ # External API clients
│ │
│ ├── backtest/ # Model backtesting (isolated from runtime)
│ ├── workflow/ # Process orchestration
│ └── [other modules]
│
├── .kiro/
│ └── steering/
│
└── .vscode/


---

## Architecture Rules (Critical)

The system follows **Hexagonal Architecture (Ports & Adapters)** with strict boundaries.

### Domain (Core)

- Contains pure business logic
- Defines core models and statistical logic
- Declares repository interfaces

❌ Must NOT:
- access databases
- call external APIs
- depend on infrastructure or frameworks
- contain CLI or workflow logic

---

### Application (Use Cases)

- Orchestrates domain services
- Defines execution flows (use cases)

❌ Must NOT:
- implement statistical logic (Poisson, calibration, etc.)
- access infrastructure directly
- mix responsibilities across layers

---

### Infrastructure (Adapters)

- Implements domain interfaces
- Handles database, APIs, and external systems

❌ Must NOT:
- contain business decisions
- implement model logic
- alter statistical outputs

---

### Presentation

- Handles user interaction (CLI)
- Delegates all logic to application layer

❌ Must NOT:
- contain business logic
- access domain or infrastructure directly

---

## Core Pipeline Mapping

The system pipeline must map to layers as follows:

| Pipeline Stage        | Layer              |
|----------------------|-------------------|
| Data ingestion       | Infrastructure    |
| xG estimation        | Domain (services) |
| Probability model    | Domain (services) |
| Calibration          | Domain (services) |
| Pick selection       | Domain (services) |
| Orchestration        | Application       |
| Persistence          | Infrastructure    |

### Rules

- All statistical logic lives in Domain
- Application orchestrates but does not calculate
- Infrastructure provides data but does not interpret it

Breaking this mapping is a critical design error.

---

## Conventions

### File Organization

- CLI Commands → one file per command in `src/presentation/cli/`
- Use Cases → one file per use case in `src/application/`
- Domain Services → business logic in `src/domain/services/`
- Repositories → implementations in `src/infrastructure/database/`

---

### Naming Conventions

- CLI Commands → `{name}_command.py`
- Use Cases → `{name}_use_case.py`
- Services → `{name}_service.py`
- Repositories → `{name}_repository.py`

- Classes → PascalCase
- Functions → snake_case

---

## Dependency Flow
Presentation → Application → Domain ← Infrastructure


### Rules

- Domain depends on nothing
- Application depends on Domain
- Infrastructure depends on Domain (implements interfaces)
- Presentation depends on Application

---

## Critical Anti-Patterns

Strictly avoid:

- statistical logic inside Application layer
- business logic inside Infrastructure layer
- database queries containing decision logic
- mixing multiple pipeline stages in a single module
- calibration logic outside Domain
- hidden coupling between layers

---

## Module Responsibilities

### backtest/

- Isolated from runtime pipeline
- Uses historical data
- Must not affect live prediction flow

---

### workflow/

- Orchestrates execution (jobs, pipelines)
- Coordinates processes
- Must not define business logic

---

## Structural Change Rules

Before modifying structure:

1. Define the problem clearly
2. Evaluate if it fits an existing layer
3. Avoid creating new modules without strong justification
4. Preserve separation of concerns
5. Document changes affecting multiple layers

---

## Configuration Files

- `.vscode/settings.json` → Editor and Kiro configuration  
- `.kiro/steering/` → AI guidance documents  
- `.env` → Environment variables (API keys, DB config)  
- `pyproject.toml` → Python configuration and dependencies  