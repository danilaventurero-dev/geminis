# Diseño: Fórmula Lambda basada en xG

## Visión General

Este diseño reemplaza el pipeline actual de cálculo de lambdas (`RatingCalculator` + `ExpectedGoalsCalculator`) por un nuevo `LambdaCalculator` que opera en 3 capas usando datos de xG reales. El cambio principal es pasar de ratings basados en goles reales a ratios basados en Expected Goals (xG/xGA) con split local/visita, smoothing bayesiano y guardrails configurables.

El diseño también aborda un problema crítico de integridad de datos: las columnas `home_xg`/`away_xg` actualmente contienen predicciones del modelo (no xG real), lo que requiere una migración de esquema y re-sincronización desde API-Football.

### Flujo Actual vs Nuevo

```
ACTUAL:
TeamStats(goals) → RatingCalculator → TeamRatings → ExpectedGoalsCalculator → lambdas
                    (75% season + 25% recent)         (league_avg * attack * defense * 1.10)

NUEVO:
TeamStats(xG) → LambdaCalculator → LambdaResult
                 Capa 1: lambda_struct (xG ratios con smoothing)
                 Capa 2: lambda_recent (forma reciente split local/visita)
                 Capa 3: lambda_final (70% struct + 30% recent + guardrails)
```

## Arquitectura

### Diagrama de Componentes

```mermaid
graph TD
    subgraph Presentation
        WF[workflow_con_odds_automaticas.py]
        CLI[cli.py]
    end

    subgraph Application
        EGE[ExpectedGoalsEngine<br/>Orquestador]
    end

    subgraph Domain
        LC[LambdaCalculator<br/>Nuevo - Lógica pura]
        CFG[LambdaConfig<br/>Nuevo - Parámetros]
        LR[LambdaResult<br/>Nuevo - Output estructurado]
        PM[prediction_models.py<br/>TeamSeasonStatistics<br/>TeamRecentForm<br/>LeagueAverages]
    end

    subgraph Infrastructure
        TSS[TeamStatisticsService<br/>Modificado - poblar xG]
        LSS[LeagueStatisticsService<br/>Modificado - poblar xG]
        DB[(PostgreSQL<br/>matches + home_lambda/away_lambda)]
    end

    WF --> EGE
    CLI --> EGE
    EGE --> LC
    EGE --> TSS
    EGE --> LSS
    LC --> CFG
    LC --> LR
    LC --> PM
    TSS --> DB
    LSS --> DB

    style LC fill:#4CAF50,color:#fff
    style CFG fill:#4CAF50,color:#fff
    style LR fill:#4CAF50,color:#fff
```

### Diagrama de Flujo del Cálculo

```mermaid
flowchart TD
    A[Input: TeamSeasonStatistics x2<br/>TeamRecentForm x2<br/>LeagueAverages] --> B{¿Datos xG completos?}
    B -->|No| ERR[LambdaResult con error]
    B -->|Sí| C[Smoothing bayesiano<br/>por estadística xG individual]
    C --> D[Capa 1: Lambda Estructural<br/>league_avg * attack_ratio * defense_ratio]
    D --> E[Clamp ratios 0.50-1.80]
    E --> F[Capa 2: Lambda Reciente<br/>league_avg * recent_attack * recent_defense]
    F --> G[Capa 3: Mezcla Final<br/>0.70 * struct + 0.30 * recent]
    G --> H[Guardrails<br/>home: 0.20-3.50<br/>away: 0.20-3.00]
    H --> I[LambdaResult completo]
```

### Decisiones de Diseño

1. **LambdaCalculator como clase pura de dominio**: Sin dependencias de DB ni I/O. Recibe dataclasses y retorna dataclasses. Esto permite testing unitario directo y cumple con la arquitectura hexagonal.

2. **Eliminación del factor home advantage (1.10)**: El split local/visita en xG ya captura la ventaja de local implícitamente. Un equipo que genera más xG en casa tendrá un `home_attack_xg_strength` mayor naturalmente.

3. **Smoothing antes de ratios**: Se aplica smoothing a cada estadística xG individual antes de calcular ratios, no al lambda final. Esto evita que un equipo con 2 partidos en casa y xG=4.0 tenga un ratio de ataque de 3.0x.

4. **Columnas separadas `home_lambda`/`away_lambda`**: Las predicciones del modelo se guardan en columnas nuevas, preservando `home_xg`/`away_xg` para datos reales de API-Football. Esto resuelve el problema de contaminación actual.

5. **Re-sincronización de xG real (hipótesis pendiente de validación)**: Script one-time que consulta API-Football fixture por fixture para restaurar xG real. Respeta rate limits (100 req/min) y maneja partidos sin xG (UEFA Conference League, etc.). La cobertura real de xG en API-Football no está confirmada — este script es una tarea separada que no bloquea la implementación del LambdaCalculator.

6. **Modo dual xG real / fallback goles**: El pipeline soporta dos modos de operación. Cuando `home_xg`/`away_xg` contienen xG real, se usan directamente. Cuando no hay xG disponible (cobertura incompleta), se usa un fallback basado en goles reales (`home_score`/`away_score`). Esto permite que el LambdaCalculator funcione inmediatamente sin depender de la re-sincronización de xG.

7. **Smoothing en Capa 2 (reciente)**: A diferencia del diseño original, la Capa 2 también aplica smoothing bayesiano pero con menor peso (`fallback_weight_recent = 3` por defecto vs `fallback_weight = 5` en temporada). Esto reduce la varianza de muestras recientes pequeñas sin sobre-regularizar.

8. **Fallback explícito cuando no hay forma reciente**: Cuando no hay datos recientes suficientes, los pesos efectivos se ajustan formalmente: `effective_season_weight = 1.0`, `effective_recent_weight = 0.0`. No hay comportamiento ambiguo.

9. **Versionado del modelo**: Cada predicción se persiste con metadata de versión (`lambda_model_version`) y los pesos usados (`lambda_season_weight`, `lambda_recent_weight`), para trazabilidad al iterar sobre el modelo.


## Componentes e Interfaces

### 1. LambdaCalculator (Nuevo - Dominio Puro)

**Ubicación:** `src/domain/services/lambda_calculator.py`

Clase pura de dominio sin dependencias externas. Recibe dataclasses con estadísticas y retorna un `LambdaResult`.

```python
class LambdaCalculator:
    def __init__(self, config: LambdaConfig = None):
        """Inicializa con configuración. Valida que season_weight + recent_weight == 1.0."""
    
    def calculate(
        self,
        home_season: TeamSeasonStatistics,
        away_season: TeamSeasonStatistics,
        home_recent: TeamRecentForm,
        away_recent: TeamRecentForm,
        league_avg: LeagueAverages
    ) -> LambdaResult:
        """Calcula lambdas en 3 capas. Retorna LambdaResult con componentes intermedios."""
    
    def _apply_smoothing(self, team_value: float, league_avg: float, matches: int) -> float:
        """Smoothing bayesiano: (team_value * matches + league_avg * fallback_weight) / (matches + fallback_weight)"""
    
    def _clamp_ratio(self, ratio: float) -> float:
        """Clamp ratio entre config.ratio_min y config.ratio_max."""
    
    def _calculate_structural_lambdas(
        self, home_season, away_season, league_avg
    ) -> tuple[float, float]:
        """Capa 1: lambda_struct = league_avg * attack_strength * defense_weakness"""
    
    def _calculate_recent_lambdas(
        self, home_recent, away_recent, league_avg
    ) -> tuple[float, float]:
        """Capa 2: lambda_recent = league_avg * recent_attack * recent_defense"""
    
    def _apply_guardrails(self, lambda_home: float, lambda_away: float) -> tuple[float, float]:
        """Capa 3 final: clamp home [0.20, 3.50], away [0.20, 3.00]"""
```

### 2. LambdaConfig (Nuevo - Dominio)

**Ubicación:** `src/prediction_models.py` (junto a los demás dataclasses del dominio)

```python
@dataclass
class LambdaConfig:
    recent_matches: int = 5
    season_weight: float = 0.70
    recent_weight: float = 0.30
    fallback_weight: float = 5.0
    fallback_weight_recent: float = 3.0  # Smoothing más suave para capa reciente
    lambda_home_min: float = 0.20
    lambda_home_max: float = 3.50
    lambda_away_min: float = 0.20
    lambda_away_max: float = 3.00
    ratio_min: float = 0.50
    ratio_max: float = 1.80
    rho_dixon_coles: float = 0.0  # Reservado para corrección futura
    model_version: str = "1.0.0"  # Versión del modelo para trazabilidad
```

### 3. LambdaResult (Nuevo - Dominio)

**Ubicación:** `src/prediction_models.py`

```python
@dataclass
class LambdaResult:
    lambda_home: Optional[float]
    lambda_away: Optional[float]
    lambda_home_struct: Optional[float]
    lambda_away_struct: Optional[float]
    lambda_home_recent: Optional[float]
    lambda_away_recent: Optional[float]
    effective_season_weight: float = 0.70
    effective_recent_weight: float = 0.30
    used_xg_real: bool = True  # False si usó fallback de goles
    model_version: str = "1.0.0"
    error_message: Optional[str] = None
```

### 4. TeamRecentForm (Modificado)

**Ubicación:** `src/prediction_models.py`

Se agregan 4 campos nuevos para el split local/visita de xG:

```python
@dataclass
class TeamRecentForm:
    # Campos existentes (se mantienen)
    team_name: str
    last5_goals_scored: Optional[float]
    last5_goals_conceded: Optional[float]
    last5_xg: Optional[float]
    last5_xga: Optional[float]
    matches_count: int
    # Campos nuevos para split local/visita
    last5_home_xg_for: Optional[float] = None
    last5_home_xga: Optional[float] = None
    last5_away_xg_for: Optional[float] = None
    last5_away_xga: Optional[float] = None
    home_matches_count: int = 0
    away_matches_count: int = 0
```

### 5. ExpectedGoalsResult (Modificado)

**Ubicación:** `src/prediction_models.py`

Se agregan campos para componentes intermedios:

```python
@dataclass
class ExpectedGoalsResult:
    match_id: Optional[UUID]
    expected_home_goals: Optional[float]
    expected_away_goals: Optional[float]
    error_message: Optional[str] = None
    # Campos nuevos para debugging
    lambda_home_struct: Optional[float] = None
    lambda_away_struct: Optional[float] = None
    lambda_home_recent: Optional[float] = None
    lambda_away_recent: Optional[float] = None
```

### 6. ExpectedGoalsEngine (Modificado - Orquestador)

**Ubicación:** `src/expected_goals_engine.py`

Cambios:
- Constructor acepta `LambdaCalculator` en lugar de `RatingCalculator` + `ExpectedGoalsCalculator`
- `calculate_expected_goals()` llama a `LambdaCalculator.calculate()` directamente
- Mapea `LambdaResult` a `ExpectedGoalsResult`

```python
class ExpectedGoalsEngine:
    def __init__(
        self,
        team_stats_service: TeamStatisticsService,
        league_stats_service: LeagueStatisticsService,
        lambda_calculator: LambdaCalculator  # Reemplaza rating_calculator + xg_calculator
    ):
```

### 7. TeamStatisticsService (Modificado - Infraestructura)

**Ubicación:** `src/team_statistics_service.py`

Cambios en `_calculate_home_stats()` y `_calculate_away_stats()`:
- Poblar `avg_home_xg`, `avg_home_xga`, `avg_away_xg`, `avg_away_xga` desde columnas `home_xg`/`away_xg` de la DB
- Excluir partidos con xG nulo del cálculo de promedios xG

Cambios en `get_recent_form()`:
- Agregar queries separadas para últimos N partidos como local y como visita
- Poblar los nuevos campos `last5_home_xg_for`, `last5_home_xga`, `last5_away_xg_for`, `last5_away_xga`

### 8. LeagueStatisticsService (Modificado - Infraestructura)

**Ubicación:** `src/league_statistics_service.py`

Cambios en `get_league_averages()`:
- Poblar `league_avg_home_xg` y `league_avg_away_xg` desde columnas `home_xg`/`away_xg`
- Excluir partidos con xG nulo del cálculo

### 9. MatchORM (Modificado - Infraestructura)

**Ubicación:** `src/db_models.py`

Agregar columnas:
```python
home_lambda = Column(Float, nullable=True)
away_lambda = Column(Float, nullable=True)
lambda_model_version = Column(String(20), nullable=True)
lambda_season_weight = Column(Float, nullable=True)
lambda_recent_weight = Column(Float, nullable=True)
```

### 10. Script de Re-sincronización xG (Nuevo - One-time)

**Ubicación:** `scripts/resync_real_xg.py`

Script que:
1. Consulta todos los partidos FT con mapping a API-Football
2. Para cada partido, llama a `/fixtures?id={api_football_id}`
3. Extrae `score.xg.home`/`score.xg.away`
4. Actualiza `home_xg`/`away_xg` con xG real (o NULL si no disponible)
5. Limpia xG de partidos NS (futuros)
6. Respeta rate limit: 100 req/min con `asyncio.sleep(0.6)` entre requests
7. Procesa en lotes de 100 partidos
8. Reporta estadísticas al finalizar

### 11. Migración de Esquema (Nuevo - One-time)

**Ubicación:** `scripts/migrate_add_lambda_columns.py`

```sql
ALTER TABLE matches ADD COLUMN home_lambda FLOAT;
ALTER TABLE matches ADD COLUMN away_lambda FLOAT;
```

## Modelos de Datos

### Fórmulas Matemáticas

#### Capa 1: Lambda Estructural

```
# Smoothing (aplicado a cada estadística xG individual)
smoothed_xg = (team_xg * matches + league_avg * fallback_weight) / (matches + fallback_weight)

# Ratios (con clamp 0.50-1.80)
home_attack_strength = clamp(smoothed_home_xg_for / league_home_avg_xg, 0.50, 1.80)
away_defense_weakness = clamp(smoothed_away_xga_away / league_home_avg_xg, 0.50, 1.80)

# Lambda estructural
lambda_home_struct = league_home_avg_xg * home_attack_strength * away_defense_weakness
lambda_away_struct = league_away_avg_xg * away_attack_strength * home_defense_weakness
```

#### Capa 2: Lambda Reciente

```
# Smoothing suave (fallback_weight_recent = 3, menor que temporada)
smoothed_recent_xg = (recent_xg * recent_matches + league_avg * fallback_weight_recent) / (recent_matches + fallback_weight_recent)

# Ratios recientes (con smoothing suave)
home_attack_recent = smoothed_recent_home_xg_for / league_home_avg_xg
away_defense_recent = smoothed_recent_away_xga / league_home_avg_xg

# Lambda reciente
lambda_home_recent = league_home_avg_xg * home_attack_recent * away_defense_recent
lambda_away_recent = league_away_avg_xg * away_attack_recent * home_defense_recent
```

#### Capa 3: Mezcla Final

```
# Fallback explícito: si no hay datos recientes suficientes
if recent_data_available:
    effective_season_weight = season_weight  # 0.70
    effective_recent_weight = recent_weight  # 0.30
else:
    effective_season_weight = 1.0
    effective_recent_weight = 0.0

lambda_home = effective_season_weight * lambda_home_struct + effective_recent_weight * lambda_home_recent
lambda_away = effective_season_weight * lambda_away_struct + effective_recent_weight * lambda_away_recent

# Guardrails
lambda_home = clamp(lambda_home, 0.20, 3.50)
lambda_away = clamp(lambda_away, 0.20, 3.00)
```

### Esquema de Base de Datos (Cambios)

```sql
-- Nuevas columnas en tabla matches
ALTER TABLE matches ADD COLUMN home_lambda FLOAT;
ALTER TABLE matches ADD COLUMN away_lambda FLOAT;
ALTER TABLE matches ADD COLUMN lambda_model_version VARCHAR(20);
ALTER TABLE matches ADD COLUMN lambda_season_weight FLOAT;
ALTER TABLE matches ADD COLUMN lambda_recent_weight FLOAT;

-- home_xg y away_xg se mantienen como Numeric(4,2) para xG real de API-Football
-- home_lambda y away_lambda son FLOAT para predicciones del modelo
-- lambda_model_version, lambda_season_weight, lambda_recent_weight para trazabilidad
```

### Flujo de Datos Completo

```mermaid
sequenceDiagram
    participant WF as Workflow
    participant EGE as ExpectedGoalsEngine
    participant TSS as TeamStatisticsService
    participant LSS as LeagueStatisticsService
    participant LC as LambdaCalculator
    participant DB as PostgreSQL

    WF->>EGE: calculate_expected_goals(request)
    
    par Fetch estadísticas
        EGE->>TSS: get_season_statistics(home_team_id)
        TSS->>DB: SELECT home_xg, away_xg FROM matches WHERE home_team_id=...
        DB-->>TSS: matches con xG real
        TSS-->>EGE: TeamSeasonStatistics (con avg_home_xg, avg_home_xga)
        
        EGE->>TSS: get_recent_form(home_team_id)
        TSS->>DB: SELECT ... FROM matches WHERE home_team_id=... ORDER BY fecha DESC LIMIT N
        DB-->>TSS: últimos N partidos local + N visita
        TSS-->>EGE: TeamRecentForm (con split local/visita)
        
        EGE->>TSS: get_season_statistics(away_team_id)
        EGE->>TSS: get_recent_form(away_team_id)
        
        EGE->>LSS: get_league_averages(league_id)
        LSS->>DB: SELECT AVG(home_xg), AVG(away_xg) FROM matches WHERE league_id=...
        DB-->>LSS: promedios xG de liga
        LSS-->>EGE: LeagueAverages (con league_avg_home_xg, league_avg_away_xg)
    end
    
    EGE->>LC: calculate(home_season, away_season, home_recent, away_recent, league_avg)
    LC-->>EGE: LambdaResult
    
    EGE-->>WF: ExpectedGoalsResult
    WF->>DB: UPDATE matches SET home_lambda=..., away_lambda=...
```

### Ejemplo Numérico

Para un partido Liverpool (local) vs Arsenal (visita):

```
Datos de entrada:
  Liga: league_home_avg_xg = 1.45, league_away_avg_xg = 1.15
  Liverpool (local): avg_home_xg_for = 2.10, home_matches = 15
  Arsenal (visita): avg_away_xga = 1.30, away_matches = 14

Capa 1 - Smoothing (fallback_weight=5):
  smoothed_home_xg = (2.10 * 15 + 1.45 * 5) / (15 + 5) = 1.9375
  smoothed_away_xga = (1.30 * 14 + 1.45 * 5) / (14 + 5) = 1.3395

Capa 1 - Ratios:
  home_attack_strength = clamp(1.9375 / 1.45, 0.50, 1.80) = clamp(1.336, 0.50, 1.80) = 1.336
  away_defense_weakness = clamp(1.3395 / 1.45, 0.50, 1.80) = clamp(0.924, 0.50, 1.80) = 0.924

Capa 1 - Lambda estructural:
  lambda_home_struct = 1.45 * 1.336 * 0.924 = 1.789

Capa 2 - Lambda reciente (últimos 5 local/visita):
  recent_home_xg_for = 2.30, recent_away_xga = 1.10
  home_attack_recent = 2.30 / 1.45 = 1.586
  away_defense_recent = 1.10 / 1.45 = 0.759
  lambda_home_recent = 1.45 * 1.586 * 0.759 = 1.745

Capa 3 - Mezcla:
  lambda_home = 0.70 * 1.789 + 0.30 * 1.745 = 1.776
  → clamp(1.776, 0.20, 3.50) = 1.776 ✓
```


## Propiedades de Correctitud

*Una propiedad es una característica o comportamiento que debe mantenerse verdadero en todas las ejecuciones válidas de un sistema — esencialmente, una declaración formal sobre lo que el sistema debe hacer. Las propiedades sirven como puente entre especificaciones legibles por humanos y garantías de correctitud verificables por máquinas.*

### Property 1: Fórmula de Lambda Estructural

*Para cualquier* par de `TeamSeasonStatistics` válidos (con xG no nulo), `LeagueAverages` válidos (con xG de liga no nulo y > 0), y un `LambdaConfig`, los lambdas estructurales deben satisfacer:
- `lambda_home_struct = league_home_avg_xg * clamp(smoothed_home_xg_for / league_home_avg_xg) * clamp(smoothed_away_xga_away / league_home_avg_xg)`
- `lambda_away_struct = league_away_avg_xg * clamp(smoothed_away_xg_for / league_away_avg_xg) * clamp(smoothed_home_xga_home / league_away_avg_xg)`

donde `smoothed` aplica la fórmula bayesiana y `clamp` usa `[ratio_min, ratio_max]` del config.

**Validates: Requirements 1.1, 1.2**

### Property 2: Invariante de Clamp en Ratios

*Para cualquier* input válido al `LambdaCalculator`, todos los ratios intermedios de fortaleza/debilidad (attack_strength, defense_weakness) deben estar en el rango `[config.ratio_min, config.ratio_max]` (por defecto `[0.50, 1.80]`).

**Validates: Requirements 1.3**

### Property 3: Fórmula de Lambda Reciente

*Para cualquier* par de `TeamRecentForm` válidos (con xG split local/visita no nulo) y `LeagueAverages` válidos, los lambdas recientes deben satisfacer:
- `lambda_home_recent = league_home_avg_xg * (recent_home_xg_for / league_home_avg_xg) * (recent_away_xga / league_home_avg_xg)`
- `lambda_away_recent = league_away_avg_xg * (recent_away_xg_for / league_away_avg_xg) * (recent_home_xga / league_away_avg_xg)`

**Validates: Requirements 2.1, 2.2**

### Property 4: Fórmula de Mezcla Ponderada

*Para cualquier* par de lambdas estructurales y recientes válidos, y pesos que sumen 1.0, el lambda final debe ser exactamente `season_weight * lambda_struct + recent_weight * lambda_recent` (antes de aplicar guardrails).

**Validates: Requirements 3.1, 3.2**

### Property 5: Fórmula de Smoothing Bayesiano

*Para cualquier* valor de equipo (`team_value >= 0`), promedio de liga (`league_avg > 0`), cantidad de partidos (`matches >= 0`), y `fallback_weight > 0`, el valor suavizado debe ser exactamente `(team_value * matches + league_avg * fallback_weight) / (matches + fallback_weight)`.

**Validates: Requirements 4.1, 4.2**

### Property 6: Invariante de Guardrails

*Para cualquier* input al `LambdaCalculator` que produzca un resultado exitoso (sin error), `lambda_home` debe estar en `[config.lambda_home_min, config.lambda_home_max]` (por defecto `[0.20, 3.50]`) y `lambda_away` debe estar en `[config.lambda_away_min, config.lambda_away_max]` (por defecto `[0.20, 3.00]`).

**Validates: Requirements 5.1, 5.2, 5.3, 5.4**

### Property 7: Error Descriptivo para Inputs Nulos

*Para cualquier* combinación de inputs donde al menos un campo xG requerido de temporada sea nulo, el `LambdaCalculator` debe retornar un `LambdaResult` con todos los campos lambda en `None` y un `error_message` no vacío que indique qué dato falta.

**Validates: Requirements 1.4, 10.3**

### Property 8: Cálculo Correcto de Promedios xG

*Para cualquier* conjunto de partidos terminados con valores xG conocidos, los promedios calculados por `TeamStatisticsService` y `LeagueStatisticsService` deben ser iguales a la media aritmética de los valores xG no nulos de esos partidos.

**Validates: Requirements 8.1, 8.2, 8.3**

### Property 9: Exclusión de Partidos sin xG

*Para cualquier* conjunto de partidos donde algunos tienen `home_xg`/`away_xg` nulos, los promedios xG calculados deben basarse exclusivamente en los partidos con xG no nulo. Los partidos con xG nulo no deben afectar el promedio.

**Validates: Requirements 8.4**

### Property 10: Split Local/Visita en Forma Reciente

*Para cualquier* equipo con partidos como local y como visita, los campos `last5_home_xg_for`/`last5_home_xga` deben calcularse exclusivamente con partidos jugados como local, y `last5_away_xg_for`/`last5_away_xga` exclusivamente con partidos jugados como visita. Ningún partido de local debe contaminar las estadísticas de visita y viceversa.

**Validates: Requirements 9.2**


## Manejo de Errores

### LambdaCalculator

| Condición | Comportamiento | Mensaje de Error |
|-----------|---------------|------------------|
| xG de temporada nulo (cualquier campo requerido) | Retorna `LambdaResult` con todos los lambdas en `None` | `"Missing season xG data: {campo}"` |
| Promedio de liga xG = 0 | Retorna `LambdaResult` con error | `"League average xG is zero, cannot calculate ratios"` |
| Promedio de liga xG nulo | Retorna `LambdaResult` con error | `"Missing league xG averages"` |
| `season_weight + recent_weight != 1.0` | `ValueError` en constructor | `"Weights must sum to 1.0, got {sum}"` |
| Forma reciente con xG nulo (split local/visita) | Usa solo lambda estructural (weight=1.0) como fallback | Log warning, no error |

### TeamStatisticsService

| Condición | Comportamiento |
|-----------|---------------|
| Equipo sin partidos en la temporada | Retorna `TeamSeasonStatistics` con todos los campos xG en `None`, `matches_count=0` |
| Equipo sin partidos recientes como local | Retorna `TeamRecentForm` con `last5_home_xg_for=None`, `home_matches_count=0` |
| Equipo sin partidos recientes como visita | Retorna `TeamRecentForm` con `last5_away_xg_for=None`, `away_matches_count=0` |
| Todos los partidos tienen xG nulo | Retorna promedios xG como `None` (misma lógica que sin partidos para xG) |

### LeagueStatisticsService

| Condición | Comportamiento |
|-----------|---------------|
| Liga sin partidos terminados | Retorna `LeagueAverages` con todos los campos en `None`, `matches_count=0` |
| Ningún partido tiene xG | Retorna `league_avg_home_xg=None`, `league_avg_away_xg=None` |

### Script de Re-sincronización

| Condición | Comportamiento |
|-----------|---------------|
| API-Football no devuelve xG para un partido | Deja `home_xg`/`away_xg` como `NULL` |
| Error de red/timeout | Retry con backoff exponencial (3 intentos), luego skip y log |
| Rate limit alcanzado (429) | Pausa 60 segundos y reintenta |
| Partido sin mapping a API-Football | Skip (no se puede consultar sin external_id) |

### Fallback cuando Forma Reciente no tiene xG Split

Cuando un equipo no tiene suficientes partidos recientes con xG en un contexto (local o visita), el `LambdaCalculator` debe degradar gracefully con pesos explícitos:

1. Si `home_recent` o `away_recent` tiene xG split nulo → `effective_season_weight = 1.0`, `effective_recent_weight = 0.0`
2. El `LambdaResult` registra los pesos efectivos usados para trazabilidad
3. Log warning indicando el fallback

### Modo Dual: xG Real vs Fallback Goles

Cuando `home_xg`/`away_xg` son NULL (cobertura incompleta de xG real), los servicios de estadísticas pueden usar `home_score`/`away_score` como fallback. El `LambdaResult` indica `used_xg_real=False` en este caso. Esto permite que el pipeline funcione inmediatamente sin depender de la re-sincronización de xG.

## Estrategia de Testing

### Librería de Property-Based Testing

**Hypothesis** (Python) — ya incluida en las dependencias del proyecto según `tech.md`.

### Tests Unitarios

Tests específicos para ejemplos concretos y edge cases:

1. **LambdaConfig defaults**: Verificar que los valores por defecto son correctos (6.1)
2. **LambdaConfig sin parámetros**: Verificar que se puede crear sin argumentos (6.3)
3. **Pesos que no suman 1.0**: Verificar que lanza `ValueError` (3.3, 3.4)
4. **Smoothing con 0 partidos**: Verificar que retorna promedio de liga (4.3)
5. **Ejemplo numérico Liverpool vs Arsenal**: Verificar cálculo completo con datos conocidos
6. **Partidos NS con xG limpiados**: Verificar que el script limpia xG de futuros (7.7)
7. **Equipo con menos de N partidos en un contexto**: Verificar que usa todos los disponibles (2.3, 9.3)

### Tests de Propiedades (Property-Based)

Cada propiedad de correctitud se implementa como un test de Hypothesis con mínimo 100 iteraciones.

| Property | Test | Tag |
|----------|------|-----|
| P1: Fórmula Lambda Estructural | Generar stats aleatorios, verificar fórmula | `Feature: lambda-xg-formula, Property 1: structural lambda formula` |
| P2: Invariante Clamp Ratios | Generar inputs extremos, verificar ratios en [0.50, 1.80] | `Feature: lambda-xg-formula, Property 2: ratio clamping invariant` |
| P3: Fórmula Lambda Reciente | Generar recent form aleatorio, verificar fórmula | `Feature: lambda-xg-formula, Property 3: recent lambda formula` |
| P4: Mezcla Ponderada | Generar lambdas y pesos, verificar weighted sum | `Feature: lambda-xg-formula, Property 4: weighted mix formula` |
| P5: Smoothing Bayesiano | Generar valores y matches, verificar fórmula | `Feature: lambda-xg-formula, Property 5: bayesian smoothing formula` |
| P6: Guardrails | Generar inputs variados, verificar bounds | `Feature: lambda-xg-formula, Property 6: guardrails invariant` |
| P7: Error para Nulls | Generar inputs con campos nulos, verificar error | `Feature: lambda-xg-formula, Property 7: null input error handling` |
| P8: Promedios xG | Generar matches con xG, verificar media aritmética | `Feature: lambda-xg-formula, Property 8: xG average computation` |
| P9: Exclusión Nulls | Generar matches mixtos (con/sin xG), verificar exclusión | `Feature: lambda-xg-formula, Property 9: null xG exclusion` |
| P10: Split Local/Visita | Generar matches home/away, verificar separación | `Feature: lambda-xg-formula, Property 10: home/away split` |

### Configuración de Hypothesis

```python
from hypothesis import given, settings, strategies as st

# Estrategias comunes para generación de datos
xg_value = st.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False)
league_avg = st.floats(min_value=0.5, max_value=2.5, allow_nan=False, allow_infinity=False)
matches_count = st.integers(min_value=0, max_value=38)
weight = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)

@settings(max_examples=100)
```

### Estructura de Archivos de Test

```
tests/
├── test_lambda_calculator.py      # P1-P7: Tests de LambdaCalculator (unit + property)
├── test_lambda_config.py          # Tests de LambdaConfig (unit)
├── test_team_stats_xg.py          # P8-P10: Tests de servicios con xG (property)
└── test_lambda_integration.py     # Tests de integración del pipeline completo
```
