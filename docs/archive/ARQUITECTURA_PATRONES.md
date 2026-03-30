# Arquitectura con Patrones de Diseño

## 🎯 Patrones Aplicados

### 1. **Hexagonal Architecture (Ports & Adapters)**
Separar lógica de negocio de infraestructura

### 2. **Repository Pattern**
Abstraer acceso a datos

### 3. **Service Layer Pattern**
Encapsular lógica de negocio

### 4. **Command Pattern**
CLIs como comandos ejecutables

## 📁 Estructura Hexagonal

```
predi/
├── src/
│   ├── domain/                   # Lógica de negocio (core)
│   │   ├── models/
│   │   │   ├── match.py
│   │   │   ├── pick.py
│   │   │   └── odds.py
│   │   │
│   │   ├── services/
│   │   │   ├── xg_calculator.py
│   │   │   ├── value_detector.py
│   │   │   └── pick_selector.py
│   │   │
│   │   └── repositories/         # Interfaces (ports)
│   │       ├── match_repository.py
│   │       ├── pick_repository.py
│   │       └── odds_repository.py
│   │
│   ├── infrastructure/           # Implementaciones (adapters)
│   │   ├── database/
│   │   │   ├── postgres_match_repository.py
│   │   │   ├── postgres_pick_repository.py
│   │   │   └── database_manager.py
│   │   │
│   │   ├── api/
│   │   │   ├── api_football_client.py
│   │   │   └── the_odds_api_client.py
│   │   │
│   │   └── config/
│   │       └── settings.py
│   │
│   ├── application/              # Casos de uso
│   │   ├── sync/
│   │   │   ├── sync_league_use_case.py
│   │   │   └── update_results_use_case.py
│   │   │
│   │   ├── prediction/
│   │   │   ├── generate_picks_use_case.py
│   │   │   └── calculate_xg_use_case.py
│   │   │
│   │   ├── performance/
│   │   │   └── calculate_metrics_use_case.py
│   │   │
│   │   └── backtest/
│   │       └── run_backtest_use_case.py
│   │
│   └── presentation/             # Interfaces (CLI, API)
│       └── cli/
│           ├── sync_command.py
│           ├── predict_command.py
│           ├── performance_command.py
│           └── backtest_command.py
│
└── cli.py                        # Entry point
```

## 🔧 Patrones por Capa

### Domain Layer (Núcleo)
**Patrón:** Domain-Driven Design (DDD)
- Entities: Match, Pick, Odds
- Value Objects: Edge, Probability, Stake
- Domain Services: XGCalculator, ValueDetector

### Application Layer (Casos de Uso)
**Patrón:** Use Case Pattern
- Cada caso de uso = 1 operación del sistema
- Orquesta domain services y repositories
- Sin dependencias de infraestructura

### Infrastructure Layer (Adaptadores)
**Patrón:** Adapter Pattern
- Implementa interfaces del domain
- Maneja detalles técnicos (DB, APIs)
- Fácil de reemplazar

### Presentation Layer (CLI)
**Patrón:** Command Pattern
- Cada comando = 1 acción del usuario
- Delega a use cases
- Maneja input/output

## 📋 Ejemplo: Generate Picks

### 1. Domain (Lógica de Negocio)
```python
# domain/services/value_detector.py
class ValueDetector:
    def detect_value_bets(self, match, odds, xg):
        # Lógica pura, sin dependencias
        pass
```

### 2. Application (Caso de Uso)
```python
# application/prediction/generate_picks_use_case.py
class GeneratePicksUseCase:
    def __init__(self, match_repo, odds_repo, pick_repo, 
                 xg_calculator, value_detector):
        self.match_repo = match_repo
        self.odds_repo = odds_repo
        self.pick_repo = pick_repo
        self.xg_calculator = xg_calculator
        self.value_detector = value_detector
    
    async def execute(self, date, leagues):
        matches = await self.match_repo.get_by_date(date)
        for match in matches:
            odds = await self.odds_repo.get_by_match(match.id)
            xg = self.xg_calculator.calculate(match)
            picks = self.value_detector.detect(match, odds, xg)
            await self.pick_repo.save(picks)
```

### 3. Infrastructure (Adaptador)
```python
# infrastructure/database/postgres_pick_repository.py
class PostgresPickRepository(PickRepository):
    async def save(self, picks):
        # Implementación específica de PostgreSQL
        pass
```

### 4. Presentation (CLI)
```python
# presentation/cli/predict_command.py
class PredictCommand:
    def __init__(self, use_case: GeneratePicksUseCase):
        self.use_case = use_case
    
    async def run(self, args):
        await self.use_case.execute(args.date, args.leagues)
```

## 🎯 Ventajas

1. **Testeable:** Domain sin dependencias externas
2. **Mantenible:** Cambios aislados por capa
3. **Escalable:** Fácil agregar features
4. **Comprensible:** Estructura clara y estándar

## 📝 Dependency Injection

```python
# cli.py (Entry point)
def main():
    # Infrastructure
    db = DatabaseManager(config)
    api = APIFootballClient(config)
    
    # Repositories
    match_repo = PostgresMatchRepository(db)
    pick_repo = PostgresPickRepository(db)
    
    # Domain Services
    xg_calc = XGCalculator()
    value_det = ValueDetector()
    
    # Use Cases
    generate_picks = GeneratePicksUseCase(
        match_repo, pick_repo, xg_calc, value_det
    )
    
    # Commands
    predict_cmd = PredictCommand(generate_picks)
    
    # Execute
    predict_cmd.run(args)
```

## 🔄 Flujo de Datos

```
CLI → Command → Use Case → Domain Service → Repository → DB/API
                    ↓
                 Domain Models
```

## 📚 Referencias

- Hexagonal Architecture: Alistair Cockburn
- Clean Architecture: Robert C. Martin
- Domain-Driven Design: Eric Evans
