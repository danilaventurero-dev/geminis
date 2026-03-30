# Project Structure

## Directory Organization

```
predi/
├── cli.py                        # Punto de entrada único del sistema
│
├── src/
│   ├── presentation/             # Capa de presentación (CLI)
│   │   └── cli/                  # Comandos CLI
│   │
│   ├── application/              # Capa de aplicación (casos de uso)
│   │   ├── sync/                 # Sincronización de datos
│   │   ├── prediction/           # Generación de picks
│   │   └── performance/          # Métricas y reportes
│   │
│   ├── domain/                   # Capa de dominio (lógica de negocio)
│   │   ├── models/               # Entidades del dominio
│   │   ├── services/             # Servicios de dominio
│   │   └── repositories/         # Interfaces de repositorios
│   │
│   ├── infrastructure/           # Capa de infraestructura (adaptadores)
│   │   ├── database/             # Acceso a base de datos
│   │   └── api/                  # Clientes de APIs externas
│   │
│   ├── backtest/                 # Módulo de backtest
│   ├── workflow/                 # Módulo de workflow
│   └── [otros módulos existentes]
│
├── .kiro/                        # Configuración de Kiro AI
│   └── steering/                 # Documentos de guía
│
└── .vscode/                      # Configuración de VSCode
```

## Conventions

### File Organization

- **CLI Commands:** Un archivo por comando en `src/presentation/cli/`
- **Use Cases:** Un archivo por caso de uso en `src/application/`
- **Domain Services:** Lógica de negocio pura en `src/domain/services/`
- **Repositories:** Implementaciones en `src/infrastructure/database/`

### Naming Conventions

- **Comandos CLI:** `{nombre}_command.py` (ej: `predict_command.py`)
- **Casos de uso:** `{nombre}_use_case.py` (ej: `generate_picks_use_case.py`)
- **Servicios:** `{nombre}_service.py` (ej: `xg_calculator_service.py`)
- **Repositorios:** `{nombre}_repository.py` (ej: `match_repository.py`)
- **Clases:** PascalCase (ej: `PredictCommand`, `GeneratePicksUseCase`)
- **Funciones:** snake_case (ej: `calculate_expected_goals`)

### Module Structure

El sistema sigue **Hexagonal Architecture (Ports & Adapters)**:

1. **Domain:** Lógica de negocio pura, sin dependencias externas
2. **Application:** Orquesta domain services y repositories
3. **Infrastructure:** Implementa interfaces del domain (DB, APIs)
4. **Presentation:** Interfaces de usuario (CLI, API futura)

### Dependency Flow

```
Presentation → Application → Domain ← Infrastructure
```

- Presentation depende de Application
- Application depende de Domain
- Infrastructure depende de Domain (implementa interfaces)
- Domain NO depende de nadie (núcleo puro)

## Configuration Files

- `.vscode/settings.json` - VSCode and Kiro settings
- `.kiro/steering/` - AI assistant guidance documents
- `.env` - Variables de entorno (API keys, DB config)
- `pyproject.toml` - Configuración de Python y dependencias
