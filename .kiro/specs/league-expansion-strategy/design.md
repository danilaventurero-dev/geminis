# Documento de Diseño — Estrategia de Expansión de Ligas

## Visión General

Este diseño extiende el sistema existente con una capa ligera de exploración de ligas. No es un subsistema nuevo — es una extensión natural del flujo actual de sincronización y generación de picks.

La idea central: reutilizar `sync_new_competition.py` para incorporar ligas, generar picks sandbox con el Pipeline D existente, y calcular scorecards simples sobre los datos generados. El analista revisa los datos y decide manualmente.

### Insight Arquitectónico Clave

La exploración de ligas y la activación sandbox son operaciones de **sincronización de datos**, no de predicción. Descubrir ligas candidatas y onboardearlas expande el universo de datos sincronizados. La activación inicial puede ser pesada, pero las ejecuciones posteriores simplemente actualizan resultados como cualquier otra liga sincronizada. Por lo tanto, estas operaciones pertenecen al dominio de `sync`.

`predict` se mantiene enfocado en validación de readiness y generación de picks para partidos ya sincronizados — incluyendo ligas sandbox, cuyos picks se almacenan en `sandbox_picks` en lugar de `value_picks`.

El scorecard es una operación de **reporte/observación** que pertenece al dominio de `performance`.

### Principios de Diseño

- Reutilizar infraestructura existente al máximo (`sync_new_competition`, Pipeline D, `view_performance`)
- Mínimas tablas nuevas — una columna `is_sandbox` en `leagues` y una tabla `sandbox_picks` para picks simulados
- CLI integrado — descubrimiento y activación como flags de `sync`, scorecard como subcomando de `performance`
- Sin automatización de promoción/descarte — el analista decide
- Sin modificaciones al Pipeline D (FROZEN)

## Arquitectura

### Integración con el Sistema Existente

```mermaid
graph TD
    SYNC_CLI["cli.py sync --discover-leagues / --activate-sandbox / --deactivate-sandbox"] --> SYNC_UC["SandboxSyncUseCase"]
    PERF_CLI["cli.py performance --sandbox-scorecard"] --> SCORE_UC["SandboxScorecardUseCase"]
    
    SYNC_UC --> DISC["discover_candidates()"]
    SYNC_UC --> ACT["activate_league()"]
    SYNC_UC --> DEACT["deactivate_league()"]
    SCORE_UC --> SCORE["scorecard()"]
    
    DISC --> API["API-Football /leagues"]
    DISC --> DB["leagues table"]
    ACT --> SYNC_COMP["sync_new_competition (existente)"]
    ACT --> DB
    
    PREDICT["cli.py predict (existente)"] --> PIPELINE["Pipeline D (FROZEN)"]
    PIPELINE --> VP["value_picks (producción)"]
    PIPELINE --> SP["sandbox_picks (sandbox)"]
    
    SCORE_UC --> SP
    SCORE_UC --> SCORECARD_SVC["SandboxScorecardService (domain)"]
    
    style SYNC_COMP fill:#e8f5e9
    style PIPELINE fill:#e8f5e9
    style DB fill:#e8f5e9
    style VP fill:#e8f5e9
```

Los bloques verdes son componentes existentes que se reutilizan sin modificación.

### Capas Afectadas

| Capa | Cambio | Archivos |
|------|--------|----------|
| Presentation | Nuevos flags en `sync_command.py` + nuevo flag en `performance_command.py` | `src/presentation/cli/sync_command.py`, `src/presentation/cli/performance_command.py` |
| Application (sync) | Nuevo use case para descubrimiento/activación | `src/application/sync/sandbox_sync_use_case.py` |
| Application (performance) | Nuevo use case para scorecards | `src/application/performance/sandbox_scorecard_use_case.py` |
| Domain | Servicio de scorecard (cálculos puros) | `src/domain/services/sandbox_scorecard_service.py` |
| Infrastructure | Repositorio para sandbox_picks | `src/infrastructure/database/sandbox_repository.py` |
| DB | Columna `is_sandbox` en `leagues` + tabla `sandbox_picks` | migración SQL |

### Flujo de Dependencias

```
sync_command.py → SandboxSyncUseCase → SandboxRepository (infrastructure)
                                      → sync_new_competition (existente)

performance_command.py → SandboxScorecardUseCase → SandboxScorecardService (domain)
                                                  → SandboxRepository (infrastructure)

predict (existente) → Pipeline D → sandbox_picks (para ligas sandbox)
                                  → value_picks (para ligas producción)
```

## Componentes e Interfaces

### 1. Extensión de SyncCommand (Presentation)

Se extienden los flags del comando `sync` existente en `cli.py` y `sync_command.py`. No se crea un comando nuevo — se integra naturalmente con el patrón existente de `--update-results`, `--calendars`, etc.

```python
# Nuevos flags en sync:
# py cli.py sync --discover-leagues                              — listar ligas candidatas
# py cli.py sync --activate-sandbox <league-id> --season <season> — activar liga en sandbox
# py cli.py sync --deactivate-sandbox <league-id>                — desactivar liga sandbox
```

Parámetros nuevos en `sync_parser`:
- `--discover-leagues`: flag booleano. Usa la misma lógica de `discover_tomorrow` pero consultando `/leagues` de API-Football para obtener todas las ligas disponibles, filtrando las que ya están en DB.
- `--activate-sandbox <int>`: ID externo de la liga a activar. Requiere `--season <int>`.
- `--season <int>`: temporada para la activación (solo con `--activate-sandbox`).
- `--deactivate-sandbox <int>`: ID externo de la liga a desactivar del sandbox.

### 2. Extensión de PerformanceCommand (Presentation)

Se agrega un flag al comando `performance` existente para scorecards sandbox.

```python
# Nuevo flag en performance:
# py cli.py performance --sandbox-scorecard                     — resumen de todas las ligas sandbox
# py cli.py performance --sandbox-scorecard --league-id <int>   — scorecard detallado de una liga
```

### 3. SandboxSyncUseCase (Application — sync)

Orquesta las operaciones de descubrimiento y activación/desactivación. Vive en `src/application/sync/` porque es una operación de sincronización de datos.

```python
class SandboxSyncUseCase:
    async def discover_candidates(self) -> List[LeagueCandidate]
    async def activate_league(self, league_id: int, season: int) -> None
    async def deactivate_league(self, league_id: int) -> None
```

#### discover_candidates()
1. Llama a API-Football `/leagues` (1 llamada bulk) para obtener todas las ligas disponibles
2. Consulta DB para obtener `external_id` de ligas existentes
3. Filtra: excluye friendlies, excluye ligas con 0 fixtures FT
4. Retorna lista de candidatas agrupadas por país

#### activate_league()
1. Valida que no se exceda el límite de 20 ligas sandbox
2. Valida que la liga tenga ≥1 fixture FT y no sea friendly
3. Delega a `sync_new_competition.sync_competition()` para sincronizar la liga completa
4. Marca la liga como `is_sandbox = true` en la tabla `leagues`

#### deactivate_league()
1. Valida que la liga existe y está en sandbox
2. Marca `is_sandbox = false` en la tabla `leagues`

### 4. SandboxScorecardUseCase (Application — performance)

Orquesta la generación de scorecards. Vive en `src/application/performance/` porque es una operación de reporte.

```python
class SandboxScorecardUseCase:
    async def get_scorecard(self, league_id: Optional[int] = None) -> Union[Scorecard, List[ScorecardSummary]]
```

#### get_scorecard()
1. Consulta `sandbox_picks` para la liga (o todas las ligas sandbox)
2. Delega cálculos al `SandboxScorecardService` (dominio)
3. Retorna scorecard formateado

### 5. SandboxScorecardService (Domain)

Servicio de dominio puro que calcula métricas a partir de datos de picks. Sin dependencias de infraestructura.

```python
@dataclass
class ScorecardMetrics:
    league_name: str
    league_external_id: int
    total_picks: int
    resolved_picks: int
    won: int
    lost: int
    hit_rate: Optional[float]       # won / (won + lost)
    roi: Optional[float]            # profit / total_staked
    brier_score: Optional[float]    # mean((p - outcome)^2)
    odds_coverage: Optional[float]  # matches_with_odds / total_matches
    days_inactive: int              # días consecutivos sin picks
    sample_warning: bool            # True si resolved_picks < 15
    generated_at: datetime
    pipeline_version: str

class SandboxScorecardService:
    @staticmethod
    def calculate_scorecard(picks: List[SandboxPickData], 
                           total_matches: int,
                           matches_with_odds: int) -> ScorecardMetrics:
        """Calcula métricas del scorecard a partir de picks."""
    
    @staticmethod
    def calculate_brier_score(predictions: List[Tuple[float, int]]) -> float:
        """Brier Score: mean((probability - outcome)^2)"""
    
    @staticmethod
    def calculate_roi(picks: List[SandboxPickData]) -> Optional[float]:
        """ROI: sum(profit_loss) / sum(stakes)"""
```

### 6. SandboxRepository (Infrastructure)

Acceso a datos para la tabla `sandbox_picks` y consultas sobre ligas sandbox.

```python
class SandboxRepository:
    async def get_sandbox_leagues(self) -> List[dict]
    async def count_sandbox_leagues(self) -> int
    async def save_sandbox_pick(self, pick: SandboxPickData) -> None
    async def get_picks_for_league(self, league_id: UUID, resolved_only: bool = False) -> List[SandboxPickData]
    async def get_last_pick_date(self, league_id: UUID) -> Optional[date]
    async def get_matches_count(self, league_id: UUID) -> Tuple[int, int]  # (total, with_odds)
```

### Nota sobre generación de picks sandbox

El flujo de `predict` existente ya procesa todas las ligas sincronizadas. Las ligas sandbox, una vez activadas y sincronizadas, son ligas normales en la DB con `is_sandbox = true`. El Pipeline D las procesa igual — la única diferencia es que los picks se persisten en `sandbox_picks` en lugar de `value_picks`. Esta distinción se hace en la capa de persistencia basándose en el flag `is_sandbox` de la liga. No se necesita un comando separado para generar picks sandbox.

## Modelos de Datos

### Cambio en tabla existente: `leagues`

Se agrega una columna booleana:

```sql
ALTER TABLE leagues ADD COLUMN is_sandbox BOOLEAN NOT NULL DEFAULT false;
```

Esto permite distinguir ligas sandbox de ligas de producción sin crear una tabla nueva. Las ligas de producción existentes no se ven afectadas (`is_sandbox = false` por defecto).

### Nueva tabla: `sandbox_picks`

Tabla separada de `value_picks` para mantener aislamiento total con producción. Estructura simplificada — solo los campos necesarios para el scorecard.

```sql
CREATE TABLE sandbox_picks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Referencias
    match_id UUID NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    league_id UUID NOT NULL REFERENCES leagues(id) ON DELETE CASCADE,
    
    -- Info del partido (desnormalizada para consultas rápidas)
    home_team VARCHAR(255) NOT NULL,
    away_team VARCHAR(255) NOT NULL,
    match_date TIMESTAMP NOT NULL,
    
    -- Pick generado por Pipeline D
    goal_line NUMERIC(3,1) NOT NULL,
    bet_type VARCHAR(20) NOT NULL,          -- 'over', 'under'
    model_probability NUMERIC(6,4) NOT NULL,
    market_odds NUMERIC(6,2),               -- NULL si no hubo odds
    edge NUMERIC(6,4),                      -- NULL si no hubo odds
    
    -- Resultado
    actual_goals INTEGER,                   -- NULL hasta que el partido termine
    result VARCHAR(10),                     -- 'won', 'lost', NULL (pendiente)
    
    -- Metadata
    pipeline_version VARCHAR(20) NOT NULL DEFAULT 'D',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    
    -- Constraints
    UNIQUE(match_id, goal_line, bet_type)
);

CREATE INDEX idx_sandbox_picks_league ON sandbox_picks(league_id);
CREATE INDEX idx_sandbox_picks_date ON sandbox_picks(match_date);
CREATE INDEX idx_sandbox_picks_result ON sandbox_picks(result);
```

### Modelo de dominio: LeagueCandidate

```python
@dataclass
class LeagueCandidate:
    external_id: int
    name: str
    country: str
    league_type: str        # "League" / "Cup"
    season: int
    total_fixtures: int
    finished_fixtures: int
```

### Modelo de dominio: SandboxPickData

```python
@dataclass
class SandboxPickData:
    match_id: UUID
    league_id: UUID
    home_team: str
    away_team: str
    match_date: datetime
    goal_line: float
    bet_type: str
    model_probability: float
    market_odds: Optional[float]
    edge: Optional[float]
    actual_goals: Optional[int]
    result: Optional[str]
    pipeline_version: str = "D"
```

## Propiedades de Correctitud

*Una propiedad es una característica o comportamiento que debe mantenerse verdadero en todas las ejecuciones válidas de un sistema — esencialmente, una declaración formal sobre lo que el sistema debe hacer. Las propiedades sirven como puente entre especificaciones legibles por humanos y garantías de correctitud verificables por máquina.*

### Propiedad 1: Diferencia de conjuntos en descubrimiento

*Para cualquier* conjunto de ligas disponibles en API-Football y cualquier conjunto de ligas existentes en la base de datos, el resultado de `discover_candidates()` debe ser exactamente el subconjunto de ligas de API-Football cuyos `external_id` no existen en la DB (después de aplicar filtros de exclusión).

**Valida: Requisitos 1.1**

### Propiedad 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT

*Para cualquier* conjunto de ligas de API-Football, el resultado de `discover_candidates()` nunca debe contener ligas de tipo "friendly" ni ligas con cero fixtures finalizados (FT) en la temporada actual.

**Valida: Requisitos 1.3, 1.4**

### Propiedad 3: Validación de activación sandbox

*Para cualquier* liga candidata, la activación en sandbox debe ser aceptada si y solo si la liga tiene al menos 1 fixture FT en la temporada y su tipo no es "friendly". Ligas con 0 FT o tipo friendly deben ser rechazadas.

**Valida: Requisitos 2.1**

### Propiedad 4: Invariante de límite de ligas sandbox

*Para cualquier* secuencia de operaciones de activación y desactivación de ligas sandbox, la cantidad de ligas con `is_sandbox = true` nunca debe exceder 20.

**Valida: Requisitos 2.3**

### Propiedad 5: Aislamiento de picks sandbox respecto a producción

*Para cualquier* pick generado para una liga sandbox, ese pick debe existir exclusivamente en la tabla `sandbox_picks` y nunca en `value_picks`. Inversamente, las consultas de performance de producción no deben incluir datos de `sandbox_picks`.

**Valida: Requisitos 2.4**

### Propiedad 6: Completitud de campos en objetos de dominio

*Para cualquier* `LeagueCandidate` generado, los campos `external_id`, `name`, `country`, `league_type`, `season`, `total_fixtures` y `finished_fixtures` deben ser no-nulos. *Para cualquier* `SandboxPickData` generado, los campos `match_id`, `league_id`, `match_date`, `goal_line`, `bet_type`, `model_probability` y `pipeline_version` deben ser no-nulos. *Para cualquier* `ScorecardMetrics` generado, los campos `generated_at` y `pipeline_version` deben ser no-nulos.

**Valida: Requisitos 1.2, 2.5, 3.1, 3.6**

### Propiedad 7: Cálculos de métricas del scorecard

*Para cualquier* lista de picks resueltos con probabilidades y resultados conocidos: (a) el Brier Score debe ser igual a `mean((p_i - outcome_i)^2)` donde outcome es 1 si ganó y 0 si perdió, (b) el ROI debe ser igual a `sum(profit_loss) / sum(stakes)`, y (c) la cobertura de odds debe ser igual a `matches_con_odds / total_matches`.

**Valida: Requisitos 3.2, 3.3**

### Propiedad 8: Advertencias del scorecard por umbrales

*Para cualquier* scorecard de una liga sandbox: (a) si `resolved_picks < 15`, entonces `sample_warning` debe ser `True`; si `resolved_picks >= 15`, debe ser `False`. (b) Si la fecha del último pick generado es mayor a 30 días atrás, `days_inactive` debe ser ≥ 30 y debe mostrarse advertencia de inactividad.

**Valida: Requisitos 2.6, 3.4**

### Propiedad 9: Orden del resumen de scorecards

*Para cualquier* lista de scorecards de ligas sandbox, el resumen general debe estar ordenado por `total_picks` de forma descendente.

**Valida: Requisitos 3.5**

## Manejo de Errores

| Escenario | Comportamiento |
|-----------|---------------|
| API-Football no responde en discover | Log error con structlog, mostrar mensaje al usuario, retornar lista vacía |
| Liga candidata ya existe en DB | Informar al usuario, no duplicar |
| Activación excede límite de 20 | Rechazar con mensaje claro indicando cuántas ligas sandbox hay activas |
| Liga no tiene fixtures FT | Rechazar activación con mensaje explicativo |
| Liga es de tipo friendly | Rechazar activación con mensaje explicativo |
| sync_new_competition falla | Propagar error, no marcar como sandbox, log detallado |
| No hay odds disponibles para un partido sandbox | Generar pick sin odds (market_odds=NULL, edge=NULL), registrar en scorecard como partido sin cobertura |
| Partido sandbox no tiene resultado aún | Pick queda con result=NULL, se actualiza cuando se ejecuta sync --update-results |
| Error de cálculo en scorecard (división por cero) | Retornar None para métricas que no se pueden calcular (ej: ROI sin picks resueltos) |

## Estrategia de Testing

### Tests Unitarios

Tests específicos para casos concretos y edge cases:

- `test_discover_excludes_known_league`: verificar que una liga ya en DB no aparece como candidata
- `test_activate_rejects_friendly`: verificar rechazo de liga friendly
- `test_activate_rejects_zero_ft`: verificar rechazo de liga sin fixtures FT
- `test_scorecard_with_no_picks`: verificar que retorna métricas vacías/None sin errores
- `test_scorecard_with_all_pending`: verificar que hit_rate y ROI son None cuando no hay picks resueltos
- `test_brier_score_perfect_predictions`: verificar Brier Score = 0 con predicciones perfectas
- `test_brier_score_worst_predictions`: verificar Brier Score = 1 con predicciones invertidas
- `test_deactivate_sets_flag_false`: verificar que desactivar pone is_sandbox = false

### Tests de Propiedades (Property-Based Testing)

Librería: **Hypothesis** (ya presente en el proyecto)

Configuración: mínimo 100 iteraciones por test.

Cada test de propiedad debe referenciar su propiedad del diseño con un comentario:

```python
# Feature: league-expansion-strategy, Property 1: Diferencia de conjuntos en descubrimiento
```

Propiedades a implementar como tests:

1. **Property 1**: Generar conjuntos aleatorios de ligas API y ligas DB, verificar que el resultado es la diferencia correcta
2. **Property 2**: Generar ligas con tipos aleatorios (incluyendo friendly) y fixtures FT aleatorios (incluyendo 0), verificar que el filtrado excluye correctamente
3. **Property 3**: Generar ligas con combinaciones aleatorias de tipo y fixtures FT, verificar que la validación acepta/rechaza correctamente
4. **Property 4**: Generar secuencias aleatorias de activate/deactivate, verificar que el conteo nunca excede 20
5. **Property 7**: Generar listas aleatorias de picks con probabilidades en [0,1] y outcomes binarios, verificar Brier Score, ROI y odds coverage
6. **Property 8**: Generar scorecards con resolved_picks aleatorios y fechas de último pick aleatorias, verificar que las advertencias se activan correctamente
7. **Property 9**: Generar listas aleatorias de scorecards, verificar que el sort por total_picks descendente es correcto

Las propiedades 5 y 6 se validan mejor con tests unitarios dado que son invariantes estructurales sobre dataclasses.
