# Plan de Implementación: Estrategia de Expansión de Ligas

## Visión General

Implementación incremental siguiendo la arquitectura hexagonal existente. Se construye desde el dominio hacia afuera: modelos → servicio de dominio → repositorio → use cases → CLI. Cada paso integra con el anterior — no queda código huérfano.

## Tareas

- [x] 1. Migración de base de datos y modelos de dominio
  - [x] 1.1 Crear script de migración SQL
    - Agregar columna `is_sandbox BOOLEAN NOT NULL DEFAULT false` a tabla `leagues`
    - Crear tabla `sandbox_picks` con todos los campos, índices y constraints definidos en el diseño
    - _Requisitos: 2.4, 2.5_

  - [x] 1.2 Crear dataclasses de dominio en `src/domain/models/sandbox_models.py`
    - Implementar `LeagueCandidate` con campos: `external_id`, `name`, `country`, `league_type`, `season`, `total_fixtures`, `finished_fixtures`
    - Implementar `SandboxPickData` con campos del diseño (match_id, league_id, home_team, away_team, match_date, goal_line, bet_type, model_probability, market_odds, edge, actual_goals, result, pipeline_version)
    - Implementar `ScorecardMetrics` con campos del diseño (league_name, league_external_id, total_picks, resolved_picks, won, lost, hit_rate, roi, brier_score, odds_coverage, days_inactive, sample_warning, generated_at, pipeline_version)
    - _Requisitos: 1.2, 2.5, 3.1, 3.6_

  - [x] 1.3 Escribir test de propiedad para completitud de campos de dominio
    - **Propiedad 6: Completitud de campos en objetos de dominio**
    - **Valida: Requisitos 1.2, 2.5, 3.1, 3.6**

- [x] 2. Servicio de dominio: SandboxScorecardService
  - [x] 2.1 Implementar `SandboxScorecardService` en `src/domain/services/sandbox_scorecard_service.py`
    - Método estático `calculate_scorecard(picks, total_matches, matches_with_odds) -> ScorecardMetrics`
    - Método estático `calculate_brier_score(predictions: List[Tuple[float, int]]) -> float`
    - Método estático `calculate_roi(picks: List[SandboxPickData]) -> Optional[float]`
    - Lógica de `sample_warning` (True si resolved_picks < 15)
    - Cálculo de `days_inactive` basado en fecha del último pick
    - Cálculo de `odds_coverage` como matches_con_odds / total_matches
    - Manejo de división por cero retornando None
    - _Requisitos: 3.1, 3.2, 3.3, 3.4, 3.6_

  - [x] 2.2 Escribir test de propiedad para cálculos de métricas del scorecard
    - **Propiedad 7: Cálculos de métricas del scorecard (Brier Score, ROI, odds coverage)**
    - **Valida: Requisitos 3.2, 3.3**

  - [x] 2.3 Escribir test de propiedad para advertencias del scorecard
    - **Propiedad 8: Advertencias del scorecard por umbrales (sample_warning, days_inactive)**
    - **Valida: Requisitos 2.6, 3.4**

  - [x] 2.4 Escribir tests unitarios para SandboxScorecardService
    - `test_brier_score_perfect_predictions`: Brier Score = 0 con predicciones perfectas
    - `test_brier_score_worst_predictions`: Brier Score = 1 con predicciones invertidas
    - `test_scorecard_with_no_picks`: métricas vacías/None sin errores
    - `test_scorecard_with_all_pending`: hit_rate y ROI son None sin picks resueltos
    - _Requisitos: 3.1, 3.2, 3.3, 3.4_

- [x] 3. Checkpoint — Verificar dominio
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 4. Repositorio de infraestructura: SandboxRepository
  - [x] 4.1 Implementar `SandboxRepository` en `src/infrastructure/database/sandbox_repository.py`
    - `async get_sandbox_leagues() -> List[dict]`
    - `async count_sandbox_leagues() -> int`
    - `async save_sandbox_pick(pick: SandboxPickData) -> None`
    - `async get_picks_for_league(league_id: UUID, resolved_only: bool = False) -> List[SandboxPickData]`
    - `async get_last_pick_date(league_id: UUID) -> Optional[date]`
    - `async get_matches_count(league_id: UUID) -> Tuple[int, int]` (total, con odds)
    - Usar SQLAlchemy async y el patrón existente del proyecto
    - _Requisitos: 2.4, 2.5, 3.1_

- [x] 5. Use cases de aplicación
  - [x] 5.1 Implementar `SandboxSyncUseCase` en `src/application/sync/sandbox_sync_use_case.py`
    - `async discover_candidates() -> List[LeagueCandidate]`: llamada bulk a API-Football `/leagues`, filtrar existentes en DB, excluir friendlies y ligas con 0 FT
    - `async activate_league(league_id: int, season: int) -> None`: validar límite de 20, validar ≥1 FT y no friendly, delegar a `sync_new_competition`, marcar `is_sandbox = true`
    - `async deactivate_league(league_id: int) -> None`: validar que existe y está en sandbox, marcar `is_sandbox = false`
    - Manejo de errores: API no responde → log + lista vacía, excede límite → rechazar con mensaje, sync falla → propagar error sin marcar sandbox
    - _Requisitos: 1.1, 1.3, 1.4, 1.5, 1.6, 2.1, 2.2, 2.3_

  - [x] 5.2 Escribir test de propiedad para diferencia de conjuntos en descubrimiento
    - **Propiedad 1: Diferencia de conjuntos en descubrimiento**
    - **Valida: Requisitos 1.1**

  - [x] 5.3 Escribir test de propiedad para filtrado de candidatas
    - **Propiedad 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT**
    - **Valida: Requisitos 1.3, 1.4**

  - [x] 5.4 Escribir test de propiedad para validación de activación
    - **Propiedad 3: Validación de activación sandbox**
    - **Valida: Requisitos 2.1**

  - [x] 5.5 Escribir test de propiedad para invariante de límite
    - **Propiedad 4: Invariante de límite de ligas sandbox (nunca > 20)**
    - **Valida: Requisitos 2.3**

  - [x] 5.6 Escribir tests unitarios para SandboxSyncUseCase
    - `test_discover_excludes_known_league`: liga ya en DB no aparece como candidata
    - `test_activate_rejects_friendly`: rechazo de liga friendly
    - `test_activate_rejects_zero_ft`: rechazo de liga sin fixtures FT
    - `test_deactivate_sets_flag_false`: desactivar pone is_sandbox = false
    - _Requisitos: 1.1, 1.3, 1.4, 2.1, 2.3_

  - [x] 5.7 Implementar `SandboxScorecardUseCase` en `src/application/performance/sandbox_scorecard_use_case.py`
    - `async get_scorecard(league_id: Optional[int] = None) -> Union[ScorecardMetrics, List[ScorecardMetrics]]`
    - Si league_id: scorecard detallado de una liga usando SandboxScorecardService
    - Si no league_id: resumen de todas las ligas sandbox, ordenado por total_picks descendente
    - _Requisitos: 3.1, 3.5, 3.7_

  - [x] 5.8 Escribir test de propiedad para orden del resumen
    - **Propiedad 9: Orden del resumen de scorecards por total_picks descendente**
    - **Valida: Requisitos 3.5**

- [x] 6. Checkpoint — Verificar capas de aplicación e infraestructura
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 7. Capa de presentación: extensiones CLI
  - [x] 7.1 Extender `SyncCommand` en `src/presentation/cli/sync_command.py`
    - Agregar flags: `--discover-leagues` (booleano), `--activate-sandbox <int>` con `--season <int>`, `--deactivate-sandbox <int>`
    - Cada flag delega a `SandboxSyncUseCase` correspondiente
    - Formatear salida de discover agrupada por país
    - Mensajes de error claros para validaciones fallidas
    - _Requisitos: 1.1, 1.2, 2.1, 2.2, 2.3_

  - [x] 7.2 Extender `PerformanceCommand` en `src/presentation/cli/performance_command.py`
    - Agregar flag: `--sandbox-scorecard` (booleano) con `--league-id <int>` opcional
    - Delegar a `SandboxScorecardUseCase`
    - Formatear scorecard con métricas, advertencias de muestra insuficiente y advertencia de inactividad
    - _Requisitos: 3.1, 3.4, 3.5, 3.7_

- [x] 8. Integración: ruteo de picks a sandbox_picks
  - [x] 8.1 Modificar flujo de persistencia de picks en predict para rutear a `sandbox_picks`
    - Cuando el Pipeline D genera un pick para una liga con `is_sandbox = true`, persistir en `sandbox_picks` vía `SandboxRepository.save_sandbox_pick()` en lugar de `value_picks`
    - Las ligas de producción (`is_sandbox = false`) siguen usando `value_picks` sin cambios
    - _Requisitos: 2.4, 2.5_

  - [x] 8.2 Escribir test unitario para aislamiento de picks sandbox
    - Verificar que picks de ligas sandbox van a `sandbox_picks` y no a `value_picks`
    - Verificar que picks de ligas de producción siguen yendo a `value_picks`
    - **Propiedad 5: Aislamiento de picks sandbox respecto a producción**
    - _Requisitos: 2.4_

- [x] 9. Checkpoint final — Verificar integración completa
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

## Notas

- Las tareas marcadas con `*` son opcionales y pueden omitirse para un MVP más rápido
- Cada tarea referencia requisitos específicos para trazabilidad
- Los checkpoints aseguran validación incremental
- Los tests de propiedad usan Hypothesis (ya presente en el proyecto)
- No se modifica el Pipeline D (FROZEN) — solo se rutea la persistencia de picks
