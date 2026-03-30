# Diseno Tecnico: Contextos Competitivos

## Arquitectura

```
API-Football (sync)
    |
    v
CompetitiveContextClassifier (domain service)
    |
    v
leagues table (+ 3 columnas nuevas)
    |
    v
CompetitiveContextConfig (domain model)
    |
    +---> TeamStatisticsService (ajusta muestra)
    +---> PickSelector (ajusta umbrales)
    +---> Workflow (filtra, muestra contexto)
    +---> Performance (agrupa por contexto)
```

## Componentes

### 1. Modelo de dominio: `CompetitiveContext`

```python
# src/domain/models/competitive_context.py

@dataclass
class CompetitiveContext:
    team_type: str          # "club" | "national_team"
    competition_type: str   # "league" | "cup_domestic" | "cup_international" | 
                            # "qualifier" | "tournament_official" | "friendly"
    importance: str         # "high" | "medium" | "low"
```

### 2. Domain service: `CompetitiveContextClassifier`

```python
# src/domain/services/competitive_context_classifier.py

class CompetitiveContextClassifier:
    """Clasifica competiciones en contextos usando datos de API-Football."""
    
    # Mapeo explicito por league_id para casos especiales (Cup + World)
    KNOWN_CONTEXTS = {
        2: ("club", "cup_international", "high"),       # Champions League
        3: ("club", "cup_international", "high"),       # Europa League
        848: ("club", "cup_international", "high"),     # Conference League
        15: ("club", "cup_international", "medium"),    # Club World Cup
        1: ("national_team", "tournament_official", "high"),  # World Cup
        9: ("national_team", "tournament_official", "high"),  # Copa America
        4: ("national_team", "tournament_official", "high"),  # Euro Championship
        32: ("national_team", "qualifier", "medium"),   # WC Qualifiers Europe
        34: ("national_team", "qualifier", "medium"),   # WC Qualifiers South America
        5: ("national_team", "qualifier", "medium"),    # Nations League
        10: ("national_team", "friendly", "low"),       # Friendlies
    }
    
    @classmethod
    def classify(cls, league_external_id: int, league_type: str, 
                 country: str) -> CompetitiveContext:
        """Clasifica automaticamente basado en datos de API-Football."""
        # 1. Buscar en mapeo explicito
        if league_external_id in cls.KNOWN_CONTEXTS:
            tt, ct, imp = cls.KNOWN_CONTEXTS[league_external_id]
            return CompetitiveContext(tt, ct, imp)
        
        # 2. Clasificacion automatica por type + country
        if league_type == "League":
            return CompetitiveContext("club", "league", "high")
        
        if country != "World":
            return CompetitiveContext("club", "cup_domestic", "high")
        
        # Cup + World no reconocida -> default conservador
        return CompetitiveContext("national_team", "qualifier", "medium")
```

### 3. Configuracion: `CompetitiveContextConfig`

```python
# src/domain/models/competitive_context.py

@dataclass
class ContextRules:
    min_historical_matches: int = 20
    recent_matches_window: int = 5
    min_edge_threshold: float = 0.08
    confidence_penalty: float = 1.0
    include_in_predictions: bool = True
    exclude_match_types: list = field(default_factory=list)  # tipos a excluir de muestra

DEFAULT_CONTEXT_RULES = {
    "league":               ContextRules(20, 5, 0.08, 1.0, True),
    "cup_domestic":         ContextRules(15, 5, 0.10, 0.97, True),
    "cup_international":    ContextRules(15, 5, 0.10, 0.95, True),
    "qualifier":            ContextRules(8, 3, 0.12, 0.93, True, ["friendly"]),
    "tournament_official":  ContextRules(8, 3, 0.12, 0.93, True, ["friendly"]),
    "friendly":             ContextRules(5, 3, 0.15, 0.85, False),
}
```

### 4. Cambios en DB

Agregar 3 columnas a `leagues`:
```sql
ALTER TABLE leagues ADD COLUMN team_type VARCHAR(20);        -- club | national_team
ALTER TABLE leagues ADD COLUMN competition_type VARCHAR(30); -- league | cup_domestic | ...
ALTER TABLE leagues ADD COLUMN importance VARCHAR(10);       -- high | medium | low
```

Agregar a `value_picks` para trazabilidad:
```sql
ALTER TABLE value_picks ADD COLUMN competition_type VARCHAR(30);
ALTER TABLE value_picks ADD COLUMN team_type VARCHAR(20);
ALTER TABLE value_picks ADD COLUMN context_penalty NUMERIC(4,2);
```

### 5. Cambios en sync

En `sync_calendars.py`, al crear/actualizar ligas:
- Consultar `/leagues?id=X` para obtener `type` y `country`
- Clasificar con `CompetitiveContextClassifier`
- Persistir `team_type`, `competition_type`, `importance` en la tabla `leagues`

Alternativa mas eficiente: clasificar al momento de leer la liga, no en sync (lazy classification).

### 6. Cambios en TeamStatisticsService

```python
async def get_season_statistics(self, ..., context: CompetitiveContext = None):
    rules = get_rules_for_context(context)
    # Ajustar min_matches segun rules.min_historical_matches
    # Si context es national_team, la muestra puede cruzar competiciones
```

```python
async def get_recent_form(self, ..., context: CompetitiveContext = None):
    rules = get_rules_for_context(context)
    # Usar rules.recent_matches_window en vez de hardcoded 5
    # Filtrar partidos segun rules.exclude_match_types
```

### 7. Cambios en workflow (seleccion de picks)

```python
# Despues de calcular p_cal y edge:
context = get_context_for_league(match.league_id)
rules = get_rules_for_context(context)

if not rules.include_in_predictions:
    print(f"  [SKIP] {match.home_team} vs {match.away_team}: contexto {context.competition_type} excluido")
    continue

# Aplicar confidence penalty
p_adjusted = p_cal * rules.confidence_penalty
edge_adjusted = p_adjusted - market_prob

if edge_adjusted < rules.min_edge_threshold:
    continue  # No cumple umbral para este contexto
```

### 8. Cambios en performance

Agregar filtros por `competition_type` y `team_type` en queries de metricas.

## Flujo de datos

```
1. Sync: API-Football -> classify -> leagues.team_type/competition_type/importance
2. Predict: 
   a. Leer contexto de leagues
   b. Pasar a TeamStatisticsService (ajusta muestra)
   c. Calcular lambdas (sin cambios)
   d. Calcular probabilidades (sin cambios)
   e. Calibrar (sin cambios)
   f. Aplicar confidence_penalty segun contexto
   g. Filtrar por min_edge_threshold segun contexto
   h. Guardar pick con metadata de contexto
3. Performance: Agrupar por contexto
```

## Impacto en codigo existente

| Archivo | Cambio | Riesgo |
|---------|--------|--------|
| `src/domain/models/competitive_context.py` | NUEVO | Ninguno |
| `src/domain/services/competitive_context_classifier.py` | NUEVO | Ninguno |
| `src/db_models.py` | 3 columnas en leagues, 3 en value_picks | Bajo (additive) |
| `sync_calendars.py` | Clasificar al crear liga | Bajo |
| `src/team_statistics_service.py` | Parametro opcional context | Bajo (backward compat) |
| `src/league_statistics_service.py` | Sin cambios | Ninguno |
| `src/domain/services/lambda_calculator.py` | Sin cambios | Ninguno |
| `src/domain/services/poisson_model.py` | Sin cambios | Ninguno |
| `workflow_con_odds_automaticas.py` | Leer contexto, aplicar penalty/filtro | Medio |
| `src/pick_selector.py` | Recibir context rules | Bajo |
| `src/presentation/cli/performance_command.py` | Filtros por contexto | Bajo |

## Orden de implementacion (sprints)

### Sprint 1: Fundamentos (sin impacto en prod)
1. Crear `CompetitiveContext` y `ContextRules` (domain models)
2. Crear `CompetitiveContextClassifier` (domain service)
3. Migration: agregar columnas a `leagues` y `value_picks`
4. Backfill: clasificar ligas existentes
5. Tests unitarios

### Sprint 2: Integracion en pipeline
6. Modificar `sync_calendars.py` para clasificar ligas nuevas
7. Modificar `TeamStatisticsService` para aceptar contexto
8. Modificar workflow para aplicar penalty y filtros
9. Guardar metadata de contexto en picks
10. Tests de integracion

### Sprint 3: Metricas y nuevas competiciones
11. Agregar filtros de contexto en performance
12. Agregar nuevas ligas de selecciones al sync
13. Validar con datos reales
14. Documentar
