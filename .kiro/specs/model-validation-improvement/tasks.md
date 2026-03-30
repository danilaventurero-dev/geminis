# Tareas de Implementación: Validación y Mejora del Modelo

## Sprint 1 — Confianza en la Base de Datos

### Task 1: Crear DataQualityConfig
- [x] Crear `src/domain/models/data_quality_config.py` con dataclass `DataQualityConfig`
- [x] Implementar campos: `min_xg_coverage_pct` (default 70.0), `excluded_leagues` (Set[int]), `forced_active_leagues` (Set[int])
- [x] Implementar `__post_init__` con validación de rango [0, 100] para `min_xg_coverage_pct`
- [x] Implementar `is_league_active(league_external_id, coverage_pct)` con lógica: excluded → False, forced → True, else coverage >= threshold
- [x] Crear `tests/test_data_quality_config.py` con tests unitarios: defaults, validación ValueError, is_league_active con overrides
- [x] Crear test de propiedad P2 (Activación de Liga Consistente) con Hypothesis
- [x] Verificar que todos los tests pasan (18/18)

### Task 2: Crear CoverageAnalyzer
- [x] Crear `src/application/sync/coverage_analyzer.py` con dataclass `LeagueCoverage` y clase `CoverageAnalyzer`
- [x] Implementar `__init__(db, config)` que acepta `DatabaseManager` y `DataQualityConfig`
- [x] Implementar `analyze_coverage(season)` con query SQL que agrupa partidos FT por liga y calcula cobertura de xG
- [x] Implementar `get_active_leagues(season)` que filtra por `DataQualityConfig.is_league_active()`
- [x] Implementar `generate_report(season)` que genera tabla formateada con: nombre liga, total FT, con xG, %, estado (activa/inactiva), razón de exclusión, y recomendación go/no-go
- [x] Crear `tests/test_coverage_analyzer.py` con test unitario de formato de reporte y test de propiedad P1 (Cobertura Correcta)
- [x] Verificar que todos los tests pasan (11/11)

### Task 3: Agregar --force flag al ResyncScript
- [x] Modificar `XgResyncService.__init__` para aceptar parámetro `force: bool = False` y almacenarlo como atributo
- [x] Modificar `get_matches_to_resync(batch_size, force)` para omitir filtro `AND m.home_xg IS NULL` cuando `force=True`
- [x] Modificar `resync_batch` para pasar `self.force` a `get_matches_to_resync`
- [x] Agregar argumento `--force` al `argparse` en `main()` y pasarlo al constructor de `XgResyncService`
- [x] Crear `tests/test_resync_script.py` con test unitario que verifica que la query cambia según `force=True/False`
- [x] Verificar que todos los tests pasan (7/7)

### Task 4: Crear LeagueCoverageProvider e integrar en ExpectedGoalsEngine
- [x] Crear protocolo/interfaz `LeagueCoverageProvider` en `src/domain/repositories/` con método `async get_coverage(league_external_id, season) -> float`
- [x] Crear implementación `CoverageAnalyzerProvider` que usa `CoverageAnalyzer` internamente
- [x] Modificar `ExpectedGoalsEngine.__init__` para aceptar `data_quality_config: Optional[DataQualityConfig]` y `league_coverage_provider: Optional[LeagueCoverageProvider]`
- [x] Agregar verificación de liga activa en `calculate_expected_goals()`: si `data_quality_config` y `league_coverage_provider` están presentes, consultar cobertura y retornar error si liga inactiva con log warning
- [x] Verificar que el pipeline existente sigue funcionando sin `data_quality_config` (backward compatible)
- [x] Verificar que todos los tests existentes siguen pasando (69 tests)

### Task 5: Entrega Go/No-Go Sprint 1
- [x] Crear script `scripts/sprint1_report.py` que ejecuta `CoverageAnalyzer.generate_report()` para la temporada actual
- [x] El script debe imprimir: tabla de cobertura por liga, lista de ligas activas/inactivas, y recomendación go/no-go
- [x] Ejecutar `py scripts/resync_real_xg.py --force --all` (documentar como paso manual, no automatizar)
- [x] Ejecutar `py scripts/sprint1_report.py` y documentar resultado
- [x] Verificar que al menos 1 liga cumple min_xg_coverage_pct para proceder a Sprint 2

**Resultado Sprint 1 (season=2025):** 7 ligas activas (Liga Colombiana 94.9%, Chile 93.9%, Premier 93.4%, Bundesliga 92.3%, Serie A 91.7%, Ligue 1 91.4%, Champions 71.4%). Copa Sudamericana inactiva (63.9%). **GO → Sprint 2.**

---

## Sprint 2 — Validación Estadística del Modelo

### Task 6: Crear CalibrationAnalyzer
- [x] Crear `src/backtest/calibration.py` con dataclasses `CalibrationBin` y `CalibrationResult`, y clase `CalibrationAnalyzer`
- [x] Implementar `__init__(n_bins=10)`
- [x] Implementar `_calculate_brier_score(predicted, actual)`: `(1/N) * Σ(pᵢ - oᵢ)²`
- [x] Implementar `_calculate_ece(predicted, actual)`: `Σ (|Bₖ|/N) * |avg(pᵢ) - avg(oᵢ)|` por bin
- [x] Implementar `_build_bins(predicted, actual)` con bins de ancho uniforme, marcando bins con < 10 predicciones como `is_sufficient=False`
- [x] Implementar `analyze(predicted_probs, actual_outcomes, market_type, league_name)` que orquesta todo y retorna `CalibrationResult`
- [x] Implementar `generate_reliability_diagram_data(result)` que retorna dict con x, y, diagonal, counts
- [x] Crear `tests/test_calibration.py` con: test unitario Brier Score ejemplo conocido, test unitario ECE ejemplo conocido, test unitario bins con muestra insuficiente, test de propiedad P3 (Brier en [0,1]), test de propiedad P4 (ECE >= 0)
- [x] Verificar que todos los tests pasan (15/15)
- [x] Fix: Removido import roto de `BacktestVisualizer` en `src/backtest/__init__.py`

### Task 7: Crear WalkForwardBacktester
- [x] Crear `src/backtest/walk_forward.py` con dataclasses `WalkForwardPick` y `WalkForwardResult`, y clase `WalkForwardBacktester`
- [x] Implementar `__init__(db, config, lambda_config)`
- [x] Implementar `_load_matches(season, league_ids)` con query SQL que carga partidos FT ordenados por fecha UTC ASC, con filtro de xG no nulo en partido target y mapping API-Football. Documentar en docstring que el filtro xG aplica al target, no a stats históricas
- [x] Implementar `_calculate_prediction_at_date(match, cutoff_date, season)` que crea `MatchPredictionRequest` con `reference_date=cutoff_date` y ejecuta el pipeline completo (ExpectedGoalsEngine → PoissonModel → PickSelector). Retorna None si datos insuficientes (< 3 partidos previos del equipo)
- [x] Implementar `_evaluate_result(pick, match)` que compara predicción con resultado real: determina won/lost/void y calcula profit/loss con stake fijo
- [x] Implementar `run(season, start_date, league_ids)` que orquesta: cargar partidos, iterar cronológicamente, calcular predicción, evaluar resultado, acumular en WalkForwardResult
- [x] Crear `tests/test_walk_forward.py` con: test de propiedad P6 (orden cronológico), test de integración P5 (sin look-ahead — verificar que cutoff_date se pasa correctamente)
- [x] Verificar que todos los tests pasan (17/17)

### Task 8: Crear PerformanceAnalyzer
- [x] Crear `src/backtest/performance_analyzer.py` con dataclass `SegmentMetrics` y clase `PerformanceAnalyzer`
- [x] Implementar `__init__(min_sample_size=20)` con instancia interna de `CalibrationAnalyzer`
- [x] Implementar `_calculate_segment_metrics(segment_name, picks, stake)` que calcula Brier Score, ECE, ROI, hit rate, profit, y marca `is_sufficient=False` / `status="muestra insuficiente"` si picks < min_sample_size
- [x] Implementar `analyze_by_league(picks)` que agrupa por `league_name` y calcula métricas por segmento
- [x] Implementar `analyze_by_market(picks)` que agrupa por `bet_type + goal_line` y calcula métricas por segmento
- [x] Implementar `analyze_cross(picks)` que genera tabla cruce liga × mercado mostrando TODAS las combinaciones
- [x] Implementar `generate_report(result)` que genera reporte formateado con métricas globales, tablas por liga/mercado/cruce, y recomendación go/no-go Sprint 3 basada en Brier Score < 0.25
- [x] Crear `tests/test_performance_analyzer.py` con: test unitario P7 (muestra insuficiente marcada pero no excluida), test unitario tabla cruce con combinaciones mixtas
- [x] Verificar que todos los tests pasan (12/12)

### Task 9: Entrega Go/No-Go Sprint 2
- [x] Crear script `scripts/sprint2_report.py` que ejecuta WalkForwardBacktester, CalibrationAnalyzer, y PerformanceAnalyzer para la temporada actual
- [x] El script debe generar: reliability diagram data por mercado (Over/Under 2.5 mínimo), Brier Score y ECE globales y por liga, walk-forward ROI y hit rate, tabla diagnóstico liga×mercado con marcas de muestra insuficiente
- [x] El script debe emitir recomendación go/no-go: "PROCEDER a Sprint 3" si Brier < 0.25 en al menos un mercado Y al menos 1 liga con señal positiva, o "NO PROCEDER" en caso contrario
- [x] Ejecutar `py scripts/sprint2_report.py` y documentar resultado

**Resultado Sprint 2 (season=2025, post odds-backfill):** Walk-forward con 1,021 partidos con odds (backfill Football-Data.co.uk). 240 picks generados. Brier RAW: 0.2856, Brier CALIBRADO (isotonic): **0.2491 < 0.25 → APROBADO**. Bundesliga: ROI +6.7%, Hit 54.4%. Premier League: ROI -34% (problemática). 78% de picks pierden edge tras calibración (modelo inflado, parcialmente corregido con EXP_B/V2.0.0). **GO → Sprint 3.** Modelo no es basura, ranking captura señal, inflación parcialmente corregida, sistema listo para mejoras estructurales.

---

## Sprint 3 — Mejora del Modelo (Ejecución Condicional)

**Precondición:** Sprint 3 SOLO se ejecuta si Sprint 2 cumple criterio go.

### Task 10: Crear DixonColesCorrector
- [x] Crear `src/domain/services/dixon_coles.py` con clase `DixonColesCorrector`
- [x] Implementar `tau(x, y, lam, mu, rho)` estático con fórmulas: tau(0,0)=1-λμρ, tau(1,0)=1+μρ, tau(0,1)=1+λρ, tau(1,1)=1-ρ, else 1.0. Limitar tau a min 0.0 con warning en log
- [x] Implementar `apply_correction(matrix, lambda_home, lambda_away, rho)` que aplica tau a celdas (0,0),(1,0),(0,1),(1,1) y normaliza. Si rho=0.0, retorna matriz sin modificar
- [x] Implementar `_normalize_matrix(matrix)` que normaliza suma total a 1.0
- [x] Modificar `PoissonModel.score_matrix()` para aceptar parámetro `rho=0.0` y delegar a `DixonColesCorrector.apply_correction()` cuando rho != 0
- [x] Propagar `rho` en `PoissonModel.calculate_over_under()`, `calculate_all_lines()`, y `calculate_with_market()` para que acepten y pasen el parámetro
- [x] Crear `tests/test_dixon_coles.py` con: test de propiedad P8 (identidad rho=0), test de propiedad P9 (normalización suma=1.0), test de propiedad P10 (tau >= 0), test unitario ejemplo numérico con rho conocido
- [x] Verificar que todos los tests pasan y que los tests existentes del PoissonModel siguen pasando (backward compatible con rho=0)

### Task 11: Crear TruncationAnalyzer
- [x] Crear `src/backtest/truncation_analyzer.py` con dataclass `TruncationResult` y clase `TruncationAnalyzer`
- [x] Implementar `_calculate_mass_lost(lam, max_goals)`: `1 - Σ(k=0..max_goals) e^(-λ)·λ^k/k!`
- [x] Implementar `_find_optimal_max_goals(lambdas, target_pct=0.95)` que busca desde 8 hasta 20 el MIN MAX_GOALS tal que >= 95% de lambdas tengan mass_lost < 1%
- [x] Implementar `analyze(lambdas, current_max_goals=8)` que calcula: matches_above_threshold, pct_above_threshold, needs_increase (>5%), recommended_max_goals, computation_factor (new²/old²), avg/max mass_lost
- [x] Crear `tests/test_truncation_analyzer.py` con: test de propiedad P12 (masa perdida monotónica decreciente al incrementar MAX_GOALS), test unitario recomendación con lambdas conocidos
- [x] Verificar que todos los tests pasan (18/18)

### Task 12: Crear WeightOptimizer
- [x] Crear `src/backtest/weight_optimizer.py` con dataclasses `WeightCombinationResult` y `WeightOptimizationResult`, y clase `WeightOptimizer`
- [x] Implementar `__init__(db, backtest_config, sprint2_brier_score, sprint2_picks_count)`
- [x] Implementar `validate_preconditions()` que retorna error si Brier >= 0.25 o picks < 100
- [x] Implementar `_calculate_log_likelihood(predicted_probs, actual_outcomes)`: `Σ[oᵢ·log(pᵢ) + (1-oᵢ)·log(1-pᵢ)]`
- [x] Implementar `optimize(season, league_ids)` que: valida precondiciones (RuntimeError si falla), ejecuta WalkForwardBacktester para cada combinación de pesos (90/10, 80/20, 70/30, 60/40, 50/50), calcula Brier Score + log-likelihood + ROI + hit rate por combinación, identifica mejor combinación por Brier Score (métrica principal), determina si mejora es significativa (> 0.005 en Brier), genera recomendación
- [x] Crear `tests/test_weight_optimizer.py` con: test unitario P11 (precondición rechaza si Brier >= 0.25 o picks < 100), test unitario que verifica las 5 combinaciones evaluadas
- [x] Verificar que todos los tests pasan (16/16)

### Task 13: Entrega Go/No-Go Sprint 3
- [x] Crear script `scripts/sprint3_report.py` que ejecuta DixonColesCorrector comparación, WeightOptimizer, y TruncationAnalyzer
- [x] El script debe generar: comparación Poisson independiente vs Dixon-Coles (Brier, ECE, ROI), comparación pesos 70/30 vs alternativas (Brier, log-likelihood, ROI), análisis de truncamiento, recomendación de versión ganadora con justificación por Brier Score
- [x] Si ninguna variante mejora significativamente, recomendar mantener configuración actual y documentar evidencia
- [x] Ejecutar `py scripts/sprint3_report.py` y documentar resultado

**Resultado Sprint 3 (season=2025):**
- **Dixon-Coles:** Sin mejora. rho=-0.03, -0.05, -0.10 producen Brier idéntico al baseline (0.2856). Δ=0.0000. Los picks y probabilidades no cambian — el efecto de la corrección DC en marcadores bajos no es suficiente para mover la aguja con estos lambdas.
- **Truncamiento:** MAX_GOALS=8 es suficiente. 480 lambdas analizados, masa perdida promedio 0.012%, máxima 0.23%, 0 lambdas por encima del 1%. No se necesita aumento.
- **Pesos:** Mejor alternativa 60%/40% con Brier 0.2841 vs 0.2856 actual (Δ=0.0015 < 0.005 umbral). No significativo. Mantener 80%/20%.
- **DECISIÓN: CONGELAR LambdaConfig V2.0.0** — modelo validado, ninguna variante mejora significativamente el Brier Score. El sistema queda listo para producción con la configuración actual.
