# Diseño Técnico: Validación y Mejora del Modelo

## Visión General

Este diseño cubre 3 sprints incrementales para validar y mejorar el sistema de value betting. Sprint 1 establece confianza en los datos (xG real), Sprint 2 valida estadísticamente el modelo (calibración + walk-forward), y Sprint 3 mejora el modelo con correcciones matemáticas (Dixon-Coles + pesos + truncamiento). Cada sprint tiene criterios go/no-go que condicionan la ejecución del siguiente.

### Estado Actual del Sistema

```
Pipeline actual:
  TeamStatisticsService → LeagueStatisticsService → LambdaCalculator → PoissonModel → PickSelector
  (xG de temporada)       (promedios de liga)        (3 capas)          (Over/Under)   (mejor pick)

Backtest actual:
  BacktestEngine → carga picks históricos de value_picks → calcula métricas
  (NO es walk-forward, usa datos post-hoc)
```

### Flujo Objetivo Post-Sprints

```
Sprint 1: Datos limpios
  ResyncScript (ya existe) → CoverageAnalyzer (nuevo) → DataQualityConfig (nuevo)
  → Ligas activas/inactivas con cobertura xG verificada

Sprint 2: Validación estadística
  WalkForwardBacktester (nuevo) → CalibrationAnalyzer (nuevo) → PerformanceAnalyzer (nuevo)
  → Brier Score, ECE, reliability diagrams, ROI walk-forward por liga/mercado

Sprint 3: Mejora del modelo (condicional)
  DixonColesCorrector (nuevo) → WeightOptimizer (nuevo) → TruncationAnalyzer (nuevo)
  → Comparación versiones, recomendación ganadora
```

## Arquitectura

### Diagrama de Componentes por Sprint

```mermaid
graph TD
    subgraph "Sprint 1 — Confianza en Datos"
        RS[ResyncScript<br/>scripts/resync_real_xg.py<br/>YA EXISTE]
        CA[CoverageAnalyzer<br/>src/application/sync/coverage_analyzer.py<br/>NUEVO]
        DQC[DataQualityConfig<br/>src/domain/models/data_quality_config.py<br/>NUEVO]
        RS --> CA
        CA --> DQC
    end

    subgraph "Sprint 2 — Validación Estadística"
        WFB[WalkForwardBacktester<br/>src/backtest/walk_forward.py<br/>NUEVO]
        CAL[CalibrationAnalyzer<br/>src/backtest/calibration.py<br/>NUEVO]
        PA[PerformanceAnalyzer<br/>src/backtest/performance_analyzer.py<br/>NUEVO]
        WFB --> CAL
        WFB --> PA
    end

    subgraph "Sprint 3 — Mejora del Modelo"
        DCC[DixonColesCorrector<br/>src/domain/services/dixon_coles.py<br/>NUEVO]
        WO[WeightOptimizer<br/>src/backtest/weight_optimizer.py<br/>NUEVO]
        TA[TruncationAnalyzer<br/>src/backtest/truncation_analyzer.py<br/>NUEVO]
    end

    subgraph "Existente"
        EGE[ExpectedGoalsEngine]
        LC[LambdaCalculator]
        PM[PoissonModel]
        PS[PickSelector]
        DB[(PostgreSQL)]
    end

    CA --> DB
    WFB --> EGE
    WFB --> PM
    WFB --> PS
    DCC --> PM
    WO --> WFB
    TA --> PM

    style RS fill:#8BC34A,color:#000
    style CA fill:#4CAF50,color:#fff
    style DQC fill:#4CAF50,color:#fff
    style WFB fill:#2196F3,color:#fff
    style CAL fill:#2196F3,color:#fff
    style PA fill:#2196F3,color:#fff
    style DCC fill:#FF9800,color:#000
    style WO fill:#FF9800,color:#000
    style TA fill:#FF9800,color:#000
```

### Decisiones de Diseño

1. **ResyncScript ya existe** (`scripts/resync_real_xg.py`): Implementa batch processing, rate limiting, retry con backoff, dry-run, y clean-future. Solo procesa partidos con `home_xg IS NULL`. Para Sprint 1 se necesita una modificación menor: opción `--force` para re-procesar TODOS los partidos FT (no solo los NULL), para corregir datos contaminados.

2. **DataQualityConfig separado de LambdaConfig**: `LambdaConfig` contiene SOLO parámetros del cálculo de lambdas (pesos, límites, smoothing, rho). `DataQualityConfig` contiene parámetros de calidad de datos (cobertura mínima xG, ligas activas). Son concerns distintos: uno es modelo, otro es datos.

3. **WalkForwardBacktester es NUEVO, no modifica BacktestEngine**: El `BacktestEngine` existente carga picks post-hoc de `value_picks`. El `WalkForwardBacktester` simula el pipeline completo en orden cronológico por kickoff UTC, recalculando lambdas con datos disponibles hasta T. Son conceptualmente distintos.

4. **CalibrationAnalyzer como componente puro**: Recibe arrays de (probabilidad_predicha, resultado_binario) y calcula métricas. Sin dependencias de DB. Puede usarse tanto con datos de walk-forward como con datos históricos.

5. **DixonColesCorrector modifica la matriz, no el PoissonModel directamente**: Se aplica como post-procesamiento sobre `score_matrix()`. El `PoissonModel` delega a `DixonColesCorrector` cuando `rho != 0`. Esto mantiene el modelo Poisson independiente intacto como baseline.

6. **Sprint 3 es condicional**: Todo Sprint 3 depende del go/no-go de Sprint 2. El `WeightOptimizer` tiene una precondición explícita que rechaza ejecución si no se cumple.

### Dependencia entre Sprints

```
Sprint 1 ──go/no-go──→ Sprint 2 ──go/no-go──→ Sprint 3
  │                       │                       │
  ├─ ResyncScript         ├─ WalkForwardBacktester├─ DixonColesCorrector
  ├─ CoverageAnalyzer     ├─ CalibrationAnalyzer  ├─ WeightOptimizer
  └─ DataQualityConfig    └─ PerformanceAnalyzer  └─ TruncationAnalyzer
```

---

## Sprint 1: Componentes e Interfaces

### 1.1 ResyncScript (Modificación del existente)

**Ubicación:** `scripts/resync_real_xg.py`

**Estado:** YA EXISTE. Implementa `XgResyncService` con:
- `get_matches_to_resync()`: Query partidos FT con mapping API-Football donde `home_xg IS NULL`
- `fetch_xg_from_api()`: Llama `/fixtures?id={id}`, extrae `score.xg.home`/`score.xg.away`
- `update_match_xg()`: Actualiza `home_xg`/`away_xg` en DB
- `resync_batch()`: Procesa lotes con rate limiting (0.6s entre requests)
- `clean_future_xg()`: Limpia xG de partidos NS
- Retry con backoff exponencial (3 intentos), pausa 60s en HTTP 429

**Modificación necesaria:** Agregar flag `--force` para re-procesar partidos FT que YA tienen xG (para corregir datos contaminados del pipeline anterior).

```python
# Cambio en get_matches_to_resync():
async def get_matches_to_resync(self, batch_size: int = 100, force: bool = False):
    """Obtiene partidos FT con mapping API-Football que necesitan xG."""
    async with self.db._get_session() as session:
        from sqlalchemy import text
        
        # Si force=True, re-procesar TODOS los FT con mapping
        null_filter = "" if force else "AND m.home_xg IS NULL"
        
        rows = await session.execute(text(f"""
            SELECT m.id, mem.external_id::int as fixture_id,
                   m.home_team, m.away_team, m.home_xg, m.away_xg
            FROM matches m
            INNER JOIN match_external_mappings mem
                ON mem.internal_match_id = m.id
                AND mem.source = 'api_football'
            WHERE m.status = 'FT'
            {null_filter}
            ORDER BY m.fecha DESC
            LIMIT :limit
        """), {'limit': batch_size})
        return rows.fetchall()
```

**CLI:** `py scripts/resync_real_xg.py --force --all` para re-procesar todo.

### 1.2 CoverageAnalyzer (Nuevo)

**Ubicación:** `src/application/sync/coverage_analyzer.py`

**Capa:** Application (orquesta queries a DB, genera reporte)

```python
from dataclasses import dataclass
from typing import List, Optional
from src.database_manager import DatabaseManager
from src.domain.models.data_quality_config import DataQualityConfig


@dataclass
class LeagueCoverage:
    """Cobertura de xG para una liga."""
    league_name: str
    league_external_id: int
    total_ft_matches: int
    matches_with_xg: int
    coverage_pct: float  # 0.0 - 100.0
    is_active: bool  # True si coverage >= min_xg_coverage_pct
    reason: Optional[str] = None  # Razón de exclusión si inactiva


class CoverageAnalyzer:
    """Analiza cobertura de xG real por liga."""

    def __init__(self, db: DatabaseManager, config: DataQualityConfig = None):
        self.db = db
        self.config = config or DataQualityConfig()

    async def analyze_coverage(self, season: int) -> List[LeagueCoverage]:
        """
        Calcula cobertura de xG por liga para una temporada.
        
        Query: partidos FT agrupados por liga, contando los que tienen
        home_xg AND away_xg no nulos.
        
        Returns:
            Lista de LeagueCoverage ordenada por coverage_pct descendente
        """

    async def get_active_leagues(self, season: int) -> List[LeagueCoverage]:
        """Retorna solo ligas con cobertura >= min_xg_coverage_pct."""

    async def generate_report(self, season: int) -> str:
        """
        Genera reporte de cobertura formateado.
        
        Incluye:
        - Tabla con todas las ligas (nombre, FT, con xG, %, estado)
        - Lista de ligas activas
        - Lista de ligas inactivas con razón
        - Recomendación go/no-go para Sprint 2
        """
```

**Query principal:**

```sql
SELECT 
    l.name as league_name,
    l.external_id as league_external_id,
    COUNT(*) FILTER (WHERE m.status = 'FT') as total_ft,
    COUNT(*) FILTER (WHERE m.status = 'FT' AND m.home_xg IS NOT NULL AND m.away_xg IS NOT NULL) as with_xg,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE m.status = 'FT' AND m.home_xg IS NOT NULL AND m.away_xg IS NOT NULL) 
        / NULLIF(COUNT(*) FILTER (WHERE m.status = 'FT'), 0),
        1
    ) as coverage_pct
FROM matches m
JOIN leagues l ON m.league_id = l.id
WHERE l.season = :season
GROUP BY l.name, l.external_id
ORDER BY coverage_pct DESC
```

### 1.3 DataQualityConfig (Nuevo)

**Ubicación:** `src/domain/models/data_quality_config.py`

**Capa:** Domain (dataclass pura, sin dependencias)

```python
from dataclasses import dataclass, field
from typing import Set


@dataclass
class DataQualityConfig:
    """
    Configuración de calidad de datos, SEPARADA de LambdaConfig.
    
    LambdaConfig → parámetros del cálculo de lambdas (pesos, límites, smoothing)
    DataQualityConfig → cobertura mínima de xG, ligas activas/inactivas
    """
    
    # Cobertura mínima de xG para considerar una liga activa (%)
    min_xg_coverage_pct: float = 70.0
    
    # Ligas explícitamente excluidas (por external_id de API-Football)
    excluded_leagues: Set[int] = field(default_factory=set)
    
    # Ligas explícitamente incluidas (override de cobertura)
    forced_active_leagues: Set[int] = field(default_factory=set)
    
    def __post_init__(self):
        if self.min_xg_coverage_pct < 0 or self.min_xg_coverage_pct > 100:
            raise ValueError("min_xg_coverage_pct debe estar entre 0 y 100")
    
    def is_league_active(self, league_external_id: int, coverage_pct: float) -> bool:
        """Determina si una liga está activa según cobertura y overrides."""
        if league_external_id in self.excluded_leagues:
            return False
        if league_external_id in self.forced_active_leagues:
            return True
        return coverage_pct >= self.min_xg_coverage_pct
```

### 1.4 Modificación a ExpectedGoalsEngine

**Ubicación:** `src/expected_goals_engine.py`

**Cambio:** El constructor acepta opcionalmente un `DataQualityConfig`. Antes de calcular xG para un partido, verifica si la liga está activa. Si no, retorna error.

```python
class ExpectedGoalsEngine:
    def __init__(
        self,
        team_stats_service: TeamStatisticsService,
        league_stats_service: LeagueStatisticsService,
        lambda_calculator: Optional[LambdaCalculator] = None,
        data_quality_config: Optional[DataQualityConfig] = None,  # NUEVO
        league_coverage_provider: Optional['LeagueCoverageProvider'] = None,  # NUEVO
        ...
    ):
        self.data_quality_config = data_quality_config
        self.league_coverage_provider = league_coverage_provider
    
    async def calculate_expected_goals(self, request):
        # ... validaciones existentes ...
        
        # NUEVO: verificar si la liga está activa
        # Se usa league_coverage_provider (inyectado) para evitar acoplamiento
        # directo con CoverageAnalyzer. Inicialmente implementado con
        # CoverageAnalyzer, pero la interfaz permite cambiar a cache/tabla.
        if self.data_quality_config and self.league_coverage_provider:
            coverage = await self.league_coverage_provider.get_coverage(
                league.external_id, season
            )
            if not self.data_quality_config.is_league_active(
                league.external_id, coverage
            ):
                logger.warning(
                    f"Liga {league.name} excluida: cobertura xG {coverage:.1f}%"
                )
                return ExpectedGoalsResult(
                    match_id=request.match_id,
                    expected_home_goals=None,
                    expected_away_goals=None,
                    error_message=f"Liga excluida por cobertura xG insuficiente ({coverage:.1f}%)"
                )
        
        # ... resto del cálculo existente ...
```

---

## Sprint 2: Componentes e Interfaces

### 2.1 WalkForwardBacktester (Nuevo)

**Ubicación:** `src/backtest/walk_forward.py`

**Capa:** Application (orquesta el pipeline completo en modo simulación)

**Diferencia con BacktestEngine existente:** `BacktestEngine` carga picks ya generados de `value_picks` (post-hoc). `WalkForwardBacktester` recalcula todo el pipeline para cada partido en orden cronológico, usando SOLO datos disponibles hasta la fecha del partido.

```python
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from src.database_manager import DatabaseManager
from src.backtest.config import BacktestConfig
from src.domain.services.lambda_calculator import LambdaCalculator
from src.domain.services.poisson_model import PoissonModel
from src.pick_selector import PickSelector
from src.prediction_models import LambdaConfig


@dataclass
class WalkForwardPick:
    """Un pick generado durante walk-forward."""
    match_id: str
    match_date: datetime  # kickoff UTC
    home_team: str
    away_team: str
    league_name: str
    goal_line: float
    bet_type: str  # 'OVER' o 'UNDER'
    model_prob: float  # Probabilidad predicha por el modelo
    market_odds: float
    edge: float
    # Resultado real
    actual_home_goals: Optional[int] = None
    actual_away_goals: Optional[int] = None
    actual_total_goals: Optional[int] = None
    result: Optional[str] = None  # 'won', 'lost', 'void'
    profit_loss: Optional[float] = None
    # Lambdas para diagnóstico
    lambda_home: Optional[float] = None
    lambda_away: Optional[float] = None


@dataclass
class WalkForwardResult:
    """Resultado completo del walk-forward."""
    picks: List[WalkForwardPick] = field(default_factory=list)
    skipped_insufficient_data: int = 0
    skipped_no_odds: int = 0
    total_matches_evaluated: int = 0
    config: Optional[BacktestConfig] = None


class WalkForwardBacktester:
    """
    Backtester walk-forward que simula el proceso real de predicción.
    
    Ordena partidos por kickoff UTC y para cada uno:
    1. Calcula estadísticas usando SOLO partidos anteriores a T
    2. Ejecuta LambdaCalculator + PoissonModel + PickSelector
    3. Compara predicción con resultado real
    4. Registra el pick con su resultado
    
    NO usa datos futuros (sin look-ahead bias).
    """

    def __init__(
        self,
        db: DatabaseManager,
        config: BacktestConfig,
        lambda_config: LambdaConfig = None,
    ):
        self.db = db
        self.config = config
        self.lambda_config = lambda_config or LambdaConfig()

    async def run(
        self,
        season: int,
        start_date: Optional[datetime] = None,
        league_ids: Optional[List[int]] = None,
    ) -> WalkForwardResult:
        """
        Ejecuta walk-forward backtesting.
        
        Args:
            season: Temporada a evaluar
            start_date: Fecha de inicio (por defecto, después de 5 jornadas)
            league_ids: Ligas a incluir (por defecto, todas las activas)
        
        Returns:
            WalkForwardResult con todos los picks y métricas
        
        Flujo:
        1. Cargar todos los partidos FT de la temporada, ordenados por fecha UTC
        2. Para cada partido con fecha >= start_date:
           a. Construir TeamStatisticsService con cutoff_date = match.fecha
           b. Calcular lambdas con LambdaCalculator
           c. Calcular probabilidades con PoissonModel
           d. Generar picks con PickSelector
           e. Comparar con resultado real
           f. Registrar pick
        """

    async def _load_matches(
        self, season: int, league_ids: Optional[List[int]]
    ) -> List[Dict[str, Any]]:
        """
        Carga partidos FT ordenados por fecha UTC ascendente.
        
        Solo incluye partidos con:
        - status = 'FT'
        - mapping a API-Football
        - home_xg y away_xg no nulos (datos limpios de Sprint 1)
        - odds disponibles
        """

    async def _calculate_prediction_at_date(
        self,
        match: Dict[str, Any],
        cutoff_date: datetime,
        season: int,
    ) -> Optional[WalkForwardPick]:
        """
        Calcula predicción para un partido usando solo datos hasta cutoff_date.
        
        Crea instancias temporales de TeamStatisticsService y 
        LeagueStatisticsService con filtro de fecha.
        
        Returns:
            WalkForwardPick si se pudo generar predicción, None si datos insuficientes
        """

    def _evaluate_result(
        self, pick: WalkForwardPick, match: Dict[str, Any]
    ) -> WalkForwardPick:
        """Compara predicción con resultado real y calcula profit/loss."""
```

**Query de partidos para walk-forward:**

```sql
SELECT 
    m.id, m.fecha, m.home_team, m.away_team,
    m.home_goals, m.away_goals, m.home_xg, m.away_xg,
    m.odds_over_25, m.odds_under_25, m.goal_line,
    l.name as league_name, l.external_id as league_external_id,
    m.league_id
FROM matches m
JOIN leagues l ON m.league_id = l.id
INNER JOIN match_external_mappings mem
    ON mem.internal_match_id = m.id AND mem.source = 'api_football'
WHERE m.status = 'FT'
AND l.season = :season
AND m.home_xg IS NOT NULL AND m.away_xg IS NOT NULL
ORDER BY m.fecha ASC
```

**Nota importante:** El filtro `home_xg IS NOT NULL AND away_xg IS NOT NULL` aplica al partido TARGET que se evalúa, no a los partidos históricos usados para construir estadísticas. Esto significa que el walk-forward solo evalúa partidos con xG real disponible, produciendo una muestra "limpia" pero potencialmente menor. Los partidos sin xG real se saltan como targets pero SÍ se usan como datos históricos para calcular estadísticas de otros partidos.

**Cálculo de estadísticas con cutoff temporal:**

Para cada partido en fecha T, las queries de `TeamStatisticsService` y `LeagueStatisticsService` deben filtrar `WHERE m.fecha < :cutoff_date`. Esto se implementa pasando `reference_date` al `ExpectedGoalsEngine.calculate_expected_goals()`, que ya soporta este parámetro en `MatchPredictionRequest.reference_date`.

### 2.2 CalibrationAnalyzer (Nuevo)

**Ubicación:** `src/backtest/calibration.py`

**Capa:** Domain-like (lógica pura, sin I/O). Recibe arrays numpy y retorna métricas.

```python
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
import numpy as np


@dataclass
class CalibrationBin:
    """Un bin del reliability diagram."""
    bin_start: float
    bin_end: float
    mean_predicted: float
    observed_frequency: float
    count: int
    is_sufficient: bool  # True si count >= 10


@dataclass
class CalibrationResult:
    """Resultado completo de calibración."""
    brier_score: float  # Métrica principal
    ece: float  # Expected Calibration Error
    bins: List[CalibrationBin] = field(default_factory=list)
    total_predictions: int = 0
    market_type: Optional[str] = None  # 'over_2.5', 'under_2.5', etc.
    league_name: Optional[str] = None


class CalibrationAnalyzer:
    """
    Analiza calibración del modelo comparando probabilidades predichas
    vs frecuencias observadas.
    
    Métricas en orden de prioridad:
    1. Brier Score (principal)
    2. ECE (complemento)
    """

    def __init__(self, n_bins: int = 10):
        self.n_bins = n_bins

    def analyze(
        self,
        predicted_probs: np.ndarray,
        actual_outcomes: np.ndarray,
        market_type: Optional[str] = None,
        league_name: Optional[str] = None,
    ) -> CalibrationResult:
        """
        Calcula métricas de calibración.
        
        Args:
            predicted_probs: Array de probabilidades predichas [0, 1]
            actual_outcomes: Array binario de resultados (0 o 1)
            market_type: Tipo de mercado para etiquetado
            league_name: Liga para etiquetado
        
        Returns:
            CalibrationResult con Brier Score, ECE, y bins
        """

    def _calculate_brier_score(
        self, predicted: np.ndarray, actual: np.ndarray
    ) -> float:
        """
        Brier Score = (1/N) * Σ(predicted_i - actual_i)²
        
        Rango: [0, 1]. Menor es mejor.
        0.25 = modelo aleatorio para eventos 50/50.
        """

    def _calculate_ece(
        self, predicted: np.ndarray, actual: np.ndarray
    ) -> float:
        """
        ECE = Σ (|bin| / N) * |mean_predicted - observed_frequency|
        
        Error promedio ponderado por tamaño de bin.
        """

    def _build_bins(
        self, predicted: np.ndarray, actual: np.ndarray
    ) -> List[CalibrationBin]:
        """Agrupa predicciones en bins de ancho uniforme."""

    def generate_reliability_diagram_data(
        self, result: CalibrationResult
    ) -> dict:
        """
        Genera datos para plotear reliability diagram.
        
        Returns:
            dict con 'x' (mean_predicted), 'y' (observed_frequency),
            'diagonal' (calibración perfecta), 'counts' por bin
        """
```

**Fórmulas:**

```
Brier Score = (1/N) × Σᵢ (pᵢ - oᵢ)²
  donde pᵢ = probabilidad predicha, oᵢ = resultado binario (0 o 1)

ECE = Σ_b (|Bₖ| / N) × |avg(pᵢ ∈ Bₖ) - avg(oᵢ ∈ Bₖ)|
  donde Bₖ = bin k, |Bₖ| = tamaño del bin
```

### 2.3 PerformanceAnalyzer (Nuevo)

**Ubicación:** `src/backtest/performance_analyzer.py`

**Capa:** Application (procesa resultados de walk-forward)

```python
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from src.backtest.walk_forward import WalkForwardPick, WalkForwardResult
from src.backtest.calibration import CalibrationAnalyzer, CalibrationResult
import numpy as np


@dataclass
class SegmentMetrics:
    """Métricas para un segmento (liga, mercado, o cruce)."""
    segment_name: str
    picks_count: int
    brier_score: Optional[float] = None
    ece: Optional[float] = None
    roi: Optional[float] = None
    hit_rate: Optional[float] = None
    total_profit: float = 0.0
    total_staked: float = 0.0
    avg_edge: float = 0.0
    is_sufficient: bool = True  # False si picks < min_sample_size
    status: str = "significativa"  # "significativa" o "muestra insuficiente"


class PerformanceAnalyzer:
    """
    Mide rendimiento del modelo segmentado por liga y mercado.
    
    Muestra TODAS las combinaciones, marcando las que tienen
    muestra insuficiente según min_sample_size configurable.
    """

    def __init__(self, min_sample_size: int = 20):
        self.min_sample_size = min_sample_size
        self.calibration = CalibrationAnalyzer()

    def analyze_by_league(
        self, picks: List[WalkForwardPick]
    ) -> List[SegmentMetrics]:
        """Métricas agrupadas por liga."""

    def analyze_by_market(
        self, picks: List[WalkForwardPick]
    ) -> List[SegmentMetrics]:
        """Métricas agrupadas por mercado (Over/Under) y línea de goles."""

    def analyze_cross(
        self, picks: List[WalkForwardPick]
    ) -> List[SegmentMetrics]:
        """
        Tabla cruce liga × mercado.
        
        Muestra TODAS las combinaciones.
        Marca como "muestra insuficiente" si picks < min_sample_size.
        """

    def generate_report(
        self, result: WalkForwardResult
    ) -> str:
        """
        Genera reporte completo de performance.
        
        Incluye:
        - Métricas globales (Brier Score, ECE, ROI, hit rate)
        - Tabla por liga
        - Tabla por mercado
        - Tabla cruce liga × mercado con columna de estado
        - Recomendación go/no-go para Sprint 3
        """

    def _calculate_segment_metrics(
        self,
        segment_name: str,
        picks: List[WalkForwardPick],
        stake: float = 5000.0,
    ) -> SegmentMetrics:
        """Calcula métricas para un segmento de picks."""
```

---

## Sprint 3: Componentes e Interfaces (Ejecución Condicional)

**Precondición:** Sprint 3 SOLO se ejecuta si Sprint 2 cumple: Brier Score < 0.25 en al menos un mercado principal Y al menos 1 liga con señal positiva en walk-forward.

### 3.1 DixonColesCorrector (Nuevo)

**Ubicación:** `src/domain/services/dixon_coles.py`

**Capa:** Domain (lógica matemática pura, sin I/O)

```python
from typing import List


class DixonColesCorrector:
    """
    Aplica corrección Dixon-Coles a la matriz de probabilidades Poisson.
    
    Corrige la subestimación del modelo Poisson independiente en resultados
    de pocos goles (0-0, 1-0, 0-1, 1-1) donde existe correlación negativa.
    
    Referencia: Dixon & Coles (1997) "Modelling Association Football Scores
    and Inefficiencies in the Football Betting Market"
    """

    @staticmethod
    def tau(x: int, y: int, lam: float, mu: float, rho: float) -> float:
        """
        Factor de corrección tau(x, y, λ, μ, ρ).
        
        Solo aplica a celdas (0,0), (1,0), (0,1), (1,1).
        Para todas las demás celdas, tau = 1.0.
        
        Fórmulas:
            tau(0, 0) = 1 - λ·μ·ρ
            tau(1, 0) = 1 + μ·ρ
            tau(0, 1) = 1 + λ·ρ
            tau(1, 1) = 1 - ρ
        
        Si tau < 0, se limita a 0.0 con warning.
        """

    @classmethod
    def apply_correction(
        cls,
        matrix: List[List[float]],
        lambda_home: float,
        lambda_away: float,
        rho: float,
    ) -> List[List[float]]:
        """
        Aplica corrección Dixon-Coles a la matriz de probabilidades.
        
        Args:
            matrix: Matriz de probabilidades Poisson [home_goals][away_goals]
            lambda_home: Lambda del equipo local
            lambda_away: Lambda del equipo visitante
            rho: Parámetro de correlación Dixon-Coles
        
        Returns:
            Matriz corregida y normalizada (suma = 1.0)
        
        Si rho == 0.0, retorna la matriz sin modificar.
        """

    @staticmethod
    def _normalize_matrix(matrix: List[List[float]]) -> List[List[float]]:
        """Normaliza la matriz para que la suma total sea 1.0."""
```

**Integración con PoissonModel:**

```python
# Modificación en PoissonModel.score_matrix():
@classmethod
def score_matrix(cls, home_xg: float, away_xg: float, rho: float = 0.0) -> List[List[float]]:
    """Construir matriz de probabilidades, opcionalmente con corrección Dixon-Coles."""
    home_probs = cls.goal_probabilities(home_xg)
    away_probs = cls.goal_probabilities(away_xg)

    matrix = []
    for i in range(cls.MAX_GOALS + 1):
        row = [home_probs[i] * away_probs[j] for j in range(cls.MAX_GOALS + 1)]
        matrix.append(row)
    
    # Aplicar corrección Dixon-Coles si rho != 0
    if rho != 0.0:
        from src.domain.services.dixon_coles import DixonColesCorrector
        matrix = DixonColesCorrector.apply_correction(matrix, home_xg, away_xg, rho)
    
    return matrix
```

El parámetro `rho` se propaga desde `LambdaConfig.rho_dixon_coles` (actualmente 0.0, reservado).

### 3.2 WeightOptimizer (Nuevo)

**Ubicación:** `src/backtest/weight_optimizer.py`

**Capa:** Application (ejecuta múltiples walk-forwards con distintos pesos)

```python
from dataclasses import dataclass
from typing import List, Optional
from src.backtest.walk_forward import WalkForwardBacktester, WalkForwardResult
from src.backtest.calibration import CalibrationAnalyzer
from src.prediction_models import LambdaConfig
from src.database_manager import DatabaseManager
from src.backtest.config import BacktestConfig


@dataclass
class WeightCombinationResult:
    """Resultado de una combinación de pesos."""
    season_weight: float
    recent_weight: float
    log_likelihood: float
    brier_score: float
    roi: float
    hit_rate: float
    picks_count: int


@dataclass
class WeightOptimizationResult:
    """Resultado completo de la optimización."""
    combinations: List[WeightCombinationResult]
    best_combination: WeightCombinationResult
    current_combination: WeightCombinationResult  # 70/30
    improvement_significant: bool  # True si Brier Score mejora > 0.005
    recommendation: str


class WeightOptimizer:
    """
    Evalúa combinaciones de pesos temporada/reciente.
    
    PRECONDICIÓN: Solo se ejecuta si Sprint 2 validó calibración razonable
    (Brier Score < 0.25) y hay al menos 100 picks en walk-forward.
    """

    WEIGHT_COMBINATIONS = [
        (0.90, 0.10),
        (0.80, 0.20),
        (0.70, 0.30),  # actual
        (0.60, 0.40),
        (0.50, 0.50),
    ]

    BRIER_IMPROVEMENT_THRESHOLD = 0.005

    # Orden de prioridad para decisión final (consistente con Sprint 2):
    # 1. Brier Score (calibración probabilística — métrica principal)
    # 2. Log-likelihood (ajuste del modelo)
    # 3. ROI (métrica financiera secundaria)
    # 4. Hit rate (informativa)
    # La combinación ganadora se elige por Brier Score. Log-likelihood y ROI
    # se reportan pero NO pueden overridear una peor calibración.

    def __init__(
        self,
        db: DatabaseManager,
        backtest_config: BacktestConfig,
        sprint2_brier_score: float,
        sprint2_picks_count: int,
    ):
        self.db = db
        self.backtest_config = backtest_config
        self.sprint2_brier = sprint2_brier_score
        self.sprint2_picks = sprint2_picks_count

    def validate_preconditions(self) -> Optional[str]:
        """
        Valida precondiciones de Sprint 2.
        
        Returns:
            None si OK, mensaje de error si no se cumplen precondiciones.
        """
        if self.sprint2_brier >= 0.25:
            return (
                f"Brier Score de Sprint 2 ({self.sprint2_brier:.4f}) >= 0.25. "
                "Base de calibración insuficiente para optimizar pesos."
            )
        if self.sprint2_picks < 100:
            return (
                f"Sprint 2 generó solo {self.sprint2_picks} picks (mínimo 100). "
                "Muestra insuficiente para optimizar pesos."
            )
        return None

    async def optimize(
        self, season: int, league_ids: Optional[List[int]] = None
    ) -> WeightOptimizationResult:
        """
        Ejecuta walk-forward para cada combinación de pesos.
        
        Raises:
            RuntimeError si precondiciones no se cumplen.
        
        Returns:
            WeightOptimizationResult con comparación y recomendación.
        """

    def _calculate_log_likelihood(
        self, predicted_probs: List[float], actual_outcomes: List[int]
    ) -> float:
        """
        Log-likelihood = Σ [oᵢ·log(pᵢ) + (1-oᵢ)·log(1-pᵢ)]
        
        Mayor es mejor (menos negativo).
        """
```

### 3.3 TruncationAnalyzer (Nuevo)

**Ubicación:** `src/backtest/truncation_analyzer.py`

**Capa:** Domain (matemática pura, sin I/O)

```python
from dataclasses import dataclass
from typing import List
import math


@dataclass
class TruncationResult:
    """Resultado del análisis de truncamiento."""
    current_max_goals: int
    total_matches_analyzed: int
    matches_above_threshold: int  # Masa perdida > 1%
    pct_above_threshold: float  # % de partidos con masa perdida > 1%
    needs_increase: bool  # True si > 5% de partidos superan threshold
    recommended_max_goals: int  # Valor mínimo para < 1% en 95% de casos
    computation_factor: float  # Factor de incremento en operaciones (MAX²)
    avg_mass_lost: float
    max_mass_lost: float


class TruncationAnalyzer:
    """
    Analiza si MAX_GOALS causa truncamiento significativo.
    
    Para cada lambda, calcula la masa de probabilidad perdida:
    mass_lost = 1 - Σ(k=0 to MAX_GOALS) P(X=k; λ)
    
    Si mass_lost > 1% en más del 5% de los partidos, recomienda
    incrementar MAX_GOALS.
    """

    MASS_THRESHOLD = 0.01  # 1%
    MATCH_THRESHOLD = 0.05  # 5% de partidos

    def analyze(
        self,
        lambdas: List[float],
        current_max_goals: int = 8,
    ) -> TruncationResult:
        """
        Analiza truncamiento para un conjunto de lambdas históricos.
        
        Args:
            lambdas: Lista de lambdas (home + away de todos los partidos)
            current_max_goals: Valor actual de MAX_GOALS (default 8)
        
        Returns:
            TruncationResult con diagnóstico y recomendación
        """

    def _calculate_mass_lost(self, lam: float, max_goals: int) -> float:
        """
        Masa perdida = 1 - Σ(k=0 to max_goals) e^(-λ) * λ^k / k!
        
        Equivalente a: P(X > max_goals) para Poisson(λ)
        """

    def _find_optimal_max_goals(
        self, lambdas: List[float], target_pct: float = 0.95
    ) -> int:
        """
        Encuentra el MAX_GOALS mínimo tal que al menos target_pct
        de los lambdas tengan masa perdida < MASS_THRESHOLD.
        
        Busca desde 8 hasta 20.
        """
```

---

## Flujo de Datos Completo

### Sprint 1: Flujo de Re-sincronización y Cobertura

```mermaid
sequenceDiagram
    participant User
    participant RS as ResyncScript
    participant API as API-Football
    participant DB as PostgreSQL
    participant CA as CoverageAnalyzer
    participant DQC as DataQualityConfig

    User->>RS: py scripts/resync_real_xg.py --force --all
    loop Para cada lote de 100 partidos FT
        RS->>DB: SELECT partidos FT con mapping
        DB-->>RS: Lista de partidos
        loop Para cada partido
            RS->>API: GET /fixtures?id={id}
            API-->>RS: {score.xg.home, score.xg.away}
            RS->>DB: UPDATE home_xg, away_xg
            Note over RS: sleep 0.6s (rate limit)
        end
    end
    RS-->>User: Resumen: actualizados, sin xG, errores

    User->>CA: analyze_coverage(season=2024)
    CA->>DB: SELECT cobertura por liga
    DB-->>CA: Datos agrupados
    CA->>DQC: is_league_active(league_id, coverage)
    CA-->>User: Tabla de cobertura + ligas activas/inactivas
    Note over User: Decisión go/no-go Sprint 2
```

### Sprint 2: Flujo Walk-Forward

```mermaid
sequenceDiagram
    participant User
    participant WFB as WalkForwardBacktester
    participant DB as PostgreSQL
    participant EGE as ExpectedGoalsEngine
    participant LC as LambdaCalculator
    participant PM as PoissonModel
    participant PS as PickSelector
    participant CAL as CalibrationAnalyzer
    participant PA as PerformanceAnalyzer

    User->>WFB: run(season=2024)
    WFB->>DB: SELECT partidos FT ORDER BY fecha ASC
    DB-->>WFB: Partidos ordenados cronológicamente

    loop Para cada partido en fecha T
        WFB->>EGE: calculate_expected_goals(request, cutoff=T)
        EGE->>DB: SELECT stats WHERE fecha < T
        EGE->>LC: calculate(home_season, away_season, ...)
        LC-->>EGE: LambdaResult
        EGE-->>WFB: ExpectedGoalsResult

        WFB->>PM: calculate_all_lines(lambda_home, lambda_away)
        PM-->>WFB: PoissonResult[]

        WFB->>PS: select_best_pick_per_match(value_bets)
        PS-->>WFB: Mejor pick (o ninguno)

        WFB->>WFB: Comparar con resultado real
    end

    WFB-->>User: WalkForwardResult

    User->>CAL: analyze(predicted_probs, actual_outcomes)
    CAL-->>User: CalibrationResult (Brier, ECE, bins)

    User->>PA: generate_report(walk_forward_result)
    PA-->>User: Tabla liga×mercado + go/no-go Sprint 3
```

---

## Modelos de Datos

### Nuevos Dataclasses

```python
# src/domain/models/data_quality_config.py (Sprint 1)
@dataclass
class DataQualityConfig:
    min_xg_coverage_pct: float = 70.0       # % mínimo de cobertura xG
    excluded_leagues: Set[int] = field(default_factory=set)
    forced_active_leagues: Set[int] = field(default_factory=set)

# src/application/sync/coverage_analyzer.py (Sprint 1)
@dataclass
class LeagueCoverage:
    league_name: str
    league_external_id: int
    total_ft_matches: int
    matches_with_xg: int
    coverage_pct: float              # 0.0 - 100.0
    is_active: bool
    reason: Optional[str] = None     # Razón de exclusión

# src/backtest/walk_forward.py (Sprint 2)
@dataclass
class WalkForwardPick:
    match_id: str
    match_date: datetime             # kickoff UTC
    home_team: str
    away_team: str
    league_name: str
    goal_line: float
    bet_type: str                    # 'OVER' o 'UNDER'
    model_prob: float
    market_odds: float
    edge: float
    actual_home_goals: Optional[int] = None
    actual_away_goals: Optional[int] = None
    actual_total_goals: Optional[int] = None
    result: Optional[str] = None     # 'won', 'lost', 'void'
    profit_loss: Optional[float] = None
    lambda_home: Optional[float] = None
    lambda_away: Optional[float] = None

@dataclass
class WalkForwardResult:
    picks: List[WalkForwardPick] = field(default_factory=list)
    skipped_insufficient_data: int = 0
    skipped_no_odds: int = 0
    total_matches_evaluated: int = 0
    config: Optional[BacktestConfig] = None

# src/backtest/calibration.py (Sprint 2)
@dataclass
class CalibrationBin:
    bin_start: float
    bin_end: float
    mean_predicted: float
    observed_frequency: float
    count: int
    is_sufficient: bool              # count >= 10

@dataclass
class CalibrationResult:
    brier_score: float               # Métrica principal
    ece: float
    bins: List[CalibrationBin] = field(default_factory=list)
    total_predictions: int = 0
    market_type: Optional[str] = None
    league_name: Optional[str] = None

# src/backtest/performance_analyzer.py (Sprint 2)
@dataclass
class SegmentMetrics:
    segment_name: str
    picks_count: int
    brier_score: Optional[float] = None
    ece: Optional[float] = None
    roi: Optional[float] = None
    hit_rate: Optional[float] = None
    total_profit: float = 0.0
    total_staked: float = 0.0
    avg_edge: float = 0.0
    is_sufficient: bool = True
    status: str = "significativa"    # o "muestra insuficiente"

# src/backtest/weight_optimizer.py (Sprint 3)
@dataclass
class WeightCombinationResult:
    season_weight: float
    recent_weight: float
    log_likelihood: float
    brier_score: float
    roi: float
    hit_rate: float
    picks_count: int

@dataclass
class WeightOptimizationResult:
    combinations: List[WeightCombinationResult]
    best_combination: WeightCombinationResult
    current_combination: WeightCombinationResult
    improvement_significant: bool    # Brier mejora > 0.005
    recommendation: str

# src/backtest/truncation_analyzer.py (Sprint 3)
@dataclass
class TruncationResult:
    current_max_goals: int
    total_matches_analyzed: int
    matches_above_threshold: int
    pct_above_threshold: float
    needs_increase: bool
    recommended_max_goals: int
    computation_factor: float        # MAX² ratio
    avg_mass_lost: float
    max_mass_lost: float
```

### Esquema de Base de Datos

No se requieren cambios de esquema. Las columnas necesarias ya existen:

- `matches.home_xg` / `matches.away_xg` — Numeric(4,2), para xG real de API-Football
- `matches.home_lambda` / `matches.away_lambda` — Float, para predicciones del modelo
- `matches.lambda_model_version` — String(20), versión del modelo
- `matches.lambda_season_weight` / `matches.lambda_recent_weight` — Float, pesos usados

Todas estas columnas fueron agregadas en el Sprint anterior (lambda-xg-formula).

### Fórmulas Matemáticas

#### Brier Score (Sprint 2 — Métrica Principal)

```
Brier Score = (1/N) × Σᵢ (pᵢ - oᵢ)²

donde:
  pᵢ = probabilidad predicha por el modelo [0, 1]
  oᵢ = resultado binario (1 si ocurrió, 0 si no)
  N  = número total de predicciones

Interpretación:
  0.00 = predicción perfecta
  0.25 = modelo aleatorio para eventos 50/50
  < 0.25 = mejor que aleatorio (criterio go para Sprint 3)
```

#### ECE — Expected Calibration Error (Sprint 2)

```
ECE = Σ_b (|Bₖ| / N) × |avg(pᵢ ∈ Bₖ) - avg(oᵢ ∈ Bₖ)|

donde:
  Bₖ = bin k (por defecto 10 bins de ancho 0.10)
  |Bₖ| = número de predicciones en el bin
  N = total de predicciones

Interpretación:
  0.00 = calibración perfecta
  Menor es mejor
```

#### Dixon-Coles Correction (Sprint 3)

```
τ(0, 0, λ, μ, ρ) = 1 - λ·μ·ρ
τ(1, 0, λ, μ, ρ) = 1 + μ·ρ
τ(0, 1, λ, μ, ρ) = 1 + λ·ρ
τ(1, 1, λ, μ, ρ) = 1 - ρ
τ(x, y, λ, μ, ρ) = 1.0  para todo otro (x, y)

P_corregida(x, y) = τ(x, y, λ, μ, ρ) × P_poisson(x, y)

Normalización: P_final(x, y) = P_corregida(x, y) / Σ P_corregida

Restricción: si τ < 0, limitar a 0.0 con warning
```

#### Log-Likelihood (Sprint 3 — WeightOptimizer)

```
LL = Σᵢ [oᵢ·log(pᵢ) + (1-oᵢ)·log(1-pᵢ)]

donde:
  pᵢ = probabilidad predicha
  oᵢ = resultado binario
  
Mayor (menos negativo) es mejor.
```

#### Masa de Probabilidad Perdida (Sprint 3 — TruncationAnalyzer)

```
mass_lost(λ, MAX) = 1 - Σ(k=0 to MAX) e^(-λ) × λ^k / k!
                  = P(X > MAX) para X ~ Poisson(λ)

Criterio: si mass_lost > 1% en > 5% de partidos → incrementar MAX_GOALS
```

---

## Manejo de Errores

### Sprint 1

| Componente | Condición | Comportamiento |
|-----------|-----------|---------------|
| ResyncScript | API-Football no devuelve xG | Deja `home_xg`/`away_xg` como NULL, incrementa contador `no_xg` |
| ResyncScript | Error de red/timeout | Retry con backoff exponencial (3 intentos), luego skip y log error |
| ResyncScript | HTTP 429 (rate limit) | Pausa 60 segundos y reintenta |
| ResyncScript | Partido sin mapping API-Football | Skip (no se puede consultar sin external_id) |
| ResyncScript | `--force` con partido que ya tiene xG | Sobrescribe con valor de API-Football |
| CoverageAnalyzer | Liga sin partidos FT | Reporta coverage 0%, marca como inactiva |
| CoverageAnalyzer | Ninguna liga alcanza min_xg_coverage_pct | Reporta "no hay ligas viables", recomienda no proceder a Sprint 2 |
| DataQualityConfig | min_xg_coverage_pct fuera de [0, 100] | Lanza ValueError |
| ExpectedGoalsEngine | Liga excluida por DataQualityConfig | Retorna error "Liga excluida por cobertura xG insuficiente" con log warning |

### Sprint 2

| Componente | Condición | Comportamiento |
|-----------|-----------|---------------|
| WalkForwardBacktester | Partido sin datos suficientes (< 3 partidos previos del equipo) | Salta partido, incrementa `skipped_insufficient_data` |
| WalkForwardBacktester | Partido sin odds disponibles | Salta partido, incrementa `skipped_no_odds` |
| WalkForwardBacktester | LambdaCalculator retorna error | Salta partido, registra en log |
| WalkForwardBacktester | Ningún pick pasa filtros de PickSelector | Registra partido sin pick válido |
| CalibrationAnalyzer | Bin con < 10 predicciones | Marca bin como "muestra insuficiente" |
| CalibrationAnalyzer | Array vacío de predicciones | Retorna Brier Score = NaN, ECE = NaN |
| PerformanceAnalyzer | Combinación liga×mercado con < min_sample_size picks | Muestra en tabla pero marca como "muestra insuficiente" |

### Sprint 3

| Componente | Condición | Comportamiento |
|-----------|-----------|---------------|
| DixonColesCorrector | rho = 0.0 | Retorna matriz sin modificar |
| DixonColesCorrector | tau < 0 para alguna celda | Limita tau a 0.0, registra warning |
| WeightOptimizer | Sprint 2 Brier Score >= 0.25 | Rechaza ejecución con RuntimeError |
| WeightOptimizer | Sprint 2 picks < 100 | Rechaza ejecución con RuntimeError |
| WeightOptimizer | Ninguna combinación mejora > 0.005 en Brier | Recomienda mantener 70/30 actual |
| TruncationAnalyzer | Todos los lambdas < 3.0 | Reporta truncamiento insignificante, no recomienda cambio |

---

## Propiedades de Correctitud

### Sprint 1

#### P1: Cobertura Correcta

*Para cualquier* conjunto de partidos FT en una liga, el `CoverageAnalyzer` debe calcular `coverage_pct = 100 * (partidos con home_xg AND away_xg no nulos) / (total partidos FT)`. Si total FT = 0, coverage = 0.

**Valida:** Requisito 2.1, 2.2

#### P2: Activación de Liga Consistente

*Para cualquier* liga con `coverage_pct` y `DataQualityConfig`, `is_league_active()` debe retornar:
- `False` si `league_external_id ∈ excluded_leagues`
- `True` si `league_external_id ∈ forced_active_leagues`
- `coverage_pct >= min_xg_coverage_pct` en caso contrario

**Valida:** Requisito 3.1, 3.2

### Sprint 2

#### P3: Brier Score en Rango

*Para cualquier* array de predicciones en [0,1] y resultados binarios {0,1}, el Brier Score debe estar en [0, 1].

**Valida:** Requisito 4.4

#### P4: ECE No Negativo

*Para cualquier* array de predicciones y resultados, ECE >= 0.

**Valida:** Requisito 4.4

#### P5: Walk-Forward Sin Look-Ahead

*Para cualquier* partido en fecha T procesado por el WalkForwardBacktester, las estadísticas usadas para calcular la predicción deben basarse exclusivamente en partidos con `fecha < T`. Ningún partido con `fecha >= T` debe influir en la predicción.

**Valida:** Requisito 5.1, 5.3, 5.4

#### P6: Orden Cronológico Estricto

*Para cualquier* secuencia de picks generados por el WalkForwardBacktester, `picks[i].match_date <= picks[i+1].match_date` para todo i.

**Valida:** Requisito 5.3

#### P7: Muestra Insuficiente Marcada

*Para cualquier* combinación liga×mercado con `picks_count < min_sample_size`, el `PerformanceAnalyzer` debe marcar `status = "muestra insuficiente"` y `is_sufficient = False`, pero NO excluir la combinación del reporte.

**Valida:** Requisito 6.4, 6.5, 6.6

### Sprint 3

#### P8: Dixon-Coles Identidad con rho=0

*Para cualquier* matriz de probabilidades y lambdas, si `rho = 0.0`, la matriz corregida debe ser idéntica a la original.

**Valida:** Requisito 7.2

#### P9: Dixon-Coles Normalización

*Para cualquier* matriz corregida por Dixon-Coles, la suma total de probabilidades debe ser 1.0 (con tolerancia 1e-9).

**Valida:** Requisito 7.3

#### P10: Tau No Negativo

*Para cualquier* combinación de (x, y, λ, μ, ρ), el factor tau aplicado debe ser >= 0.0.

**Valida:** Requisito 7.6

#### P11: WeightOptimizer Precondición

*Para cualquier* invocación del WeightOptimizer con `sprint2_brier >= 0.25` o `sprint2_picks < 100`, la ejecución debe ser rechazada con error.

**Valida:** Requisito 8.5, 8.6

#### P12: Masa Perdida Monotónica

*Para cualquier* lambda fijo, la masa de probabilidad perdida debe decrecer monotónicamente al incrementar MAX_GOALS.

**Valida:** Requisito 9.1

---

## Estrategia de Testing

### Librería

**pytest** + **hypothesis** (ya en dependencias del proyecto).

### Tests por Sprint

#### Sprint 1

| Test | Tipo | Archivo |
|------|------|---------|
| DataQualityConfig defaults y validación | Unit | `tests/test_data_quality_config.py` |
| DataQualityConfig.is_league_active() con overrides | Unit | `tests/test_data_quality_config.py` |
| P1: Cobertura correcta | Property | `tests/test_coverage_analyzer.py` |
| P2: Activación consistente | Property | `tests/test_data_quality_config.py` |
| CoverageAnalyzer.generate_report() formato | Unit | `tests/test_coverage_analyzer.py` |
| ResyncScript --force flag | Integration | `tests/test_resync_script.py` |

#### Sprint 2

| Test | Tipo | Archivo |
|------|------|---------|
| P3: Brier Score en rango | Property | `tests/test_calibration.py` |
| P4: ECE no negativo | Property | `tests/test_calibration.py` |
| Brier Score ejemplo conocido | Unit | `tests/test_calibration.py` |
| ECE ejemplo conocido | Unit | `tests/test_calibration.py` |
| CalibrationAnalyzer bins con muestra insuficiente | Unit | `tests/test_calibration.py` |
| P5: Walk-forward sin look-ahead | Integration | `tests/test_walk_forward.py` |
| P6: Orden cronológico | Property | `tests/test_walk_forward.py` |
| P7: Muestra insuficiente marcada | Unit | `tests/test_performance_analyzer.py` |
| PerformanceAnalyzer tabla cruce | Unit | `tests/test_performance_analyzer.py` |

#### Sprint 3

| Test | Tipo | Archivo |
|------|------|---------|
| P8: Dixon-Coles identidad rho=0 | Property | `tests/test_dixon_coles.py` |
| P9: Dixon-Coles normalización | Property | `tests/test_dixon_coles.py` |
| P10: Tau no negativo | Property | `tests/test_dixon_coles.py` |
| Dixon-Coles ejemplo numérico | Unit | `tests/test_dixon_coles.py` |
| P11: WeightOptimizer precondición | Unit | `tests/test_weight_optimizer.py` |
| WeightOptimizer combinaciones evaluadas | Unit | `tests/test_weight_optimizer.py` |
| P12: Masa perdida monotónica | Property | `tests/test_truncation_analyzer.py` |
| TruncationAnalyzer recomendación | Unit | `tests/test_truncation_analyzer.py` |

### Configuración de Hypothesis

```python
from hypothesis import given, settings, strategies as st

# Estrategias comunes
probability = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)
binary_outcome = st.integers(min_value=0, max_value=1)
lambda_value = st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False)
coverage_pct = st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False)

@settings(max_examples=100)
```

---

## Estructura de Archivos Nuevos

```
src/
├── domain/
│   └── models/
│       └── data_quality_config.py      # Sprint 1: DataQualityConfig
├── application/
│   └── sync/
│       └── coverage_analyzer.py        # Sprint 1: CoverageAnalyzer
└── backtest/
    ├── walk_forward.py                 # Sprint 2: WalkForwardBacktester
    ├── calibration.py                  # Sprint 2: CalibrationAnalyzer
    ├── performance_analyzer.py         # Sprint 2: PerformanceAnalyzer
    └── weight_optimizer.py             # Sprint 3: WeightOptimizer
    └── truncation_analyzer.py          # Sprint 3: TruncationAnalyzer

src/domain/services/
    └── dixon_coles.py                  # Sprint 3: DixonColesCorrector

scripts/
    └── resync_real_xg.py              # Sprint 1: Modificación (--force flag)

tests/
├── test_data_quality_config.py         # Sprint 1
├── test_coverage_analyzer.py           # Sprint 1
├── test_resync_script.py              # Sprint 1
├── test_calibration.py                 # Sprint 2
├── test_walk_forward.py               # Sprint 2
├── test_performance_analyzer.py        # Sprint 2
├── test_dixon_coles.py                # Sprint 3
├── test_weight_optimizer.py           # Sprint 3
└── test_truncation_analyzer.py        # Sprint 3
```

## Archivos Modificados

| Archivo | Sprint | Cambio |
|---------|--------|--------|
| `scripts/resync_real_xg.py` | 1 | Agregar flag `--force` para re-procesar todos los FT |
| `src/expected_goals_engine.py` | 1 | Aceptar `DataQualityConfig`, verificar liga activa antes de calcular |
| `src/domain/services/poisson_model.py` | 3 | Agregar parámetro `rho` a `score_matrix()`, delegar a DixonColesCorrector |
