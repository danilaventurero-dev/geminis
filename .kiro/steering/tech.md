# Technology Stack

## Build System

- **Python:** 3.9+
- **Package Manager:** pip
- **Virtual Environment:** venv

## Languages & Frameworks

- **Python 3.9+:** Lenguaje principal
- **AsyncIO:** Programación asíncrona
- **SQLAlchemy:** ORM para PostgreSQL
- **Structlog:** Logging estructurado

## Key Libraries

- **Database:** SQLAlchemy, asyncpg, psycopg2
- **HTTP:** aiohttp (cliente API asíncrono)
- **Data:** pandas, numpy
- **Math:** scipy (distribuciones estadísticas)
- **Testing:** pytest, hypothesis
- **Environment:** python-dotenv

## Development Environment

- IDE: Visual Studio Code with Kiro AI assistant
- MCP: Disabled (configured in .vscode/settings.json)
- Database: PostgreSQL 14+
- Python: 3.9+

## Common Commands

### Setup
```bash
# Instalar dependencias
pip install -r requirements.txt

# Configurar variables de entorno
cp .env.example .env
# Editar .env con tus credenciales
```

### Run (Nuevo CLI Unificado)
```bash
# Generar picks del día
py cli.py predict --high-confidence

# Actualizar resultados
py cli.py sync --update-results

# Ver performance
py cli.py performance

# Ejecutar backtest
py cli.py backtest --config conservative
```

### Run (Scripts Legacy - Siguen funcionando)
```bash
# Generar picks
py workflow_con_odds_automaticas.py --high-confidence

# Actualizar resultados
py auto_update_system.py

# Ver performance
py view_performance.py
```

### Test
```bash
# Ejecutar tests
pytest

# Con coverage
pytest --cov=src

# Tests específicos
pytest tests/test_xg_calculator.py
```

### Database
```bash
# Conectar a PostgreSQL
psql -h localhost -U postgres -d sports_betting

# Backup
pg_dump -h localhost -U postgres sports_betting > backup.sql

# Restore
psql -h localhost -U postgres sports_betting < backup.sql
```

## Architecture Patterns

- **Hexagonal Architecture:** Separación de capas (Domain, Application, Infrastructure, Presentation)
- **Repository Pattern:** Abstracción de acceso a datos
- **Service Layer Pattern:** Encapsulación de lógica de negocio
- **Command Pattern:** CLIs como comandos ejecutables

## Pipeline de Produccion (FROZEN)

### Version: Pipeline D — Calibracion + Contexto (Filtro)
Validado con backtest comparativo sobre 65 picks resueltos.

**Flujo:**
```
Poisson -> p_raw -> Calibracion (over_global) -> p_cal -> Edge -> Filtro contextual -> Pick
```

**Reglas FROZEN (no modificar sin backtest comparativo):**
- LambdaConfig V2.0.0 — sin cambios
- Dixon-Coles deshabilitado (rho=0.0)
- Calibracion: solo `over_global` activo (min_samples_specific=50, min_samples_global=30)
- Under: usa raw (under_global N=20 < 30)
- Contexto: actua SOLO como filtro de decision, NO modifica probabilidades
- confidence_penalty = 1.0 siempre (sin penalty multiplicativo)
- Thresholds por contexto: league=0.08, cup_domestic=0.10, cup_international=0.10, qualifier=0.12, friendly=excluido
- Sanity checks en calibradores: rechaza si rango colapsado o Brier peor que raw

**Resultados backtest (D vs alternativas):**
- D: 19 picks, HR 52.6%, ROI +11.11%
- B (cal sola): 17 picks, HR 47.1%, ROI +4.06%
- C (cal+penalty): 17 picks, HR 47.1%, ROI -4.82%
- A (raw): 45 picks, HR 44.4%, ROI -5.62%

**Auto-retrain calibradores:**
- Cada 30 picks resueltos nuevos (via sync --update-results, PASO 5)
- min_samples: 50 especificos, 30 globales
- Comando manual: `py scripts/train_calibrators.py --min-samples 50 --min-samples-global 30`
