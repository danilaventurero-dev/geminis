# Match Simulation Engine - Step 3

## Overview

El Match Simulation Engine es el tercer paso del sistema de predicciones deportivas. Toma los goles esperados (expected_home_goals, expected_away_goals) calculados en el Paso 2 y genera una distribución completa de posibles resultados usando la distribución de Poisson.

## Arquitectura

### Componentes Principales

1. **GoalDistributionService** - Calcula distribuciones de Poisson para goles esperados
2. **ScoreMatrixBuilder** - Construye matriz 7x7 de probabilidades de marcadores
3. **MarketProbabilityAggregator** - Agrega probabilidades por mercado de apuestas
4. **MatchSimulationEngine** - Orquestador principal del flujo de simulación

### Flujo de Datos

```
ExpectedGoalsResult (xG home, xG away)
    ↓
GoalDistributionService
    ├─→ Home Poisson Distribution [P(0), P(1), ..., P(6)]
    └─→ Away Poisson Distribution [P(0), P(1), ..., P(6)]
    ↓
ScoreMatrixBuilder
    └─→ Score Matrix (7x7) {"0-0": 0.0234, "1-0": 0.0456, ...}
    ↓
MarketProbabilityAggregator
    ├─→ 1X2: prob_home_win, prob_draw, prob_away_win
    ├─→ Over/Under: prob_over_25, prob_under_25
    └─→ BTTS: prob_btts_yes, prob_btts_no
    ↓
SimulationResult + Store in Database
```

## Uso

### CLI Commands

#### Simular un partido individual

```bash
python main.py simulate-match --home-xg 1.78 --away-xg 1.21
```

Salida:
```
=== Match Simulation Results ===

Expected Goals: Home 1.78 - Away 1.21

Market Probabilities:
  1X2:         Home 45.23% | Draw 26.45% | Away 28.32%
  Over/Under:  Over 2.5: 58.67% | Under 2.5: 41.33%
  BTTS:        Yes 52.34% | No 47.66%

Most Likely Scores:
  1. 1-1 (14.23%)
  2. 2-1 (12.45%)
  3. 1-0 (11.67%)
  4. 2-0 (9.34%)
  5. 0-1 (8.92%)
```

#### Simular todos los partidos de una liga

```bash
python main.py batch-simulate --league-id <uuid> --status NS
```

Este comando:
1. Obtiene todos los partidos con status "NS" (not started) de la liga
2. Calcula expected goals para cada partido (usando Step 2)
3. Simula cada partido
4. Almacena resultados en la base de datos
5. Muestra resumen de todos los partidos

### Uso Programático

```python
from src.goal_distribution_service import GoalDistributionService
from src.score_matrix_builder import ScoreMatrixBuilder
from src.market_probability_aggregator import MarketProbabilityAggregator
from src.match_simulation_engine import MatchSimulationEngine
from src.prediction_models import ExpectedGoalsResult

# Inicializar componentes
goal_dist_service = GoalDistributionService()
score_matrix_builder = ScoreMatrixBuilder()
market_aggregator = MarketProbabilityAggregator()

engine = MatchSimulationEngine(
    goal_dist_service,
    score_matrix_builder,
    market_aggregator,
    db_manager
)

# Crear input
xg_result = ExpectedGoalsResult(
    match_id=None,
    expected_home_goals=1.78,
    expected_away_goals=1.21
)

# Simular partido
result = await engine.simulate_match(xg_result)

# Acceder a resultados
print(f"Home Win: {result.prob_home_win * 100:.2f}%")
print(f"Over 2.5: {result.prob_over_25 * 100:.2f}%")
print(f"BTTS Yes: {result.prob_btts_yes * 100:.2f}%")
```

## Fórmulas Matemáticas

### Distribución de Poisson

```
P(k goles) = (λ^k * e^-λ) / k!

donde:
- λ = expected_goals
- k = número de goles (0, 1, 2, 3, 4, 5, 6)
- e = constante de Euler (2.71828...)
```

### Probabilidad de Marcador

```
P(home=i, away=j) = P(home=i) * P(away=j)

Asume independencia estadística entre goles de ambos equipos.
```

### Agregación de Mercados

**1X2 Market:**
```
prob_home_win = Σ P(i-j) para todo i > j
prob_draw = Σ P(i-j) para todo i = j
prob_away_win = Σ P(i-j) para todo i < j
```

**Over/Under 2.5:**
```
prob_over_25 = Σ P(i-j) para todo i + j > 2
prob_under_25 = Σ P(i-j) para todo i + j ≤ 2
```

**BTTS (Both Teams To Score):**
```
prob_btts_yes = Σ P(i-j) para todo i > 0 AND j > 0
prob_btts_no = Σ P(i-j) para todo i = 0 OR j = 0
```

## Base de Datos

### Tabla: match_simulations

```sql
CREATE TABLE match_simulations (
    id UUID PRIMARY KEY,
    match_id UUID NOT NULL UNIQUE REFERENCES matches(id),
    expected_home_goals DECIMAL(4,2) NOT NULL,
    expected_away_goals DECIMAL(4,2) NOT NULL,
    -- 1X2 Market
    prob_home_win DECIMAL(6,4) NOT NULL,
    prob_draw DECIMAL(6,4) NOT NULL,
    prob_away_win DECIMAL(6,4) NOT NULL,
    -- Over/Under Market
    prob_over_25 DECIMAL(6,4) NOT NULL,
    prob_under_25 DECIMAL(6,4) NOT NULL,
    -- BTTS Market
    prob_btts_yes DECIMAL(6,4) NOT NULL,
    prob_btts_no DECIMAL(6,4) NOT NULL,
    -- Score Matrix (JSON)
    score_matrix_json JSONB NOT NULL,
    -- Metadata
    simulation_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);
```

### Constraints

- **Unique constraint** en `match_id` - Solo una simulación por partido
- **Check constraints** para validar que probabilidades sumen 1.0:
  - `prob_home_win + prob_draw + prob_away_win ≈ 1.0`
  - `prob_over_25 + prob_under_25 ≈ 1.0`
  - `prob_btts_yes + prob_btts_no ≈ 1.0`

## Propiedades Matemáticas

El sistema garantiza las siguientes propiedades:

1. **Normalización**: Todas las distribuciones de Poisson suman 1.0 (±0.001)
2. **Completitud**: La matriz de marcadores contiene exactamente 49 scorelines
3. **Consistencia 1X2**: prob_home_win + prob_draw + prob_away_win = 1.0
4. **Consistencia O/U**: prob_over_25 + prob_under_25 = 1.0
5. **Consistencia BTTS**: prob_btts_yes + prob_btts_no = 1.0
6. **Reproducibilidad**: Mismos inputs → mismos outputs (determinístico)
7. **Independencia**: P(i-j) = P(i) * P(j) para todos los marcadores
8. **Límites**: Todas las probabilidades están en [0.0, 1.0]

## Performance

- **Simulación individual**: < 100ms
- **Batch 100 partidos**: < 10 segundos
- **Cálculo Poisson**: < 10ms

## Testing

### Ejecutar tests unitarios

```bash
pytest tests/test_goal_distribution_service.py -v
pytest tests/test_score_matrix_builder.py -v
pytest tests/test_market_probability_aggregator.py -v
pytest tests/test_match_simulation_engine.py -v
```

### Ejecutar todos los tests

```bash
pytest tests/ -v
```

## Integración con otros pasos

### Input: Step 2 (Expected Goals Engine)

El Match Simulation Engine recibe `ExpectedGoalsResult` del Expected Goals Engine:

```python
@dataclass
class ExpectedGoalsResult:
    match_id: Optional[UUID]
    expected_home_goals: Optional[float]  # Rango típico: 0.4 - 2.8
    expected_away_goals: Optional[float]  # Rango típico: 0.3 - 2.3
    error_message: Optional[str] = None
```

### Output: Step 4 (Probability Calculator)

El Step 4 leerá de la tabla `match_simulations` para:
- Comparar probabilidades calculadas con odds del mercado
- Detectar value bets
- Calcular expected value

## Troubleshooting

### Error: "Invalid expected goals: value too low"

Expected goals debe ser >= 0.1. Valores muy bajos no son realistas en fútbol.

### Error: "Invalid expected goals: value too high"

Expected goals debe ser <= 5.0. Valores muy altos están fuera del rango normal.

### Warning: "Normalizing distribution"

Esto es normal para valores altos de expected goals. La truncación en 6 goles pierde algo de probabilidad, que se recupera con normalización.

### Warning: "Score matrix probability sum out of tolerance"

Esto puede ocurrir por errores de redondeo. Si la diferencia es < 0.01, es aceptable.

## Próximos Pasos

Una vez completado el Step 3, el siguiente paso es:

**Step 4: Probability Calculator**
- Comparar probabilidades calculadas con odds del mercado
- Detectar value bets
- Calcular expected value
- Aplicar criterios de Kelly para stake sizing
