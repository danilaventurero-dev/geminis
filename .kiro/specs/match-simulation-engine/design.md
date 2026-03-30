# Design Document: Match Simulation Engine

## Overview

El motor de simulación de partidos es un sistema que transforma goles esperados (expected_home_goals, expected_away_goals) en distribuciones completas de probabilidad usando la distribución de Poisson. Este sistema representa el Paso 3 del roadmap de predicciones deportivas y genera probabilidades para todos los mercados de apuestas principales.

### Objetivos del Sistema

1. Calcular distribuciones de Poisson para goles esperados de ambos equipos
2. Construir matriz de probabilidades de marcadores (7x7 = 49 scorelines)
3. Agregar probabilidades por mercado: 1X2, Over/Under 2.5, BTTS
4. Garantizar consistencia matemática (probabilidades suman 1.0)
5. Procesar múltiples partidos de forma eficiente y concurrente
6. Almacenar resultados en base de datos para el Paso 4

### Decisiones Técnicas Clave

- **Lenguaje**: Python 3.11+ - Consistencia con pasos anteriores, excelente para cálculos numéricos
- **Distribución**: Poisson - Modelo estándar para eventos raros como goles en fútbol
- **Truncación**: 0-6 goles por equipo (49 scorelines) - Balance entre precisión y performance
- **Normalización**: Ajustar probabilidades para compensar pérdida por truncación
- **Base de Datos**: PostgreSQL - Nueva tabla `match_simulations` para almacenar resultados
- **Concurrencia**: asyncio - Procesamiento paralelo de múltiples partidos
- **Testing**: Hypothesis - Property-based testing para validar propiedades matemáticas

### Principios de Diseño

1. **Determinismo**: Sin randomness, cálculos puramente matemáticos y reproducibles
2. **Consistencia Matemática**: Todas las probabilidades suman 1.0 (tolerancia 0.001)
3. **Performance**: < 100ms por partido, soporte para 100 partidos simultáneos
4. **Separación de Responsabilidades**: Cada componente tiene una función matemática clara
5. **Testabilidad**: Funciones puras, fáciles de testear con property-based testing


### Flujo de Cálculo

```
Expected_Goals_Result (expected_home_goals, expected_away_goals)
    ↓
Goal_Distribution_Service
    ├─→ Home Poisson Distribution [P(0), P(1), ..., P(6)]
    └─→ Away Poisson Distribution [P(0), P(1), ..., P(6)]
    ↓
Score_Matrix_Builder
    └─→ Score Matrix (7x7) {"0-0": 0.0234, "1-0": 0.0456, ...}
    ↓
Market_Probability_Aggregator
    ├─→ 1X2: prob_home_win, prob_draw, prob_away_win
    ├─→ Over/Under: prob_over_25, prob_under_25
    └─→ BTTS: prob_btts_yes, prob_btts_no
    ↓
Simulation_Result + Store in Database
```

## Architecture

### Arquitectura de Alto Nivel

```mermaid
graph TB
    subgraph "Input - From Step 2"
        XG[Expected Goals Result<br/>expected_home_goals<br/>expected_away_goals]
    end
    
    subgraph "Distribution Layer"
        GDS[Goal Distribution Service<br/>Poisson Calculations]
    end
    
    subgraph "Matrix Layer"
        SMB[Score Matrix Builder<br/>49 Scorelines]
    end
    
    subgraph "Aggregation Layer"
        MPA[Market Probability Aggregator<br/>1X2, O/U, BTTS]
    end
    
    subgraph "Orchestration"
        Engine[Match Simulation Engine]
    end
    
    subgraph "Storage"
        DB[(PostgreSQL<br/>match_simulations)]
    end
    
    XG -->|expected_home_goals| GDS
    XG -->|expected_away_goals| GDS
    GDS -->|home_distribution| SMB
    GDS -->|away_distribution| SMB
    SMB -->|score_matrix| MPA
    
    Engine -->|orchestrates| GDS
    Engine -->|orchestrates| SMB
    Engine -->|orchestrates| MPA
    Engine -->|stores| DB
    
    MPA -->|probabilities| Engine
```


### Flujo de Datos Detallado

**Paso 1: Cálculo de Distribución de Poisson**
1. `Goal_Distribution_Service` recibe: `expected_goals` (float)
2. Para cada k en [0, 1, 2, 3, 4, 5, 6]:
   - Calcula: `P(k) = (λ^k * e^-λ) / k!` donde λ = expected_goals
   - Usa `math.exp()` para e^-λ y `math.factorial()` para k!
3. Suma todas las probabilidades: `total = sum(P(0) to P(6))`
4. Si `total < 0.999`, normaliza: `P(k) = P(k) / total` para todo k
5. Retorna array: `[P(0), P(1), P(2), P(3), P(4), P(5), P(6)]`

**Paso 2: Construcción de Matriz de Marcadores**
1. `Score_Matrix_Builder` recibe: `home_dist` y `away_dist` (arrays de 7 elementos)
2. Para cada combinación (i, j) donde i, j ∈ [0, 6]:
   - Calcula: `P(i-j) = home_dist[i] * away_dist[j]`
   - Almacena con key: `f"{i}-{j}"` (e.g., "0-0", "1-0", "2-1")
3. Verifica: `sum(all probabilities) ≈ 1.0` (tolerancia 0.001)
4. Retorna diccionario: `{"0-0": 0.0234, "1-0": 0.0456, ..., "6-6": 0.0001}`

**Paso 3: Agregación de Probabilidades por Mercado**
1. `Market_Probability_Aggregator` recibe: `score_matrix` (dict)
2. Para 1X2:
   - `prob_home_win = sum(P(i-j) for all i > j)`
   - `prob_draw = sum(P(i-j) for all i = j)`
   - `prob_away_win = sum(P(i-j) for all i < j)`
3. Para Over/Under 2.5:
   - `prob_over_25 = sum(P(i-j) for all i + j > 2)`
   - `prob_under_25 = sum(P(i-j) for all i + j <= 2)`
4. Para BTTS:
   - `prob_btts_yes = sum(P(i-j) for all i > 0 AND j > 0)`
   - `prob_btts_no = sum(P(i-j) for all i = 0 OR j = 0)`
5. Verifica consistencia: cada par suma ≈ 1.0
6. Formatea a 4 decimales y retorna

**Paso 4: Almacenamiento en Base de Datos**
1. `Match_Simulation_Engine` crea registro en tabla `match_simulations`
2. Serializa `score_matrix` a JSON
3. Almacena todas las probabilidades de mercados
4. Usa `ON CONFLICT (match_id) DO UPDATE` para idempotencia

### Patrones de Diseño

- **Pure Functions**: Todos los cálculos son funciones puras sin efectos secundarios
- **Pipeline Pattern**: Flujo secuencial de transformaciones de datos
- **Strategy Pattern**: Diferentes estrategias de agregación por mercado
- **Repository Pattern**: Acceso a base de datos encapsulado
- **Async/Await Pattern**: Procesamiento concurrente de múltiples partidos


## Components and Interfaces

### 1. GoalDistributionService

**Responsabilidad**: Calcular distribuciones de Poisson para goles esperados.

**Interfaz Pública**:

```python
from dataclasses import dataclass
from typing import List

@dataclass
class GoalDistribution:
    """Distribución de probabilidad de goles (0-6)."""
    expected_goals: float
    probabilities: List[float]  # 7 elementos: P(0), P(1), ..., P(6)
    is_normalized: bool  # True si se aplicó normalización

class GoalDistributionService:
    MAX_GOALS = 6
    MIN_EXPECTED_GOALS = 0.1
    
    def calculate_poisson_distribution(
        self,
        expected_goals: float
    ) -> GoalDistribution:
        """
        Calcula distribución de Poisson para goles esperados.
        
        Fórmula: P(k) = (λ^k * e^-λ) / k! donde λ = expected_goals
        
        Trunca en 6 goles y normaliza si sum(P) < 0.999.
        Retorna GoalDistribution con 7 probabilidades.
        
        Raises:
            ValueError: Si expected_goals < 0.1 o > 5.0
        """
```

**Dependencias**:
- `math.exp`, `math.factorial` (stdlib)
- `Logger`

**Detalles de Implementación**:
- Validación: `0.1 <= expected_goals <= 5.0`
- Cálculo iterativo para k = 0 a 6
- Normalización: `P(k) = P(k) / sum(all P)` si suma < 0.999
- Precisión: 6 decimales
- Performance: < 10ms por cálculo


### 2. ScoreMatrixBuilder

**Responsabilidad**: Construir matriz de probabilidades de marcadores combinando distribuciones de ambos equipos.

**Interfaz Pública**:

```python
from typing import Dict

@dataclass
class ScoreMatrix:
    """Matriz de probabilidades de marcadores."""
    probabilities: Dict[str, float]  # {"0-0": 0.0234, "1-0": 0.0456, ...}
    total_probability: float  # Debe ser ≈ 1.0
    most_likely_scores: List[tuple[str, float]]  # Top 10 scorelines

class ScoreMatrixBuilder:
    def build_score_matrix(
        self,
        home_distribution: GoalDistribution,
        away_distribution: GoalDistribution
    ) -> ScoreMatrix:
        """
        Construye matriz 7x7 de probabilidades de marcadores.
        
        Para cada (i, j) donde i, j ∈ [0, 6]:
            P(i-j) = P(home=i) * P(away=j)
        
        Retorna diccionario con 49 scorelines y top 10 más probables.
        Verifica que sum(all P) ≈ 1.0 (tolerancia 0.001).
        """
```

**Dependencias**:
- Ninguna (función pura)

**Detalles de Implementación**:
- Producto cartesiano: 7 × 7 = 49 combinaciones
- Keys formato: `f"{home_goals}-{away_goals}"`
- Ordenamiento para top 10: `sorted(items, key=lambda x: x[1], reverse=True)[:10]`
- Validación: `abs(sum(probabilities) - 1.0) < 0.001`
- Precisión: 6 decimales para cada scoreline


### 3. MarketProbabilityAggregator

**Responsabilidad**: Agregar probabilidades de scorelines por mercado de apuestas.

**Interfaz Pública**:

```python
@dataclass
class MarketProbabilities:
    """Probabilidades de todos los mercados de apuestas."""
    # 1X2 Market
    prob_home_win: float
    prob_draw: float
    prob_away_win: float
    # Over/Under Market
    prob_over_25: float
    prob_under_25: float
    # BTTS Market
    prob_btts_yes: float
    prob_btts_no: float

class MarketProbabilityAggregator:
    TOLERANCE = 0.001
    
    def aggregate_1x2_market(
        self,
        score_matrix: ScoreMatrix
    ) -> tuple[float, float, float]:
        """
        Calcula probabilidades de resultado (1X2).
        
        - prob_home_win = sum(P(i-j) for all i > j)
        - prob_draw = sum(P(i-j) for all i = j)
        - prob_away_win = sum(P(i-j) for all i < j)
        
        Verifica: sum ≈ 1.0
        """
        
    def aggregate_over_under_market(
        self,
        score_matrix: ScoreMatrix
    ) -> tuple[float, float]:
        """
        Calcula probabilidades de over/under 2.5 goles.
        
        - prob_over_25 = sum(P(i-j) for all i + j > 2)
        - prob_under_25 = sum(P(i-j) for all i + j <= 2)
        
        Verifica: sum ≈ 1.0
        """
        
    def aggregate_btts_market(
        self,
        score_matrix: ScoreMatrix
    ) -> tuple[float, float]:
        """
        Calcula probabilidades de both teams to score.
        
        - prob_btts_yes = sum(P(i-j) for all i > 0 AND j > 0)
        - prob_btts_no = sum(P(i-j) for all i = 0 OR j = 0)
        
        Verifica: sum ≈ 1.0
        """
        
    def aggregate_all_markets(
        self,
        score_matrix: ScoreMatrix
    ) -> MarketProbabilities:
        """
        Calcula probabilidades de todos los mercados.
        
        Invoca los tres métodos anteriores y retorna resultado consolidado.
        Formatea todas las probabilidades a 4 decimales.
        """
```

**Dependencias**:
- Ninguna (funciones puras)

**Detalles de Implementación**:
- Iteración sobre score_matrix.probabilities
- Parsing de keys: `home, away = map(int, key.split('-'))`
- Acumulación con sum comprehensions
- Validación de consistencia: `abs(sum - 1.0) < 0.001`
- Precisión: 4 decimales para probabilidades de mercado


### 4. MatchSimulationEngine (Orchestrator)

**Responsabilidad**: Orquestar el flujo completo de simulación y almacenar resultados.

**Interfaz Pública**:

```python
from uuid import UUID
from datetime import datetime
from typing import Optional

@dataclass
class SimulationResult:
    """Resultado completo de simulación de un partido."""
    match_id: Optional[UUID]
    expected_home_goals: float
    expected_away_goals: float
    # Market probabilities
    prob_home_win: float
    prob_draw: float
    prob_away_win: float
    prob_over_25: float
    prob_under_25: float
    prob_btts_yes: float
    prob_btts_no: float
    # Score matrix
    score_matrix: Dict[str, float]
    top_10_scores: List[tuple[str, float]]
    # Metadata
    simulation_timestamp: datetime
    error_message: Optional[str] = None

class MatchSimulationEngine:
    def __init__(
        self,
        goal_distribution_service: GoalDistributionService,
        score_matrix_builder: ScoreMatrixBuilder,
        market_aggregator: MarketProbabilityAggregator,
        db_manager: DatabaseManager
    ):
        """Inicializa el engine con todos los servicios necesarios."""
        
    async def simulate_match(
        self,
        expected_goals_result: ExpectedGoalsResult
    ) -> SimulationResult:
        """
        Simula un partido completo.
        
        Flujo:
        1. Valida inputs (expected_home_goals, expected_away_goals not null)
        2. Calcula distribuciones de Poisson para ambos equipos
        3. Construye matriz de marcadores
        4. Agrega probabilidades por mercado
        5. Almacena en base de datos
        6. Retorna SimulationResult
        
        Maneja errores retornando SimulationResult con error_message.
        """
        
    async def simulate_batch(
        self,
        expected_goals_results: List[ExpectedGoalsResult]
    ) -> List[SimulationResult]:
        """
        Simula múltiples partidos de forma concurrente.
        
        Usa asyncio.gather para procesamiento paralelo.
        Retorna resultados en el mismo orden que inputs.
        """
        
    async def store_simulation(
        self,
        result: SimulationResult
    ) -> None:
        """
        Almacena resultado de simulación en base de datos.
        
        Usa UPSERT (ON CONFLICT DO UPDATE) para idempotencia.
        """
```

**Dependencias**:
- `GoalDistributionService`
- `ScoreMatrixBuilder`
- `MarketProbabilityAggregator`
- `DatabaseManager`
- `Logger`
- `Metrics`

**Detalles de Implementación**:
- Validación de inputs al inicio
- Try/except para manejo de errores
- Logging de cada paso
- Métricas de performance
- Procesamiento concurrente con `asyncio.gather`
- Transacciones de DB para atomicidad


## Data Models

### Modelos de Dominio

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID

# Ya definidos en las interfaces de componentes:
# - GoalDistribution
# - ScoreMatrix
# - MarketProbabilities
# - SimulationResult

# Modelo de entrada (del Paso 2)
@dataclass
class ExpectedGoalsResult:
    """Salida del Expected Goals Engine (Paso 2)."""
    match_id: Optional[UUID]
    expected_home_goals: Optional[float]
    expected_away_goals: Optional[float]
    error_message: Optional[str] = None
```

### Esquema de Base de Datos

**Nueva Tabla: match_simulations**

```sql
CREATE TABLE match_simulations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id UUID NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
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
    simulation_timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    -- Constraints
    CONSTRAINT unique_match_simulation UNIQUE (match_id),
    CONSTRAINT valid_1x2_probs CHECK (
        ABS((prob_home_win + prob_draw + prob_away_win) - 1.0) < 0.01
    ),
    CONSTRAINT valid_ou_probs CHECK (
        ABS((prob_over_25 + prob_under_25) - 1.0) < 0.01
    ),
    CONSTRAINT valid_btts_probs CHECK (
        ABS((prob_btts_yes + prob_btts_no) - 1.0) < 0.01
    )
);

-- Índices
CREATE INDEX idx_match_simulations_match_id ON match_simulations(match_id);
CREATE INDEX idx_match_simulations_timestamp ON match_simulations(simulation_timestamp);

-- Trigger para updated_at
CREATE TRIGGER update_match_simulations_updated_at
    BEFORE UPDATE ON match_simulations
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
```

### Queries SQL Principales

**Query 1: Insertar/Actualizar Simulación**
```sql
INSERT INTO match_simulations (
    match_id, expected_home_goals, expected_away_goals,
    prob_home_win, prob_draw, prob_away_win,
    prob_over_25, prob_under_25,
    prob_btts_yes, prob_btts_no,
    score_matrix_json, simulation_timestamp
) VALUES (
    :match_id, :expected_home_goals, :expected_away_goals,
    :prob_home_win, :prob_draw, :prob_away_win,
    :prob_over_25, :prob_under_25,
    :prob_btts_yes, :prob_btts_no,
    :score_matrix_json, :simulation_timestamp
)
ON CONFLICT (match_id) DO UPDATE SET
    expected_home_goals = EXCLUDED.expected_home_goals,
    expected_away_goals = EXCLUDED.expected_away_goals,
    prob_home_win = EXCLUDED.prob_home_win,
    prob_draw = EXCLUDED.prob_draw,
    prob_away_win = EXCLUDED.prob_away_win,
    prob_over_25 = EXCLUDED.prob_over_25,
    prob_under_25 = EXCLUDED.prob_under_25,
    prob_btts_yes = EXCLUDED.prob_btts_yes,
    prob_btts_no = EXCLUDED.prob_btts_no,
    score_matrix_json = EXCLUDED.score_matrix_json,
    simulation_timestamp = EXCLUDED.simulation_timestamp,
    updated_at = NOW();
```

**Query 2: Obtener Simulación por Match ID**
```sql
SELECT * FROM match_simulations
WHERE match_id = :match_id;
```

**Query 3: Obtener Simulaciones Recientes**
```sql
SELECT ms.*, m.home_team, m.away_team, m.fecha
FROM match_simulations ms
JOIN matches m ON ms.match_id = m.id
WHERE ms.simulation_timestamp > :since
ORDER BY ms.simulation_timestamp DESC
LIMIT :limit;
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Poisson Distribution Normalization

*For any* expected_goals value in range [0.1, 5.0], the sum of Poisson probabilities P(0) + P(1) + ... + P(6) should be within 0.001 of 1.0 after normalization.

**Validates: Requirements 1.1, 1.2, 1.3, 1.4**

### Property 2: Score Matrix Completeness

*For any* pair of goal distributions, the score matrix should contain exactly 49 entries with keys in format "i-j" where i, j ∈ [0, 6], and the sum of all probabilities should be within 0.001 of 1.0.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.5**

### Property 3: 1X2 Market Consistency

*For any* score matrix, prob_home_win + prob_draw + prob_away_win should be within 0.001 of 1.0, and when expected_home_goals > expected_away_goals, prob_home_win should be greater than prob_away_win.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.6**

### Property 4: Over/Under Market Consistency

*For any* score matrix, prob_over_25 + prob_under_25 should be within 0.001 of 1.0, and when expected_home_goals + expected_away_goals > 2.5, prob_over_25 should be greater than 0.5.

**Validates: Requirements 4.1, 4.2, 4.3, 4.5, 4.6**

### Property 5: BTTS Market Consistency

*For any* score matrix, prob_btts_yes + prob_btts_no should be within 0.001 of 1.0, and when both expected_home_goals > 1.0 and expected_away_goals > 1.0, prob_btts_yes should be greater than 0.5.

**Validates: Requirements 5.1, 5.2, 5.3, 5.5**

### Property 6: Reproducibility (Idempotence)

*For any* ExpectedGoalsResult input, simulating the same match multiple times should produce identical SimulationResult outputs with all probabilities matching to 4 decimal places.

**Validates: Requirements 8.1, 8.2, 8.3, 8.4**

### Property 7: Score Matrix Independence

*For any* home and away goal distributions, P(home=i, away=j) should equal P(home=i) * P(away=j), demonstrating statistical independence of home and away goals.

**Validates: Requirements 2.2**

### Property 8: Probability Bounds

*For all* SimulationResult outputs, every individual probability (market probabilities and score matrix entries) should be in the range [0.0, 1.0] inclusive.

**Validates: Requirements 9.5**

### Property 9: Market Aggregation Correctness

*For any* score matrix, manually summing probabilities for home wins (i > j) should equal prob_home_win, manually summing for over 2.5 (i + j > 2) should equal prob_over_25, and manually summing for BTTS yes (i > 0 AND j > 0) should equal prob_btts_yes.

**Validates: Requirements 3.1, 4.1, 5.1**

### Property 10: Input Validation

*For any* expected_goals value outside the range [0.1, 5.0], the system should return an error rather than attempting calculation.

**Validates: Requirements 10.1, 10.2, 10.3, 10.4**


## Implementation Details

### Fórmulas Matemáticas

**Distribución de Poisson**:
```
P(k goles) = (λ^k * e^-λ) / k!

donde:
- λ = expected_goals
- k = número de goles (0, 1, 2, 3, 4, 5, 6)
- e = constante de Euler (2.71828...)
```

**Probabilidad de Marcador**:
```
P(home=i, away=j) = P(home=i) * P(away=j)

Asume independencia estadística entre goles de ambos equipos.
```

**Agregación 1X2**:
```
prob_home_win = Σ P(i-j) para todo i > j
prob_draw = Σ P(i-j) para todo i = j
prob_away_win = Σ P(i-j) para todo i < j
```

**Agregación Over/Under 2.5**:
```
prob_over_25 = Σ P(i-j) para todo i + j > 2
prob_under_25 = Σ P(i-j) para todo i + j ≤ 2

Nota: 2.5 es el threshold, por lo que 3+ goles = over, 0-2 goles = under
```

**Agregación BTTS**:
```
prob_btts_yes = Σ P(i-j) para todo i > 0 AND j > 0
prob_btts_no = Σ P(i-j) para todo i = 0 OR j = 0
```

### Manejo de Errores

**Errores de Validación**:
- `expected_goals < 0.1`: "Invalid expected goals: value too low"
- `expected_goals > 5.0`: "Invalid expected goals: value too high"
- `expected_goals is None`: "Missing expected goals value"

**Errores de Cálculo**:
- Overflow en factorial: "Calculation overflow in Poisson distribution"
- Suma de probabilidades fuera de rango: "Probability sum out of valid range"

**Errores de Base de Datos**:
- Foreign key violation: "Match ID not found in matches table"
- Constraint violation: "Probability consistency check failed"

### Performance Optimizations

1. **Caching de Factoriales**: Pre-calcular factoriales 0! a 6! (solo 7 valores)
2. **Batch DB Operations**: Usar `executemany` para inserts múltiples
3. **Async Processing**: `asyncio.gather` para simulaciones concurrentes
4. **JSON Serialization**: Usar `orjson` para serialización rápida de score_matrix
5. **Connection Pooling**: Pool de conexiones DB para reducir overhead

### Logging Strategy

**Niveles de Log**:
- `DEBUG`: Valores intermedios de cálculos (distribuciones, matrices)
- `INFO`: Inicio/fin de simulaciones, conteo de batch
- `WARNING`: Normalización aplicada, valores cerca de límites
- `ERROR`: Validación fallida, errores de cálculo, errores de DB

**Métricas a Registrar**:
- Tiempo de cálculo por simulación
- Throughput de batch processing (matches/segundo)
- Tasa de normalización aplicada
- Distribución de expected_goals en inputs


## Integration Points

### Input: Expected Goals Engine (Paso 2)

**Formato de Entrada**:
```python
@dataclass
class ExpectedGoalsResult:
    match_id: Optional[UUID]
    expected_home_goals: Optional[float]  # Rango típico: 0.4 - 2.8
    expected_away_goals: Optional[float]  # Rango típico: 0.3 - 2.3
    error_message: Optional[str] = None
```

**Integración**:
- El Match Simulation Engine recibe ExpectedGoalsResult del Expected Goals Engine
- Si error_message no es None, propaga el error sin intentar simulación
- Valida que expected_home_goals y expected_away_goals no sean None

### Output: Probability Calculator (Paso 4)

**Formato de Salida**:
```python
@dataclass
class SimulationResult:
    match_id: Optional[UUID]
    expected_home_goals: float
    expected_away_goals: float
    prob_home_win: float
    prob_draw: float
    prob_away_win: float
    prob_over_25: float
    prob_under_25: float
    prob_btts_yes: float
    prob_btts_no: float
    score_matrix: Dict[str, float]
    top_10_scores: List[tuple[str, float]]
    simulation_timestamp: datetime
    error_message: Optional[str] = None
```

**Integración**:
- El Paso 4 (Probability Calculator) leerá de la tabla `match_simulations`
- Usará las probabilidades calculadas para comparar con odds del mercado
- Accederá a score_matrix_json para análisis detallados si es necesario

### Database: Matches Table (Paso 1)

**Relación**:
- `match_simulations.match_id` → `matches.id` (foreign key)
- Permite join para obtener información del partido (equipos, fecha, liga)

### CLI Integration

**Comandos a Implementar**:

```bash
# Simular un partido con xG específicos
python main.py simulate-match --home-xg 1.78 --away-xg 1.21

# Simular todos los partidos de una liga con status NS (not started)
python main.py batch-simulate --league-id <uuid> --status NS

# Ver simulaciones recientes
python main.py list-simulations --limit 10

# Re-simular un partido específico
python main.py resimulate --match-id <uuid>
```

**Formato de Salida CLI**:
```
Match Simulation Results
========================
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


## Testing Strategy

### Unit Tests

**GoalDistributionService**:
- Test Poisson formula correctness for known values
- Test normalization when sum < 0.999
- Test validation of expected_goals range
- Test edge cases (0.1, 5.0)

**ScoreMatrixBuilder**:
- Test matrix completeness (49 entries)
- Test probability calculation (independence)
- Test sum of probabilities ≈ 1.0
- Test top 10 ordering

**MarketProbabilityAggregator**:
- Test 1X2 aggregation correctness
- Test Over/Under aggregation correctness
- Test BTTS aggregation correctness
- Test consistency checks (sums ≈ 1.0)

**MatchSimulationEngine**:
- Test orchestration flow
- Test error handling
- Test batch processing
- Test database storage

### Property-Based Tests (Hypothesis)

**Property 1: Distribution Normalization**
```python
@given(expected_goals=st.floats(min_value=0.1, max_value=5.0))
def test_distribution_sums_to_one(expected_goals):
    dist = service.calculate_poisson_distribution(expected_goals)
    assert abs(sum(dist.probabilities) - 1.0) < 0.001
```

**Property 2: Score Matrix Independence**
```python
@given(
    home_xg=st.floats(min_value=0.1, max_value=5.0),
    away_xg=st.floats(min_value=0.1, max_value=5.0)
)
def test_score_independence(home_xg, away_xg):
    home_dist = service.calculate_poisson_distribution(home_xg)
    away_dist = service.calculate_poisson_distribution(away_xg)
    matrix = builder.build_score_matrix(home_dist, away_dist)
    
    for i in range(7):
        for j in range(7):
            key = f"{i}-{j}"
            expected = home_dist.probabilities[i] * away_dist.probabilities[j]
            assert abs(matrix.probabilities[key] - expected) < 0.000001
```

**Property 3: Market Consistency**
```python
@given(
    home_xg=st.floats(min_value=0.1, max_value=5.0),
    away_xg=st.floats(min_value=0.1, max_value=5.0)
)
def test_market_probabilities_sum_to_one(home_xg, away_xg):
    result = engine.simulate_match(ExpectedGoalsResult(
        match_id=None,
        expected_home_goals=home_xg,
        expected_away_goals=away_xg
    ))
    
    # 1X2
    assert abs(result.prob_home_win + result.prob_draw + result.prob_away_win - 1.0) < 0.001
    # Over/Under
    assert abs(result.prob_over_25 + result.prob_under_25 - 1.0) < 0.001
    # BTTS
    assert abs(result.prob_btts_yes + result.prob_btts_no - 1.0) < 0.001
```

**Property 4: Reproducibility**
```python
@given(
    home_xg=st.floats(min_value=0.1, max_value=5.0),
    away_xg=st.floats(min_value=0.1, max_value=5.0)
)
def test_reproducibility(home_xg, away_xg):
    input_data = ExpectedGoalsResult(
        match_id=None,
        expected_home_goals=home_xg,
        expected_away_goals=away_xg
    )
    
    result1 = engine.simulate_match(input_data)
    result2 = engine.simulate_match(input_data)
    
    assert result1.prob_home_win == result2.prob_home_win
    assert result1.prob_draw == result2.prob_draw
    assert result1.prob_away_win == result2.prob_away_win
    assert result1.score_matrix == result2.score_matrix
```

**Property 5: Monotonicity**
```python
@given(
    base_xg=st.floats(min_value=0.5, max_value=2.0),
    increment=st.floats(min_value=0.1, max_value=1.0)
)
def test_higher_xg_increases_over_probability(base_xg, increment):
    result1 = engine.simulate_match(ExpectedGoalsResult(
        match_id=None,
        expected_home_goals=base_xg,
        expected_away_goals=base_xg
    ))
    
    result2 = engine.simulate_match(ExpectedGoalsResult(
        match_id=None,
        expected_home_goals=base_xg + increment,
        expected_away_goals=base_xg + increment
    ))
    
    assert result2.prob_over_25 > result1.prob_over_25
```

### Integration Tests

**Database Integration**:
- Test UPSERT behavior (insert then update)
- Test foreign key constraints
- Test probability constraints
- Test JSON serialization/deserialization

**End-to-End Flow**:
- Test complete flow from ExpectedGoalsResult to database storage
- Test batch processing with real database
- Test CLI commands

### Performance Tests

**Benchmarks**:
- Single simulation: < 100ms
- Batch 100 simulations: < 10 seconds
- Poisson calculation: < 10ms

**Load Tests**:
- Concurrent simulations (10, 50, 100 simultaneous)
- Memory usage under load
- Database connection pool behavior

