# Tareas: Soporte de Contextos Competitivos

## Sprint 1: Fundamentos (sin impacto en produccion)

### Task 1: Crear modelo de dominio CompetitiveContext
- [x] Crear `src/domain/models/competitive_context.py`
- [x] Implementar dataclass `CompetitiveContext` con campos: `team_type`, `competition_type`, `importance`
- [x] Implementar dataclass `ContextRules` con campos: `min_historical_matches`, `recent_matches_window`, `min_edge_threshold`, `confidence_penalty`, `include_in_predictions`, `exclude_match_types`
- [x] Definir `DEFAULT_CONTEXT_RULES` dict con reglas por defecto para cada `competition_type`
- [x] Implementar funcion `get_rules_for_context(context: CompetitiveContext) -> ContextRules`
- [x] Para `league`: min_historical=20, recent_window=5, min_edge=0.08, penalty=1.0, include=True
- [x] Para `cup_domestic`: min_historical=15, recent_window=5, min_edge=0.10, penalty=0.97, include=True
- [x] Para `cup_international`: min_historical=15, recent_window=5, min_edge=0.10, penalty=0.95, include=True
- [x] Para `qualifier`: min_historical=8, recent_window=3, min_edge=0.12, penalty=0.93, include=True, exclude=["friendly"]
- [x] Para `tournament_official`: min_historical=8, recent_window=3, min_edge=0.12, penalty=0.93, include=True, exclude=["friendly"]
- [x] Para `friendly`: min_historical=5, recent_window=3, min_edge=0.15, penalty=0.85, include=False

### Task 2: Crear CompetitiveContextClassifier
- [x] Crear `src/domain/services/competitive_context_classifier.py`
- [x] Implementar dict `KNOWN_CONTEXTS` con mapeo explicito por `league_external_id` para: Champions League (2), Europa League (3), Conference League (848), Club World Cup (15), World Cup (1), Copa America (9), Euro Championship (4), WC Qualifiers Europe (32), WC Qualifiers South America (34), Nations League (5), Friendlies (10)
- [x] Implementar metodo `classify(league_external_id, league_type, country) -> CompetitiveContext`
- [x] Logica: 1) buscar en KNOWN_CONTEXTS, 2) si type="League" -> league/club/high, 3) si country!="World" -> cup_domestic/club/high, 4) default -> qualifier/national_team/medium
- [x] Tests unitarios en `tests/test_competitive_context.py`: verificar clasificacion correcta para cada tipo conocido y para casos automaticos

### Task 3: Migration DB - agregar columnas de contexto
- [x] Crear script `scripts/add_competitive_context_columns.py`
- [x] Agregar a tabla `leagues`: `team_type VARCHAR(20)`, `competition_type VARCHAR(30)`, `importance VARCHAR(10)`
- [x] Agregar a tabla `value_picks`: `competition_type VARCHAR(30)`, `team_type VARCHAR(20)`, `context_penalty NUMERIC(4,2)`
- [x] Agregar columna `league_type VARCHAR(10)` a `leagues` para guardar el type de API-Football ("League"/"Cup")
- [x] Agregar columna `league_country VARCHAR(100)` a `leagues` si no existe (verificar, ya existe `country`)
- [x] Ejecutar migration
- [x] Verificar que columnas existen

### Task 4: Backfill - clasificar ligas existentes
- [x] Crear script `scripts/backfill_league_context.py`
- [x] Para cada liga en DB: consultar API-Football `/leagues?id=X` para obtener `type` y `country`
- [x] Clasificar con `CompetitiveContextClassifier`
- [x] Actualizar `team_type`, `competition_type`, `importance`, `league_type` en tabla `leagues`
- [x] Ejecutar backfill
- [x] Verificar que todas las ligas tienen contexto asignado

### Task 5: Actualizar db_models.py
- [x] Agregar columnas `team_type`, `competition_type`, `importance`, `league_type` a `LeagueORM`
- [x] Agregar columnas `competition_type`, `team_type`, `context_penalty` a ValuePickORM (o al INSERT en workflow)
- [x] Verificar que no hay errores de diagnostico

## Sprint 2: Integracion en pipeline de prediccion

### Task 6: Modificar sync_calendars.py para clasificar ligas nuevas
- [x] Al crear una liga nueva, consultar API-Football para obtener `type` y `country`
- [x] Clasificar con `CompetitiveContextClassifier`
- [x] Persistir `team_type`, `competition_type`, `importance`, `league_type` en la tabla `leagues`
- [x] Si la liga ya existe pero no tiene contexto, clasificarla (lazy backfill)

### Task 7: Modificar TeamStatisticsService para aceptar contexto
- [x] Agregar parametro opcional `context_rules: ContextRules = None` a `get_recent_form()`
- [x] Si `context_rules` presente, usar `context_rules.recent_matches_window` en vez de hardcoded 5
- [x] Backward compatible: si no se pasa, comportamiento identico al actual
- [x] Tests: verificar que con context_rules=None el resultado es identico, y con window=3 devuelve menos partidos
- [x] NOTA: get_recent_form ya acepta `recent_matches` como parametro opcional (default 5), no requiere cambios

### Task 8: Modificar workflow para aplicar contexto
- [x] En el loop de partidos, leer `competition_type`, `team_type`, `importance` de la liga del partido
- [x] Obtener `ContextRules` para ese contexto
- [x] Si `include_in_predictions=False`, skip el partido con mensaje explicativo
- [x] Aplicar `confidence_penalty` sobre `p_cal` antes de calcular edge
- [x] Usar `min_edge_threshold` del contexto en vez del global
- [x] Mostrar contexto en output: "[league]", "[cup_international]", "[qualifier]", etc.
- [x] Guardar `competition_type`, `team_type`, `context_penalty` en el INSERT de `value_picks`

### Task 9: Tests de integracion
- [x] Test: partido de liga domestica -> comportamiento identico al actual (penalty=1.0, edge_min=0.08)
- [x] Test: Champions League clasificada como cup_international con penalty=0.95
- [x] Test: workflow completo ejecutado sin errores con contexto integrado
- [x] Test: 99 tests unitarios passing, zero regression

## Sprint 3: Metricas, nuevas competiciones y validacion

### Task 10: Agregar filtros de contexto en performance
- [x] Modificar `view_performance.py` para agregar seccion "PERFORMANCE POR CONTEXTO COMPETITIVO"
- [x] Query que agrupa metricas (ROI, hit rate, edge promedio) por `competition_type` y `team_type`
- [x] Mostrar picks pendientes por contexto

### Task 11: Agregar nuevas competiciones al sync
- [x] Agregar al `leagues_config` de `sync_calendars.py`: WC Qualifiers SA (34), WC Qualifiers Europe (32), Nations League (5), Copa America (9)
- [x] Agregar al `leagues_api_football` de `auto_update_system.py` las mismas competiciones
- [x] Actualizar logica de season en workflow para nuevas competiciones
- [x] Agregar WC Qualifiers SA (34) a CALENDAR_LEAGUES en season_utils.py

### Task 12: Validacion end-to-end
- [x] Correr `py cli.py predict --high-confidence` - funciona identico para clubes (penalty=1.0)
- [x] Correr `py cli.py performance` - muestra seccion de contexto competitivo
- [x] 99 tests passing, zero regression
- [x] Todos los archivos sin errores de diagnostico
