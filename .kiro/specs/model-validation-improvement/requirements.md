# Documento de Requisitos: Validación y Mejora del Modelo

## Introducción

Este documento define los requisitos para un plan de mejora en 3 sprints del sistema de value betting. El objetivo es establecer confianza en los datos base (Sprint 1), validar estadísticamente el modelo predictivo (Sprint 2), y mejorar la precisión del modelo con correcciones matemáticas avanzadas (Sprint 3). Cada sprint construye sobre el anterior, asegurando que las mejoras se apliquen sobre datos limpios y validados.

**Cada sprint tiene criterios go/no-go que deben cumplirse antes de avanzar al siguiente.**

## Glosario

- **ResyncScript**: Script one-time que consulta API-Football fixture por fixture para restaurar valores de xG real en la base de datos
- **CoverageAnalyzer**: Componente que analiza el porcentaje de partidos con xG real disponible por liga
- **DataQualityConfig**: Dataclass de configuración de calidad de datos, separada de LambdaConfig. Define parámetros como cobertura mínima de xG por liga y lista de ligas activas/inactivas para el modelo
- **CalibrationAnalyzer**: Componente que genera diagramas de fiabilidad (reliability diagrams) comparando probabilidades predichas vs frecuencias observadas
- **WalkForwardBacktester**: Componente que ejecuta backtesting walk-forward simulando el proceso real de predicción sin look-ahead bias, ordenando partidos por fecha de kickoff (timestamp UTC)
- **PerformanceAnalyzer**: Componente que mide métricas de rendimiento (ROI, hit rate, CLV) segmentadas por liga y mercado
- **DixonColesCorrector**: Componente que aplica la corrección Dixon-Coles a la matriz de probabilidades Poisson para ajustar correlación en resultados de pocos goles
- **WeightOptimizer**: Componente que determina pesos óptimos temporada/reciente basándose en datos históricos. Solo se ejecuta si Sprint 2 valida calibración razonable y muestra suficiente
- **TruncationAnalyzer**: Componente que detecta si el valor actual de MAX_GOALS causa truncamiento significativo en las probabilidades
- **PoissonModel**: Modelo existente que calcula probabilidades Over/Under usando distribución de Poisson bivariada
- **LambdaCalculator**: Servicio de dominio existente que calcula lambdas en 3 capas (estructural + reciente + mezcla)
- **LambdaConfig**: Dataclass de configuración del LambdaCalculator. Contiene SOLO parámetros del cálculo de lambdas (pesos, límites, smoothing, rho). NO contiene parámetros de calidad de datos
- **xG_real**: Valor de Expected Goals reportado por API-Football para un partido terminado
- **Reliability_Diagram**: Gráfico que compara probabilidades predichas (eje X) vs frecuencias observadas (eje Y) para evaluar calibración
- **Walk_Forward**: Metodología de backtesting donde cada predicción usa solo datos disponibles hasta la fecha del pick. Opera por fecha de kickoff (timestamp UTC), NO por jornada nominal
- **Look_Ahead_Bias**: Error metodológico donde se usan datos futuros para generar predicciones pasadas
- **Dixon_Coles_Correction**: Ajuste matemático que modifica probabilidades de resultados con pocos goles (0-0, 1-0, 0-1, 1-1) para corregir la subestimación del modelo Poisson independiente
- **Cobertura_xG**: Porcentaje de partidos terminados que tienen valores xG real no nulos en la base de datos
- **Brier_Score**: Métrica principal de calibración probabilística. Mide la diferencia cuadrática media entre probabilidades predichas y resultados binarios (0 o 1). Menor es mejor
- **ECE**: Expected Calibration Error. Mide el error promedio ponderado entre probabilidad predicha y frecuencia observada por bin. Complementa al Brier Score
- **min_sample_size**: Parámetro configurable que define el número mínimo de picks para considerar una combinación liga × mercado como estadísticamente significativa (por defecto 20)

## Orden de Prioridad de Métricas

En esta fase de validación, la prioridad es evaluar calidad probabilística del modelo, no maximizar dinero. El orden de prioridad de métricas es:

1. **Brier Score** — calibración probabilística (métrica principal)
2. **ECE** — Expected Calibration Error (complemento de calibración)
3. **ROI** — retorno sobre inversión (métrica financiera secundaria)
4. **Hit rate** — tasa de acierto (métrica informativa)

Justificación: un modelo bien calibrado es prerequisito para generar valor sostenible. Optimizar ROI sin calibración lleva a sobreajuste.

## Reglas Go/No-Go por Sprint

### Sprint 1 → Sprint 2

**Pregunta clave:** ¿Tenemos cobertura suficiente de xG por liga? ¿Qué ligas quedan activas?

**Entrega obligatoria:**
- Tabla de cobertura de xG por liga (nombre, total partidos FT, partidos con xG, porcentaje)
- Lista final de ligas activas/inactivas según DataQualityConfig
- Decisión documentada de qué ligas se excluyen y por qué

**Criterio go:** Al menos 1 liga con cobertura ≥ min_xg_coverage_pct configurado en DataQualityConfig.

### Sprint 2 → Sprint 3

**Pregunta clave:** ¿El modelo está razonablemente calibrado? ¿Hay señal suficiente?

**Entrega obligatoria:**
- Reliability diagram por mercado principal (Over/Under 2.5 como mínimo)
- Brier Score y ECE globales y por liga
- Walk-forward ROI y hit rate
- Diagnóstico por liga/mercado (tabla con marcas de muestra insuficiente)

**Criterio go:** Brier Score < 0.25 en al menos un mercado principal, y al menos 1 liga con señal positiva en walk-forward.

### Sprint 3: Ejecución Condicional

**Pregunta clave:** ¿Dixon-Coles o nuevos pesos mejoran métricas de forma real?

**Precondición:** Sprint 3 SOLO se ejecuta si Sprint 2 valida base suficiente (criterio go cumplido).

**Entrega obligatoria:**
- Comparación Poisson independiente vs Dixon-Coles (Brier Score, ECE, ROI)
- Comparación pesos 70/30 vs alternativas (log-likelihood, Brier Score, ROI)
- Recomendación de versión ganadora con justificación estadística

## Requisitos


---

## Sprint 1 — Confianza en la Base de Datos

### Requisito 1: Re-sincronización de xG Real desde API-Football

**User Story:** Como analista, quiero restaurar los valores de xG real en la base de datos desde API-Football, para que el modelo predictivo opere sobre datos reales en lugar de predicciones contaminadas.

#### Criterios de Aceptación

1. WHEN el ResyncScript se ejecuta, THE ResyncScript SHALL consultar todos los partidos con estado FT que tengan mapping a API-Football en la tabla `match_external_mappings`
2. WHEN el ResyncScript obtiene datos de un fixture, THE ResyncScript SHALL extraer los valores de xG real del fixture desde la respuesta del proveedor (API-Football) y mapearlos a las columnas `home_xg` / `away_xg` del partido correspondiente
3. WHEN API-Football no devuelve xG para un partido terminado, THE ResyncScript SHALL establecer `home_xg` y `away_xg` como NULL para ese partido
4. WHILE el ResyncScript está ejecutándose, THE ResyncScript SHALL respetar el rate limit de API-Football enviando como máximo 100 requests por minuto (mínimo 0.6 segundos entre requests)
5. WHEN el ResyncScript encuentra un partido con estado NS (no iniciado), THE ResyncScript SHALL establecer `home_xg` y `away_xg` como NULL para ese partido
6. IF un request a API-Football falla por error de red o timeout, THEN THE ResyncScript SHALL reintentar con backoff exponencial hasta 3 intentos antes de saltar el partido y registrar el error en el log
7. IF API-Football responde con código 429 (rate limit), THEN THE ResyncScript SHALL pausar la ejecución 60 segundos antes de reintentar
8. WHEN el ResyncScript finaliza, THE ResyncScript SHALL reportar un resumen con: total de partidos procesados, partidos con xG restaurado, partidos sin xG disponible, y errores encontrados
9. THE ResyncScript SHALL procesar los partidos en lotes de 100 para gestionar memoria y permitir checkpoints de progreso

### Requisito 2: Análisis de Cobertura de xG por Liga

**User Story:** Como analista, quiero conocer el porcentaje de partidos con xG real disponible por liga, para tomar decisiones informadas sobre qué ligas incluir en el modelo.

#### Criterios de Aceptación

1. WHEN el CoverageAnalyzer se ejecuta para una temporada, THE CoverageAnalyzer SHALL calcular el porcentaje de partidos terminados (FT) que tienen valores `home_xg` y `away_xg` no nulos, agrupado por liga
2. THE CoverageAnalyzer SHALL reportar para cada liga: nombre de la liga, total de partidos terminados, partidos con xG disponible, y porcentaje de cobertura
3. WHEN el CoverageAnalyzer detecta una liga con cobertura inferior al threshold configurado en DataQualityConfig, THE CoverageAnalyzer SHALL marcar esa liga como "cobertura insuficiente" en el reporte

### Requisito 3: Definición de Ligas Activas por Calidad de Datos

**User Story:** Como analista, quiero definir un threshold mínimo de cobertura de xG para activar o desactivar ligas, para que el modelo solo opere sobre ligas con datos confiables.

#### Criterios de Aceptación

1. THE DataQualityConfig SHALL incluir un parámetro `min_xg_coverage_pct` (por defecto 70.0) que define el porcentaje mínimo de cobertura de xG requerido para considerar una liga activa
2. THE DataQualityConfig SHALL ser una dataclass independiente de LambdaConfig, conteniendo exclusivamente parámetros de calidad de datos y activación de ligas
3. WHEN el sistema genera predicciones, THE ExpectedGoalsEngine SHALL consultar DataQualityConfig para excluir ligas cuya Cobertura_xG sea inferior al `min_xg_coverage_pct` configurado
4. WHEN una liga es excluida por cobertura insuficiente, THE ExpectedGoalsEngine SHALL registrar un log warning indicando el nombre de la liga y su porcentaje de cobertura actual

### Requisito 10: Entrega Go/No-Go Sprint 1

**User Story:** Como analista, quiero una entrega formal de Sprint 1 con tabla de cobertura y lista de ligas activas, para decidir si proceder a Sprint 2.

#### Criterios de Aceptación

1. WHEN Sprint 1 finaliza, THE CoverageAnalyzer SHALL generar una tabla de cobertura por liga con: nombre de liga, total partidos FT, partidos con xG, porcentaje de cobertura, y estado (activa/inactiva según DataQualityConfig)
2. WHEN Sprint 1 finaliza, THE sistema SHALL generar una lista final de ligas activas e inactivas con justificación de exclusión para cada liga inactiva
3. IF ninguna liga alcanza el min_xg_coverage_pct configurado, THEN THE sistema SHALL reportar que no hay ligas viables y recomendar no proceder a Sprint 2

---

## Sprint 2 — Validación Estadística del Modelo

### Requisito 4: Calibración del Modelo (Reliability Diagram)

**User Story:** Como analista, quiero evaluar si las probabilidades predichas por el modelo reflejan las frecuencias reales observadas, para identificar sesgos sistemáticos en las predicciones.

#### Criterios de Aceptación

1. WHEN el CalibrationAnalyzer recibe un conjunto de predicciones históricas con resultados conocidos, THE CalibrationAnalyzer SHALL agrupar las predicciones en bins de probabilidad (por defecto 10 bins de ancho 0.10: [0.0-0.1), [0.1-0.2), ..., [0.9-1.0])
2. WHEN el CalibrationAnalyzer calcula un bin, THE CalibrationAnalyzer SHALL computar la probabilidad media predicha y la frecuencia observada de aciertos dentro de ese bin
3. THE CalibrationAnalyzer SHALL generar un Reliability_Diagram que muestre la probabilidad predicha (eje X) vs la frecuencia observada (eje Y), junto con la línea diagonal de calibración perfecta
4. THE CalibrationAnalyzer SHALL calcular métricas de calibración en orden de prioridad: Brier Score (principal), ECE, y el número de predicciones por bin
5. WHEN un bin contiene menos de 10 predicciones, THE CalibrationAnalyzer SHALL marcar ese bin como "muestra insuficiente" en el reporte
6. THE CalibrationAnalyzer SHALL soportar filtrado por tipo de mercado (Over/Under) y por línea de goles (1.5, 2.5, 3.5, etc.)

### Requisito 5: Walk-Forward Backtesting

**User Story:** Como analista, quiero ejecutar backtesting walk-forward que simule el proceso real de predicción, para obtener métricas de rendimiento sin Look_Ahead_Bias.

#### Criterios de Aceptación

1. WHEN el WalkForwardBacktester procesa un partido histórico con fecha T, THE WalkForwardBacktester SHALL usar exclusivamente datos de partidos con fecha anterior a T para calcular estadísticas de temporada, forma reciente y promedios de liga
2. WHEN el WalkForwardBacktester genera una predicción para un partido, THE WalkForwardBacktester SHALL invocar el mismo pipeline de predicción que el sistema usa en producción (LambdaCalculator + PoissonModel + PickSelector)
3. THE WalkForwardBacktester SHALL procesar los partidos en orden cronológico estricto por fecha de kickoff (timestamp UTC), actualizando las estadísticas disponibles después de cada fecha procesada
4. THE WalkForwardBacktester SHALL usar la fecha de kickoff (timestamp UTC) como unidad temporal de ordenamiento, NO la jornada nominal de la liga, dado que las jornadas se solapan entre ligas y existen partidos reprogramados
5. WHEN el WalkForwardBacktester finaliza, THE WalkForwardBacktester SHALL reportar métricas en orden de prioridad: Brier Score, ECE, ROI, hit rate, total de partidos evaluados, picks generados, y profit/loss acumulado
6. THE WalkForwardBacktester SHALL permitir configurar la fecha de inicio del backtesting (por defecto, después de las primeras 5 jornadas de cada liga para tener datos mínimos)
7. IF el WalkForwardBacktester detecta que un partido no tiene datos suficientes para generar predicción (menos de 3 partidos previos del equipo), THEN THE WalkForwardBacktester SHALL saltar ese partido y registrarlo como "datos insuficientes"

### Requisito 6: Performance por Liga y Mercado

**User Story:** Como analista, quiero medir el rendimiento del modelo segmentado por liga y tipo de mercado, para identificar dónde el modelo funciona mejor y dónde necesita ajustes.

#### Criterios de Aceptación

1. WHEN el PerformanceAnalyzer recibe resultados de backtesting, THE PerformanceAnalyzer SHALL calcular métricas de rendimiento agrupadas por liga: Brier Score, ECE, ROI, hit rate, número de picks, y profit/loss
2. WHEN el PerformanceAnalyzer recibe resultados de backtesting, THE PerformanceAnalyzer SHALL calcular métricas de rendimiento agrupadas por mercado (Over/Under) y línea de goles: Brier Score, ROI, hit rate, número de picks, y profit/loss
3. THE PerformanceAnalyzer SHALL generar una tabla resumen con el cruce liga × mercado, mostrando TODAS las combinaciones con Brier Score, ROI y hit rate
4. THE PerformanceAnalyzer SHALL aceptar un parámetro configurable `min_sample_size` (por defecto 20) que define el número mínimo de picks para considerar una combinación estadísticamente significativa
5. WHEN una combinación liga × mercado tiene menos de `min_sample_size` picks, THE PerformanceAnalyzer SHALL mostrar la combinación en la tabla pero marcarla como "muestra insuficiente", sin excluirla del reporte
6. THE PerformanceAnalyzer SHALL incluir una columna de estado en la tabla que indique "significativa" o "muestra insuficiente" según el `min_sample_size` configurado

### Requisito 11: Entrega Go/No-Go Sprint 2

**User Story:** Como analista, quiero una entrega formal de Sprint 2 con métricas de calibración y diagnóstico por liga/mercado, para decidir si proceder a Sprint 3.

#### Criterios de Aceptación

1. WHEN Sprint 2 finaliza, THE CalibrationAnalyzer SHALL generar un reliability diagram por mercado principal (Over/Under 2.5 como mínimo)
2. WHEN Sprint 2 finaliza, THE CalibrationAnalyzer SHALL reportar Brier Score y ECE globales y desglosados por liga
3. WHEN Sprint 2 finaliza, THE WalkForwardBacktester SHALL reportar ROI y hit rate del walk-forward
4. WHEN Sprint 2 finaliza, THE PerformanceAnalyzer SHALL generar la tabla diagnóstico por liga/mercado con marcas de muestra insuficiente según min_sample_size
5. IF el Brier Score es ≥ 0.25 en todos los mercados principales y ninguna liga muestra señal positiva en walk-forward, THEN THE sistema SHALL recomendar no proceder a Sprint 3 y revisar el modelo base

---

## Sprint 3 — Mejora del Modelo (Ejecución Condicional)

**Precondición:** Sprint 3 SOLO se ejecuta si Sprint 2 cumple el criterio go (Brier Score < 0.25 en al menos un mercado principal y al menos 1 liga con señal positiva en walk-forward). Ejecutar Sprint 3 sin esta validación arriesga sobreajustar pesos y correcciones sobre una base dudosa.

### Requisito 7: Corrección Dixon-Coles

**User Story:** Como analista, quiero aplicar la corrección Dixon-Coles al modelo Poisson, para mejorar la precisión en resultados de pocos goles (0-0, 1-0, 0-1, 1-1) donde el modelo Poisson independiente subestima la correlación.

#### Criterios de Aceptación

1. WHEN el DixonColesCorrector recibe una matriz de probabilidades Poisson y un parámetro rho, THE DixonColesCorrector SHALL aplicar el factor de corrección tau(x, y, lambda, mu, rho) a las celdas (0,0), (1,0), (0,1) y (1,1) de la matriz
2. WHEN rho es igual a 0.0, THE DixonColesCorrector SHALL retornar la matriz sin modificaciones (comportamiento idéntico al modelo Poisson independiente actual)
3. THE DixonColesCorrector SHALL normalizar la matriz corregida para que la suma total de probabilidades sea 1.0
4. THE PoissonModel SHALL aceptar un parámetro opcional `rho` (por defecto 0.0 desde LambdaConfig.rho_dixon_coles) y aplicar la corrección Dixon-Coles cuando rho sea distinto de 0.0
5. WHEN el DixonColesCorrector aplica la corrección, THE DixonColesCorrector SHALL usar la función tau definida como:
   - tau(0, 0, λ, μ, ρ) = 1 - λ·μ·ρ
   - tau(1, 0, λ, μ, ρ) = 1 + μ·ρ
   - tau(0, 1, λ, μ, ρ) = 1 + λ·ρ
   - tau(1, 1, λ, μ, ρ) = 1 - ρ
6. IF el valor de rho produce un factor tau negativo para alguna celda, THEN THE DixonColesCorrector SHALL limitar tau a un mínimo de 0.0 y registrar un warning en el log

### Requisito 8: Optimización de Pesos Temporada/Reciente

**User Story:** Como analista, quiero evaluar si los pesos fijos 70/30 (temporada/reciente) son óptimos, para considerar pesos dinámicos que se adapten a la cantidad de datos disponibles.

#### Criterios de Aceptación

1. WHEN el WeightOptimizer recibe resultados de backtesting walk-forward para múltiples configuraciones de pesos, THE WeightOptimizer SHALL identificar la combinación de pesos que maximiza el log-likelihood de las predicciones
2. THE WeightOptimizer SHALL evaluar al menos las siguientes combinaciones de pesos (temporada/reciente): 90/10, 80/20, 70/30, 60/40, 50/50
3. WHEN el WeightOptimizer finaliza, THE WeightOptimizer SHALL reportar para cada combinación de pesos: log-likelihood, Brier Score, ROI del backtesting, y hit rate
4. THE WeightOptimizer SHALL reportar si la diferencia entre la mejor combinación y los pesos actuales (70/30) es estadísticamente significativa (usando un threshold de mejora en Brier Score mayor a 0.005)
5. THE WeightOptimizer SHALL ejecutarse SOLO si Sprint 2 validó calibración razonable (Brier Score < 0.25 en al menos un mercado) y existe muestra histórica limpia suficiente (al menos 100 picks en walk-forward)
6. IF Sprint 2 no cumplió el criterio go, THEN THE WeightOptimizer SHALL rechazar la ejecución y registrar un error indicando que la base de calibración es insuficiente para optimizar pesos

### Requisito 9: Análisis de Truncamiento de MAX_GOALS

**User Story:** Como analista, quiero verificar si el valor actual de MAX_GOALS (8) causa truncamiento significativo en las probabilidades calculadas, para ajustarlo si es necesario.

#### Criterios de Aceptación

1. WHEN el TruncationAnalyzer recibe un conjunto de lambdas históricos, THE TruncationAnalyzer SHALL calcular la masa de probabilidad perdida (1 - suma de probabilidades de 0 a MAX_GOALS) para cada lambda
2. THE TruncationAnalyzer SHALL reportar el porcentaje de partidos donde la masa perdida supera el 1% del total
3. WHEN la masa de probabilidad perdida supera el 1% para más del 5% de los partidos analizados, THE TruncationAnalyzer SHALL recomendar incrementar MAX_GOALS y reportar el valor mínimo necesario para reducir la masa perdida por debajo del 1% en el 95% de los casos
4. THE TruncationAnalyzer SHALL evaluar el impacto en tiempo de cálculo de incrementar MAX_GOALS, reportando el factor de incremento en operaciones de la matriz (proporcional a MAX_GOALS²)

### Requisito 12: Entrega Go/No-Go Sprint 3

**User Story:** Como analista, quiero una entrega formal de Sprint 3 con comparaciones de modelos y recomendación de versión ganadora, para decidir qué configuración adoptar en producción.

#### Criterios de Aceptación

1. WHEN Sprint 3 finaliza, THE sistema SHALL generar una comparación Poisson independiente vs Dixon-Coles con métricas: Brier Score, ECE, y ROI
2. WHEN Sprint 3 finaliza, THE WeightOptimizer SHALL generar una comparación de pesos 70/30 vs las alternativas evaluadas con métricas: log-likelihood, Brier Score, y ROI
3. WHEN Sprint 3 finaliza, THE sistema SHALL emitir una recomendación de versión ganadora (configuración de rho + pesos) con justificación estadística basada en Brier Score como métrica principal
4. IF ninguna variante mejora significativamente sobre la configuración actual (Poisson independiente + 70/30), THEN THE sistema SHALL recomendar mantener la configuración actual y documentar los resultados como evidencia