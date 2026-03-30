# Design Document: Goals Prediction Engine

## Overview

El motor de cálculo de Expected Goals (xG) es un sistema que estima el número esperado de goles que anotarán los equipos local y visitante en partidos futuros. Este sistema representa el Paso 2 del roadmap de predicciones deportivas y se construye sobre los datos recolectados en el Paso 1 (Sports Betting API Integration).

### Objetivos del Sistema

1. Calcular estadísticas históricas de equipos (temporada completa y forma reciente)
2. Calcular promedios de liga para normalización
3. Convertir estadísticas en ratings comparables (ataque y defensa)
4. Calcular goles esperados para partidos futuros
5. Soportar backtesting con fechas de referencia históricas
6. Procesar múltiples partidos de forma eficiente y concurrente

### Decisiones Técnicas Clave

- **Lenguaje**: Python 3.11+ - Consistencia con el Paso 1, excelente para cálculos numéricos
- **Base de Datos**: PostgreSQL - Acceso a la tabla `matches` del Paso 1
- **ORM**: SQLAlchemy - Queries eficientes con soporte async
- **Modelos de Datos**: Dataclasses - Estructuras ligeras y type-safe
- **Concurrencia**: asyncio - Procesamiento paralelo de múltiples partidos
- **Testing**: Hypothesis - Property-based testing para validar fórmulas matemáticas

### Principios de Diseño

1. **Reproducibilidad**: Usar `reference_date` para simular conocimiento disponible en un momento específico
2. **Performance**: Cálculos < 50ms por partido, soporte para 100 partidos simultáneos
3. **Separación de Responsabilidades**: Cada servicio tiene una responsabilidad clara
4. **Null Safety**: Manejo explícito de datos faltantes (equipos nuevos, ligas sin historial)
5. **Testabilidad**: Todas las fórmulas son funciones puras, fáciles de testear

### Flujo de Cálculo

```
Match Request (home_team, away_team, league_id, reference_date)
    ↓
TeamStatisticsService
    ├─→ Season Statistics (home/away context)
    └─→ Recent Form (last 5 matches)
    ↓
LeagueStatisticsService
    └─→ League Averages (normalization)
    ↓
RatingCalculator
    ├─→ Attack Rating (weighted: season 60% + recent 40%)
    └─→ Defense Rating (weighted: season 60% + recent 40%)
    ↓
ExpectedGoalsCalculator
    ├─→ expected_home_goals = league_avg * home_attack * away_defense * 1.10
    └─→ expected_away_goals = league_avg * away_attack * home_defense
    ↓
Result (match_id, expected_home_goals, expected_away_goals)
```

## Architecture

### Arquitectura de Alto Nivel

```mermaid
graph TB
    subgraph "Data Layer - From Step 1"
        DB[(PostgreSQL<br/>matches table)]
    end
    
    subgraph "Statistics Layer"
        TSS[TeamStatisticsService]
        LSS[LeagueStatisticsService]
    end
    
    subgraph "Calculation Layer"
        RC[RatingCalculator]
        EGC[ExpectedGoalsCalculator]
    end
    
    subgraph "Orchestration"
        Engine[ExpectedGoalsEngine]
    end
    
    subgraph "Infrastructure"
        Logger[Logging System]
        Metrics[Performance Metrics]
    end
    
    Engine -->|Query Team Stats| TSS
    Engine -->|Query League Stats| LSS
    TSS -->|SQL Queries| DB
    LSS -->|SQL Queries| DB
    
    Engine -->|Team Stats + League Averages| RC
    RC -->|Attack/Defense Ratings| EGC
    EGC -->|Expected Goals| Engine
    
    TSS -.->|Logs| Logger
    LSS -.->|Logs| Logger
    RC -.->|Logs| Logger
    EGC -.->|Logs| Logger
    
    Engine -.->|Performance Metrics| Metrics
```

### Flujo de Datos Detallado

**Paso 1: Recolección de Estadísticas de Equipo**
1. `TeamStatisticsService` recibe: `team_name`, `league_id`, `reference_date`
2. Query a DB: `SELECT * FROM matches WHERE (home_team = ? OR away_team = ?) AND league_id = ? AND fecha < ? AND status = 'finished'`
3. Separa matches en home/away
4. Calcula promedios:
   - Home: `avg_home_goals_scored`, `avg_home_goals_conceded`, `avg_home_xg`, `avg_home_xga`
   - Away: `avg_away_goals_scored`, `avg_away_goals_conceded`, `avg_away_xg`, `avg_away_xga`
5. Calcula forma reciente (últimos 5 partidos): `last5_goals_scored`, `last5_goals_conceded`, `last5_xg`, `last5_xga`

**Paso 2: Recolección de Promedios de Liga**
1. `LeagueStatisticsService` recibe: `league_id`, `season`
2. Query a DB: `SELECT * FROM matches WHERE league_id = ? AND season = ? AND status = 'finished'`
3. Calcula promedios:
   - `league_avg_home_goals`
   - `league_avg_away_goals`
   - `league_avg_home_xg`
   - `league_avg_away_xg`

**Paso 3: Cálculo de Ratings**
1. `RatingCalculator` recibe: team stats + league averages
2. Para Attack Rating:
   - `weighted_season_attack = (0.7 * avg_xg_for + 0.3 * avg_goals_for) / league_avg_xg`
   - `weighted_recent_attack = (0.7 * last5_xg + 0.3 * last5_goals_scored) / league_avg_xg`
   - `Attack_Rating = 0.6 * weighted_season_attack + 0.4 * weighted_recent_attack`
3. Para Defense Rating:
   - `weighted_season_defense = (0.7 * avg_xga + 0.3 * avg_goals_conceded) / league_avg_xga`
   - `weighted_recent_defense = (0.7 * last5_xga + 0.3 * last5_goals_conceded) / league_avg_xga`
   - `Defense_Rating = 0.6 * weighted_season_defense + 0.4 * weighted_recent_defense`

**Paso 4: Cálculo de Expected Goals**
1. `ExpectedGoalsCalculator` recibe: ratings + league averages
2. Calcula:
   - `expected_home_goals = league_avg_home_goals * home_Attack_Rating * away_Defense_Rating * 1.10`
   - `expected_away_goals = league_avg_away_goals * away_Attack_Rating * home_Defense_Rating`
3. Formatea a 2 decimales
4. Retorna resultado

### Patrones de Diseño

- **Service Layer Pattern**: Servicios especializados para estadísticas de equipo y liga
- **Strategy Pattern**: Diferentes estrategias de cálculo para home/away
- **Null Object Pattern**: Manejo de datos faltantes con valores null explícitos
- **Async/Await Pattern**: Procesamiento concurrente de múltiples partidos
- **Pure Functions**: Todas las fórmulas son funciones puras sin efectos secundarios

## Components and Interfaces

### 1. TeamStatisticsService

**Responsabilidad**: Calcular estadísticas históricas de un equipo específico, separando contexto de local/visitante y forma reciente.

**Interfaz Pública**:

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

@dataclass
class TeamSeasonStatistics:
    """Estadísticas de temporada completa de un equipo."""
    team_name: str
    league_id: UUID
    # Home statistics
    avg_home_goals_scored: Optional[float]
    avg_home_goals_conceded: Optional[float]
    avg_home_xg: Optional[float]
    avg_home_xga: Optional[float]
    home_matches_count: int
    # Away statistics
    avg_away_goals_scored: Optional[float]
    avg_away_goals_conceded: Optional[float]
    avg_away_xg: Optional[float]
    avg_away_xga: Optional[float]
    away_matches_count: int

@dataclass
class TeamRecentForm:
    """Estadísticas de forma reciente (últimos 5 partidos)."""
    team_name: str
    last5_goals_scored: Optional[float]
    last5_goals_conceded: Optional[float]
    last5_xg: Optional[float]
    last5_xga: Optional[float]
    matches_count: int  # Puede ser < 5 si el equipo es nuevo

class TeamStatisticsService:
    def __init__(self, db_manager: DatabaseManager):
        """Inicializa el servicio con acceso a la base de datos."""
        
    async def get_season_statistics(
        self,
        team_name: str,
        league_id: UUID,
        reference_date: datetime
    ) -> TeamSeasonStatistics:
        """
        Calcula estadísticas de temporada completa para un equipo.
        
        Retorna null para todas las estadísticas si el equipo no tiene
        partidos finalizados antes de reference_date.
        """
        
    async def get_recent_form(
        self,
        team_name: str,
        league_id: UUID,
        reference_date: datetime
    ) -> TeamRecentForm:
        """
        Calcula estadísticas de los últimos 5 partidos finalizados.
        
        Si el equipo tiene < 5 partidos, usa todos los disponibles.
        Retorna null para estadísticas si no hay partidos.
        """
```

**Dependencias**:
- `DatabaseManager`: Para queries a la tabla `matches`
- `Logger`: Para registrar operaciones y errores

**Detalles de Implementación**:
- Query eficiente con índices en `home_team`, `away_team`, `league_id`, `fecha`, `status`
- Separa matches en dos listas: home (donde `home_team = team_name`) y away (donde `away_team = team_name`)
- Para xG: excluye matches con `home_xg IS NULL` o `away_xg IS NULL` del cálculo de promedios xG
- Para goles: incluye todos los matches finalizados
- Para forma reciente: ordena por `fecha DESC` y toma los primeros 5
- Maneja equipos nuevos retornando null para todas las estadísticas

### 2. LeagueStatisticsService

**Responsabilidad**: Calcular promedios de liga para normalizar el rendimiento de equipos.

**Interfaz Pública**:

```python
@dataclass
class LeagueAverages:
    """Promedios de liga para normalización."""
    league_id: UUID
    season: int
    league_avg_home_goals: Optional[float]
    league_avg_away_goals: Optional[float]
    league_avg_home_xg: Optional[float]
    league_avg_away_xg: Optional[float]
    matches_count: int

class LeagueStatisticsService:
    def __init__(self, db_manager: DatabaseManager):
        """Inicializa el servicio con acceso a la base de datos."""
        
    async def get_league_averages(
        self,
        league_id: UUID,
        season: int
    ) -> LeagueAverages:
        """
        Calcula promedios de liga para una temporada.
        
        Retorna null para todos los promedios si la liga no tiene
        partidos finalizados en esa temporada.
        """
```

**Dependencias**:
- `DatabaseManager`: Para queries a la tabla `matches`
- `Logger`: Para registrar operaciones

**Detalles de Implementación**:
- Query: `SELECT * FROM matches WHERE league_id = ? AND season = ? AND status = 'finished'`
- Calcula promedios simples: `SUM(column) / COUNT(*)`
- Para xG: excluye matches con valores null del cálculo
- Para goles: incluye todos los matches finalizados
- Cachea resultados por liga/temporada (los promedios no cambian frecuentemente)

### 3. RatingCalculator

**Responsabilidad**: Convertir estadísticas brutas en ratings normalizados y comparables.

**Interfaz Pública**:

```python
@dataclass
class TeamRatings:
    """Ratings de ataque y defensa de un equipo."""
    team_name: str
    attack_rating: Optional[float]
    defense_rating: Optional[float]
    is_home: bool  # Indica si los ratings son para contexto de local

class RatingCalculator:
    def calculate_attack_rating(
        self,
        team_stats: TeamSeasonStatistics,
        recent_form: TeamRecentForm,
        league_averages: LeagueAverages,
        is_home: bool
    ) -> Optional[float]:
        """
        Calcula Attack Rating ponderado.
        
        Fórmula:
        - weighted_season = (0.7 * avg_xg + 0.3 * avg_goals) / league_avg_xg
        - weighted_recent = (0.7 * last5_xg + 0.3 * last5_goals) / league_avg_xg
        - attack_rating = 0.6 * weighted_season + 0.4 * weighted_recent
        
        Usa avg_home_xg/avg_home_goals si is_home=True, sino avg_away_xg/avg_away_goals.
        Retorna null si cualquier estadística requerida es null.
        """
        
    def calculate_defense_rating(
        self,
        team_stats: TeamSeasonStatistics,
        recent_form: TeamRecentForm,
        league_averages: LeagueAverages,
        is_home: bool
    ) -> Optional[float]:
        """
        Calcula Defense Rating ponderado.
        
        Fórmula:
        - weighted_season = (0.7 * avg_xga + 0.3 * avg_goals_conceded) / league_avg_xga
        - weighted_recent = (0.7 * last5_xga + 0.3 * last5_goals_conceded) / league_avg_xga
        - defense_rating = 0.6 * weighted_season + 0.4 * weighted_recent
        
        Usa avg_home_xga/avg_home_goals_conceded si is_home=True, sino away.
        Retorna null si cualquier estadística requerida es null.
        """
        
    def calculate_team_ratings(
        self,
        team_stats: TeamSeasonStatistics,
        recent_form: TeamRecentForm,
        league_averages: LeagueAverages,
        is_home: bool
    ) -> TeamRatings:
        """
        Calcula ambos ratings (ataque y defensa) para un equipo.
        """
```

**Dependencias**:
- Ninguna (funciones puras)

**Detalles de Implementación**:
- Todas las funciones son puras (sin efectos secundarios)
- Validación de null: si cualquier input es null, retorna null
- Ponderación: xG tiene más peso (70%) que goles (30%)
- Temporada tiene más peso (60%) que forma reciente (40%)
- Ratings típicos están en rango 0.5 - 1.5 (1.0 = promedio de liga)

### 4. ExpectedGoalsCalculator

**Responsabilidad**: Calcular goles esperados para un partido usando ratings y promedios de liga.

**Interfaz Pública**:

```python
@dataclass
class ExpectedGoalsResult:
    """Resultado del cálculo de goles esperados."""
    match_id: Optional[UUID]
    expected_home_goals: Optional[float]
    expected_away_goals: Optional[float]
    error_message: Optional[str] = None

class ExpectedGoalsCalculator:
    HOME_ADVANTAGE_FACTOR = 1.10
    
    def calculate_expected_goals(
        self,
        home_ratings: TeamRatings,
        away_ratings: TeamRatings,
        league_averages: LeagueAverages
    ) -> tuple[Optional[float], Optional[float]]:
        """
        Calcula goles esperados para ambos equipos.
        
        Fórmulas:
        - expected_home_goals = league_avg_home_goals * home_attack * away_defense * 1.10
        - expected_away_goals = league_avg_away_goals * away_attack * home_defense
        
        Retorna (None, None) si cualquier rating o promedio requerido es null.
        Formatea resultados a 2 decimales.
        """
```

**Dependencias**:
- Ninguna (función pura)

**Detalles de Implementación**:
- Constante `HOME_ADVANTAGE_FACTOR = 1.10` (ventaja del local)
- Validación de null: si cualquier input es null, retorna (None, None)
- Redondeo a 2 decimales: `round(value, 2)`
- Fórmulas multiplicativas: combina ratings con promedios de liga

### 5. ExpectedGoalsEngine (Orchestrator)

**Responsabilidad**: Orquestar el flujo completo de cálculo de goles esperados.

**Interfaz Pública**:

```python
@dataclass
class MatchPredictionRequest:
    """Request para calcular goles esperados de un partido."""
    match_id: Optional[UUID] = None
    home_team: str
    away_team: str
    league_id: UUID
    reference_date: datetime

class ExpectedGoalsEngine:
    def __init__(
        self,
        team_stats_service: TeamStatisticsService,
        league_stats_service: LeagueStatisticsService,
        rating_calculator: RatingCalculator,
        xg_calculator: ExpectedGoalsCalculator
    ):
        """Inicializa el engine con todos los servicios necesarios."""
        
    async def calculate_expected_goals(
        self,
        request: MatchPredictionRequest
    ) -> ExpectedGoalsResult:
        """
        Calcula goles esperados para un partido.
        
        Flujo:
        1. Valida inputs (home_team, away_team, league_id, reference_date)
        2. Obtiene estadísticas de ambos equipos
        3. Obtiene promedios de liga
        4. Calcula ratings de ambos equipos
        5. Calcula goles esperados
        6. Retorna resultado formateado
        
        Maneja errores retornando ExpectedGoalsResult con error_message.
        """
        
    async def calculate_batch(
        self,
        requests: list[MatchPredictionRequest]
    ) -> list[ExpectedGoalsResult]:
        """
        Calcula goles esperados para múltiples partidos de forma concurrente.
        
        Usa asyncio.gather para procesamiento paralelo.
        """
```

**Dependencias**:
- `TeamStatisticsService`
- `LeagueStatisticsService`
- `RatingCalculator`
- `ExpectedGoalsCalculator`
- `Logger`
- `Metrics`

**Detalles de Implementación**:
- Validación de inputs al inicio
- Manejo de errores con try/except
- Logging de cada paso del cálculo
- Métricas de performance (tiempo de ejecución)
- Procesamiento concurrente con `asyncio.gather`
- Retorna resultados parciales si algunos cálculos fallan

## Data Models

### Modelos de Dominio

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

# Ya definidos en las interfaces de componentes:
# - TeamSeasonStatistics
# - TeamRecentForm
# - LeagueAverages
# - TeamRatings
# - ExpectedGoalsResult
# - MatchPredictionRequest

@dataclass
class Match:
    """
    Modelo de Match de la base de datos (del Paso 1).
    Solo incluimos los campos que necesitamos para este sistema.
    """
    id: UUID
    external_id: int
    league_id: UUID
    league_name: str
    fecha: datetime
    home_team: str
    away_team: str
    status: str
    home_goals: Optional[int]
    away_goals: Optional[int]
    home_xg: Optional[float]
    away_xg: Optional[float]
```

### Esquema de Base de Datos

Este sistema **no crea nuevas tablas**. Usa la tabla `matches` creada en el Paso 1:

```sql
-- Tabla existente del Paso 1
CREATE TABLE matches (
    id UUID PRIMARY KEY,
    external_id INTEGER UNIQUE NOT NULL,
    league_id UUID NOT NULL REFERENCES leagues(id) ON DELETE CASCADE,
    league_name VARCHAR(255) NOT NULL,
    fecha TIMESTAMP WITH TIME ZONE NOT NULL,
    home_team VARCHAR(255) NOT NULL,
    away_team VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL,
    home_goals INTEGER,
    away_goals INTEGER,
    home_xg DECIMAL(4,2),
    away_xg DECIMAL(4,2),
    odds_over_25 DECIMAL(6,2),
    odds_under_25 DECIMAL(6,2),
    odds_timestamp TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Índices relevantes para este sistema
CREATE INDEX idx_matches_home_team ON matches(home_team);
CREATE INDEX idx_matches_away_team ON matches(away_team);
CREATE INDEX idx_matches_league_id ON matches(league_id);
CREATE INDEX idx_matches_fecha ON matches(fecha);
CREATE INDEX idx_matches_status ON matches(status);
```

### Queries SQL Principales

**Query 1: Estadísticas de Equipo (Home)**
```sql
SELECT 
    AVG(home_goals) as avg_home_goals_scored,
    AVG(away_goals) as avg_home_goals_conceded,
    AVG(home_xg) as avg_home_xg,
    AVG(away_xg) as avg_home_xga,
    COUNT(*) as home_matches_count
FROM matches
WHERE home_team = :team_name
  AND league_id = :league_id
  AND fecha < :reference_date
  AND status = 'finished';
```

**Query 2: Estadísticas de Equipo (Away)**
```sql
SELECT 
    AVG(away_goals) as avg_away_goals_scored,
    AVG(home_goals) as avg_away_goals_conceded,
    AVG(away_xg) as avg_away_xg,
    AVG(home_xg) as avg_away_xga,
    COUNT(*) as away_matches_count
FROM matches
WHERE away_team = :team_name
  AND league_id = :league_id
  AND fecha < :reference_date
  AND status = 'finished';
```

**Query 3: Forma Reciente (Últimos 5 Partidos)**
```sql
SELECT 
    CASE WHEN home_team = :team_name THEN home_goals ELSE away_goals END as goals_scored,
    CASE WHEN home_team = :team_name THEN away_goals ELSE home_goals END as goals_conceded,
    CASE WHEN home_team = :team_name THEN home_xg ELSE away_xg END as xg,
    CASE WHEN home_team = :team_name THEN away_xg ELSE home_xg END as xga
FROM matches
WHERE (home_team = :team_name OR away_team = :team_name)
  AND league_id = :league_id
  AND fecha < :reference_date
  AND status = 'finished'
ORDER BY fecha DESC
LIMIT 5;
```

**Query 4: Promedios de Liga**
```sql
SELECT 
    AVG(home_goals) as league_avg_home_goals,
    AVG(away_goals) as league_avg_away_goals,
    AVG(home_xg) as league_avg_home_xg,
    AVG(away_xg) as league_avg_away_xg,
    COUNT(*) as matches_count
FROM matches
WHERE league_id = :league_id
  AND EXTRACT(YEAR FROM fecha) = :season
  AND status = 'finished';
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Team Statistics Query Filtering

*For any* team, league, and reference date, when retrieving matches for statistics calculation, the system should return only matches where the team participated (as home or away), in the specified league, with fecha before the reference date, and with status='finished'.

**Validates: Requirements 1.1, 1.6**

### Property 2: Home/Away Statistics Separation

*For any* team with both home and away matches, the calculated home statistics (avg_home_goals_scored, avg_home_goals_conceded, avg_home_xg, avg_home_xga) should be computed only from matches where the team was the home team, and away statistics should be computed only from matches where the team was the away team.

**Validates: Requirements 1.2, 1.3, 1.4**

### Property 3: Recent Form Ordering and Limiting

*For any* team with more than 5 finished matches, when calculating recent form statistics, the system should retrieve exactly the 5 most recent matches ordered by fecha in descending order, and calculate statistics across those matches regardless of home/away context.

**Validates: Requirements 2.1, 2.2, 2.4**

### Property 4: League Averages Calculation

*For any* league and season, the calculated league averages (league_avg_home_goals, league_avg_away_goals, league_avg_home_xg, league_avg_away_xg) should equal the arithmetic mean of the respective columns across all finished matches in that league and season.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5**

### Property 5: Attack Rating Formula

*For any* team with valid statistics and league averages, the calculated Attack_Rating should equal (0.6 * weighted_season_attack + 0.4 * weighted_recent_attack), where weighted_season_attack = (0.7 * avg_xg_for + 0.3 * avg_goals_for) / league_avg_xg and weighted_recent_attack = (0.7 * last5_xg + 0.3 * last5_goals_scored) / league_avg_xg, using home-specific statistics when is_home=True and away-specific statistics when is_home=False.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5**

### Property 6: Defense Rating Formula

*For any* team with valid statistics and league averag