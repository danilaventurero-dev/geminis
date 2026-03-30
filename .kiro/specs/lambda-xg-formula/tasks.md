# Plan de Implementación: Fórmula Lambda basada en xG

## Visión General

Reemplazar el pipeline actual `RatingCalculator` + `ExpectedGoalsCalculator` por un nuevo `LambdaCalculator` de 3 capas basado en xG real. Incluye migración de esquema, restauración de datos xG desde API-Football, modificación de servicios de estadísticas, y rewiring del pipeline completo.

## Tareas

- [x] 1. Crear modelos de datos y configuración del dominio
  - [x] 1.1 Agregar `LambdaConfig` y `LambdaResult` a `src/prediction_models.py`
    - Crear dataclass `LambdaConfig` con todos los parámetros: `recent_matches`, `season_weight`, `recent_weight`, `fallback_weight`, `lambda_home_min`, `lambda_home_max`, `lambda_away_min`, `lambda_away_max`, `ratio_min`, `ratio_max`, `rho_dixon_coles`
    - Crear dataclass `LambdaResult` con campos: `lambda_home`, `lambda_away`, `lambda_home_struct`, `lambda_away_struct`, `lambda_home_recent`, `lambda_away_recent`, `error_message`
    - _Requisitos: 6.1, 6.4, 10.1_
  - [x] 1.2 Extender `TeamRecentForm` con campos de split local/visita en `src/prediction_models.py`
    - Agregar campos: `last5_home_xg_for`, `last5_home_xga`, `last5_away_xg_for`, `last5_away_xga`, `home_matches_count`, `away_matches_count`
    - Mantener campos existentes para compatibilidad
    - _Requisitos: 9.1_
  - [x] 1.3 Extender `ExpectedGoalsResult` con campos intermedios en `src/prediction_models.py`
    - Agregar campos opcionales: `lambda_home_struct`, `lambda_away_struct`, `lambda_home_recent`, `lambda_away_recent`
    - _Requisitos: 10.2_
  - [x]* 1.4 Escribir tests unitarios para `LambdaConfig`
    - Verificar valores por defecto correctos
    - Verificar que se puede crear sin argumentos
    - _Requisitos: 6.1, 6.3_

- [x] 2. Implementar `LambdaCalculator` (lógica de dominio pura)
  - [x] 2.1 Crear `src/domain/services/lambda_calculator.py` con la clase `LambdaCalculator`
    - Implementar constructor que acepta `LambdaConfig` opcional y valida `season_weight + recent_weight == 1.0`
    - Implementar `_apply_smoothing(team_value, league_avg, matches)` con fórmula bayesiana: `(team_value * matches + league_avg * fallback_weight) / (matches + fallback_weight)`
    - Implementar `_clamp_ratio(ratio)` que limita entre `config.ratio_min` y `config.ratio_max`
    - _Requisitos: 4.1, 4.2, 4.3, 6.2, 6.3, 1.3_
  - [x] 2.2 Implementar Capa 1: `_calculate_structural_lambdas`
    - Aplicar smoothing a cada estadística xG individual antes de calcular ratios
    - Calcular `home_attack_strength = clamp(smoothed_home_xg_for / league_home_avg_xg)`
    - Calcular `away_defense_weakness = clamp(smoothed_away_xga_away / league_home_avg_xg)`
    - `lambda_home_struct = league_home_avg_xg * home_attack_strength * away_defense_weakness`
    - Análogo para `lambda_away_struct` usando `league_away_avg_xg`
    - _Requisitos: 1.1, 1.2, 1.3, 4.1, 4.2_
  - [x] 2.3 Implementar Capa 2: `_calculate_recent_lambdas`
    - Calcular ratios recientes sin smoothing usando datos split local/visita
    - `lambda_home_recent = league_home_avg_xg * (recent_home_xg_for / league_home_avg_xg) * (recent_away_xga / league_home_avg_xg)`
    - Análogo para `lambda_away_recent`
    - _Requisitos: 2.1, 2.2, 2.3_
  - [x] 2.4 Implementar Capa 3: mezcla final y guardrails en método `calculate()`
    - Mezcla: `lambda_home = season_weight * lambda_home_struct + recent_weight * lambda_home_recent`
    - Guardrails: clamp home `[0.20, 3.50]`, away `[0.20, 3.00]`
    - Retornar `LambdaResult` con todos los componentes intermedios
    - Implementar fallback: si forma reciente no tiene xG split, usar solo lambda estructural
    - _Requisitos: 3.1, 3.2, 5.1, 5.2, 5.3, 5.4_
  - [x] 2.5 Implementar validación de inputs y manejo de errores
    - Validar que xG de temporada no sea nulo, retornar `LambdaResult` con error descriptivo si falta
    - Validar que promedios de liga xG > 0 y no nulos
    - Validar `season_weight + recent_weight == 1.0` en constructor (lanzar `ValueError`)
    - Eliminar factor home advantage explícito (1.10) — el split local/visita lo captura implícitamente
    - _Requisitos: 1.4, 3.3, 3.4, 10.3, 11.5_
  - [x]* 2.6 Escribir property test: Fórmula de Smoothing Bayesiano
    - **Property 5: Fórmula de Smoothing Bayesiano**
    - Generar `team_value >= 0`, `league_avg > 0`, `matches >= 0`, `fallback_weight > 0`
    - Verificar que resultado == `(team_value * matches + league_avg * fallback_weight) / (matches + fallback_weight)`
    - **Valida: Requisitos 4.1, 4.2**
  - [x]* 2.7 Escribir property test: Invariante de Clamp en Ratios
    - **Property 2: Invariante de Clamp en Ratios**
    - Generar inputs extremos al `LambdaCalculator`
    - Verificar que todos los ratios intermedios están en `[config.ratio_min, config.ratio_max]`
    - **Valida: Requisito 1.3**
  - [x]* 2.8 Escribir property test: Fórmula de Lambda Estructural
    - **Property 1: Fórmula de Lambda Estructural**
    - Generar `TeamSeasonStatistics` y `LeagueAverages` aleatorios válidos
    - Verificar que `lambda_home_struct` y `lambda_away_struct` cumplen la fórmula con smoothing y clamp
    - **Valida: Requisitos 1.1, 1.2**
  - [x]* 2.9 Escribir property test: Fórmula de Lambda Reciente
    - **Property 3: Fórmula de Lambda Reciente**
    - Generar `TeamRecentForm` aleatorios con xG split válido
    - Verificar que `lambda_home_recent` y `lambda_away_recent` cumplen la fórmula
    - **Valida: Requisitos 2.1, 2.2**
  - [x]* 2.10 Escribir property test: Fórmula de Mezcla Ponderada
    - **Property 4: Fórmula de Mezcla Ponderada**
    - Generar lambdas estructurales y recientes, y pesos que sumen 1.0
    - Verificar que lambda final == `season_weight * struct + recent_weight * recent` (antes de guardrails)
    - **Valida: Requisitos 3.1, 3.2**
  - [x]* 2.11 Escribir property test: Invariante de Guardrails
    - **Property 6: Invariante de Guardrails**
    - Generar inputs variados al `LambdaCalculator`
    - Verificar que `lambda_home` está en `[0.20, 3.50]` y `lambda_away` en `[0.20, 3.00]` para resultados exitosos
    - **Valida: Requisitos 5.1, 5.2, 5.3, 5.4**
  - [x]* 2.12 Escribir property test: Error para Inputs Nulos
    - **Property 7: Error Descriptivo para Inputs Nulos**
    - Generar inputs con al menos un campo xG de temporada nulo
    - Verificar que retorna `LambdaResult` con lambdas en `None` y `error_message` no vacío
    - **Valida: Requisitos 1.4, 10.3**

- [x] 3. Checkpoint - Verificar LambdaCalculator
  - 16/16 tests pasando (unitarios + property-based). Todo OK.


- [x] 4. Migración de esquema y script de re-sincronización xG
  - [x] 4.1 Crear script de migración `scripts/migrate_add_lambda_columns.py`
    - Agregar columnas `home_lambda` (FLOAT, nullable) y `away_lambda` (FLOAT, nullable) a tabla `matches`
    - Agregar columna `home_lambda` y `away_lambda` al modelo `MatchORM` en `src/db_models.py`
    - _Requisitos: 7.1, 11.3_
  - [x] 4.2 Crear script de re-sincronización `scripts/resync_real_xg.py`
    - Consultar todos los partidos FT con mapping a API-Football
    - Para cada partido, llamar a `/fixtures?id={api_football_id}` y extraer `score.xg.home`/`score.xg.away`
    - Actualizar `home_xg`/`away_xg` con xG real (o NULL si no disponible)
    - Limpiar `home_xg`/`away_xg` de partidos NS (futuros) dejándolos como NULL
    - Respetar rate limit: 100 req/min con `asyncio.sleep(0.6)` entre requests
    - Procesar en lotes de 100 partidos
    - Implementar retry con backoff exponencial (3 intentos) para errores de red
    - Pausa de 60 segundos al recibir HTTP 429
    - Reportar estadísticas al finalizar: partidos actualizados, sin xG, errores
    - _Requisitos: 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_

- [x] 5. Modificar servicios de estadísticas para proveer datos xG
  - [x] 5.1 Modificar `TeamStatisticsService` para poblar campos xG de temporada
    - En `_calculate_home_stats()` y `_calculate_away_stats()`: poblar `avg_home_xg`, `avg_home_xga`, `avg_away_xg`, `avg_away_xga` desde columnas `home_xg`/`away_xg` de la DB
    - Excluir partidos con xG nulo del cálculo de promedios xG
    - _Requisitos: 8.1, 8.4_
  - [x] 5.2 Modificar `TeamStatisticsService.get_recent_form()` para split local/visita
    - Agregar queries separadas para últimos N partidos como local y como visita
    - Poblar los nuevos campos: `last5_home_xg_for`, `last5_home_xga`, `last5_away_xg_for`, `last5_away_xga`, `home_matches_count`, `away_matches_count`
    - Cuando un equipo tiene menos de N partidos en un contexto, usar todos los disponibles
    - _Requisitos: 8.2, 9.2, 9.3_
  - [x] 5.3 Modificar `LeagueStatisticsService.get_league_averages()` para poblar xG de liga
    - Poblar `league_avg_home_xg` y `league_avg_away_xg` desde columnas `home_xg`/`away_xg`
    - Excluir partidos con xG nulo del cálculo
    - _Requisitos: 8.3, 8.4_
  - [x]* 5.4 Escribir property test: Cálculo Correcto de Promedios xG
    - **Property 8: Cálculo Correcto de Promedios xG**
    - Generar conjunto de partidos terminados con valores xG conocidos
    - Verificar que promedios calculados == media aritmética de valores xG no nulos
    - **Valida: Requisitos 8.1, 8.2, 8.3**
  - [x]* 5.5 Escribir property test: Exclusión de Partidos sin xG
    - **Property 9: Exclusión de Partidos sin xG**
    - Generar partidos mixtos (con/sin xG)
    - Verificar que promedios se basan exclusivamente en partidos con xG no nulo
    - **Valida: Requisito 8.4**
  - [x]* 5.6 Escribir property test: Split Local/Visita en Forma Reciente
    - **Property 10: Split Local/Visita en Forma Reciente**
    - Generar partidos home/away para un equipo
    - Verificar que `last5_home_xg_for`/`last5_home_xga` usan solo partidos de local y viceversa
    - **Valida: Requisito 9.2**

- [x] 6. Checkpoint - Verificar servicios de estadísticas
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 7. Integrar LambdaCalculator con el pipeline existente
  - [x] 7.1 Modificar `ExpectedGoalsEngine` para usar `LambdaCalculator`
    - Cambiar constructor: aceptar `LambdaCalculator` en lugar de `RatingCalculator` + `ExpectedGoalsCalculator`
    - En `calculate_expected_goals()`: llamar a `LambdaCalculator.calculate()` con las estadísticas obtenidas
    - Mapear `LambdaResult` a `ExpectedGoalsResult` (incluyendo campos intermedios)
    - Pasar `lambda_home`/`lambda_away` como `expected_home_goals`/`expected_away_goals`
    - _Requisitos: 11.1, 11.2_
  - [x] 7.2 Modificar `workflow_con_odds_automaticas.py` para persistir lambdas correctamente
    - Cambiar `UPDATE matches SET home_xg = :hxg, away_xg = :axg` por `UPDATE matches SET home_lambda = :hl, away_lambda = :al`
    - No modificar `home_xg`/`away_xg` al guardar predicciones
    - Actualizar la instanciación del engine para usar `LambdaCalculator` en lugar de `RatingCalculator` + `ExpectedGoalsCalculator`
    - _Requisitos: 7.6, 11.4_
  - [x] 7.3 Actualizar CLI y cualquier otro punto de entrada que instancie `ExpectedGoalsEngine`
    - Verificar `cli.py` y `src/presentation/cli/` para actualizar la creación del engine
    - Asegurar que `LambdaConfig` se pasa correctamente
    - _Requisitos: 11.1_
  - [x]* 7.4 Escribir tests de integración del pipeline completo
    - Test end-to-end: desde `MatchPredictionRequest` hasta `ExpectedGoalsResult` con lambdas
    - Verificar que `ExpectedGoalsResult` incluye componentes intermedios
    - Verificar que el workflow persiste en `home_lambda`/`away_lambda` y no toca `home_xg`/`away_xg`
    - _Requisitos: 11.1, 11.2, 11.3, 11.4_

- [x] 8. Checkpoint final - Verificar integración completa
  - Todos los tests pasan (36/36). Lambda spec completada.

## Notas

- Las tareas marcadas con `*` son opcionales y pueden omitirse para un MVP más rápido
- Cada tarea referencia requisitos específicos para trazabilidad
- Los checkpoints aseguran validación incremental
- Los property tests validan propiedades universales de correctitud con Hypothesis
- Los scripts de migración y re-sincronización (tarea 4) son one-time y deben ejecutarse manualmente
- El `LambdaCalculator` es lógica pura de dominio sin dependencias de I/O, facilitando el testing
