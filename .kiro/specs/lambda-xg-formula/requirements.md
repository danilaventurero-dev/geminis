# Documento de Requisitos: Fórmula Lambda basada en xG

## Introducción

Reemplazar el cálculo actual de `lambda_home` y `lambda_away` en el modelo Poisson por una fórmula de 3 capas basada en Expected Goals (xG/xGA). Actualmente el `RatingCalculator` usa solo goles reales para calcular ratings de ataque y defensa. La nueva fórmula usará datos de xG con split local/visita, forma reciente configurable, smoothing para muestras pequeñas y límites de seguridad. Los campos xG ya existen en los modelos de datos (`TeamSeasonStatistics`, `TeamRecentForm`, `LeagueAverages`) pero no se utilizan.

## Glosario

- **Lambda_Calculator**: Nuevo servicio de dominio que reemplaza a `RatingCalculator` + `ExpectedGoalsCalculator`, calculando lambdas directamente desde estadísticas xG en 3 capas
- **Lambda_Struct**: Lambda estructural calculado con estadísticas xG de toda la temporada, ponderado por fortaleza ofensiva y debilidad defensiva relativas a la liga
- **Lambda_Recent**: Lambda de forma reciente calculado con estadísticas xG de los últimos N partidos
- **Lambda_Final**: Lambda resultante de la mezcla ponderada de Lambda_Struct y Lambda_Recent, listo para el modelo Poisson
- **Smoothing**: Técnica de suavizado bayesiano que mezcla el valor del equipo con el promedio de liga cuando hay pocas muestras, usando la fórmula `(team_value * matches + league_avg * fallback_weight) / (matches + fallback_weight)`
- **xG (Expected Goals)**: Goles esperados generados por un equipo, basados en la calidad de las oportunidades creadas
- **xGA (Expected Goals Against)**: Goles esperados concedidos por un equipo, basados en la calidad de las oportunidades permitidas
- **ExpectedGoalsEngine**: Orquestador existente que coordina el flujo completo de cálculo de goles esperados
- **TeamStatisticsService**: Servicio existente que obtiene estadísticas de equipo desde la base de datos
- **LeagueStatisticsService**: Servicio existente que obtiene promedios de liga desde la base de datos
- **LambdaConfig**: Dataclass con todos los parámetros configurables del cálculo (pesos, límites, ventana reciente, fallback_weight)

## Requisitos

### Requisito 1: Cálculo de Lambda Estructural (Capa 1)

**User Story:** Como sistema de predicción, quiero calcular lambdas estructurales usando xG/xGA de temporada con split local/visita, para que las predicciones reflejen la fortaleza ofensiva y debilidad defensiva real de cada equipo relativa a la liga.

#### Criterios de Aceptación

1. WHEN el Lambda_Calculator recibe estadísticas de temporada de ambos equipos y promedios de liga, THE Lambda_Calculator SHALL calcular `lambda_home_struct` como `league_home_avg_xg * home_attack_xg_strength * away_defense_xga_weakness`, donde `home_attack_xg_strength = home_team_avg_xg_for_at_home / league_home_avg_xg` y `away_defense_xga_weakness = away_team_avg_xg_against_away / league_home_avg_xg`
2. WHEN el Lambda_Calculator recibe estadísticas de temporada de ambos equipos y promedios de liga, THE Lambda_Calculator SHALL calcular `lambda_away_struct` como `league_away_avg_xg * away_attack_xg_strength * home_defense_xga_weakness`, donde `away_attack_xg_strength = away_team_avg_xg_for_away / league_away_avg_xg` y `home_defense_xga_weakness = home_team_avg_xg_against_home / league_away_avg_xg`
3. THE Lambda_Calculator SHALL aplicar clamp a los ratios de fortaleza/debilidad individuales entre 0.50 y 1.80 antes de multiplicarlos, para evitar que equipos con muestras extremas distorsionen los lambdas
4. WHEN algún valor de xG de temporada requerido es nulo, THE Lambda_Calculator SHALL retornar un error descriptivo indicando qué dato falta

### Requisito 2: Cálculo de Lambda Reciente (Capa 2)

**User Story:** Como sistema de predicción, quiero ajustar los lambdas con la forma reciente de los equipos basada en xG, para que las predicciones capturen tendencias de rendimiento a corto plazo.

#### Criterios de Aceptación

1. WHEN el Lambda_Calculator recibe forma reciente de ambos equipos, THE Lambda_Calculator SHALL calcular `lambda_home_recent` como `league_home_avg_xg * home_attack_recent * away_defense_recent`, donde `home_attack_recent = recent_home_xg_for / league_home_avg_xg` y `away_defense_recent = recent_away_xg_against / league_home_avg_xg`
2. WHEN el Lambda_Calculator recibe forma reciente de ambos equipos, THE Lambda_Calculator SHALL calcular `lambda_away_recent` como `league_away_avg_xg * away_attack_recent * home_defense_recent`, donde `away_attack_recent = recent_away_xg_for / league_away_avg_xg` y `home_defense_recent = recent_home_xg_against / league_away_avg_xg`
3. WHEN un equipo tiene menos de `recent_matches` partidos disponibles, THE Lambda_Calculator SHALL usar todos los partidos disponibles para el cálculo reciente

### Requisito 3: Mezcla Final de Lambdas (Capa 3)

**User Story:** Como sistema de predicción, quiero combinar los lambdas estructurales y recientes con pesos configurables, para obtener lambdas finales balanceados entre tendencia de temporada y forma actual.

#### Criterios de Aceptación

1. THE Lambda_Calculator SHALL calcular `lambda_home` como `season_weight * lambda_home_struct + recent_weight * lambda_home_recent`, con valores por defecto `season_weight = 0.70` y `recent_weight = 0.30`
2. THE Lambda_Calculator SHALL calcular `lambda_away` como `season_weight * lambda_away_struct + recent_weight * lambda_away_recent`, con los mismos pesos configurables
3. THE Lambda_Calculator SHALL validar que `season_weight + recent_weight = 1.0` al inicializarse
4. WHEN los pesos no suman 1.0, THE Lambda_Calculator SHALL lanzar un error de configuración

### Requisito 4: Smoothing para Muestras Pequeñas

**User Story:** Como sistema de predicción, quiero aplicar suavizado bayesiano cuando un equipo tiene pocas muestras, para evitar lambdas extremos por varianza estadística.

#### Criterios de Aceptación

1. WHEN un equipo tiene pocas muestras de temporada, THE Lambda_Calculator SHALL aplicar smoothing a cada estadística xG individual usando la fórmula `smoothed = (team_value * matches + league_avg * fallback_weight) / (matches + fallback_weight)` con `fallback_weight = 5` por defecto
2. THE Lambda_Calculator SHALL aplicar smoothing antes de calcular los ratios de fortaleza y debilidad en la Capa 1
3. WHEN un equipo tiene 0 partidos de temporada, THE Lambda_Calculator SHALL usar el promedio de liga como valor suavizado

### Requisito 5: Límites de Seguridad (Guardrails)

**User Story:** Como sistema de predicción, quiero aplicar límites a los lambdas finales, para evitar valores extremos que distorsionen las probabilidades Poisson.

#### Criterios de Aceptación

1. THE Lambda_Calculator SHALL aplicar un límite inferior de 0.20 y superior de 3.50 a `lambda_home`
2. THE Lambda_Calculator SHALL aplicar un límite inferior de 0.20 y superior de 3.00 a `lambda_away`
3. THE Lambda_Calculator SHALL aplicar los límites después de la mezcla final (Capa 3) y antes de retornar el resultado
4. WHEN un lambda excede los límites, THE Lambda_Calculator SHALL ajustar el valor al límite más cercano (clamping)

### Requisito 6: Configuración de Parámetros

**User Story:** Como desarrollador, quiero que todos los parámetros del cálculo de lambdas sean configurables, para poder ajustar el modelo sin modificar código.

#### Criterios de Aceptación

1. THE LambdaConfig SHALL contener los parámetros: `recent_matches` (default 5), `season_weight` (default 0.70), `recent_weight` (default 0.30), `fallback_weight` (default 5), `lambda_home_min` (default 0.20), `lambda_home_max` (default 3.50), `lambda_away_min` (default 0.20), `lambda_away_max` (default 3.00), `ratio_min` (default 0.50), `ratio_max` (default 1.80), `rho_dixon_coles` (default 0.0, reservado para corrección Dixon-Coles futura)
2. THE Lambda_Calculator SHALL aceptar un LambdaConfig en su constructor y usar sus valores en todos los cálculos
3. WHEN no se proporciona un LambdaConfig, THE Lambda_Calculator SHALL usar los valores por defecto
4. THE LambdaConfig SHALL incluir `rho_dixon_coles` como parámetro opcional (default 0.0) para permitir corrección de correlación entre goles en el futuro sin cambios de código

### Requisito 7: Restauración de Datos xG Reales y Separación de Columnas

**User Story:** Como sistema de predicción, quiero que las columnas `home_xg`/`away_xg` contengan exclusivamente xG real de API-Football y que las predicciones del modelo se guarden en columnas separadas, para no contaminar los datos históricos con outputs del modelo.

#### Contexto

Actualmente las columnas `home_xg`/`away_xg` de la tabla `matches` contienen predicciones del modelo (backfill script y workflow sobrescribieron los xG reales). Los valores tienen min=0.50 y max=3.50, que coinciden exactamente con los guardrails del `ExpectedGoalsCalculator`. Además, 916 partidos NS (futuros) tienen xG, lo cual confirma que son predicciones, no datos reales. De 7600 partidos FT, 6512 tienen xG (predicciones) y 1088 no tienen. Las competiciones UEFA tienen más huecos (Conference League: 313 sin xG de 741 FT).

#### Criterios de Aceptación

1. THE Database SHALL crear columnas `home_lambda` (FLOAT) y `away_lambda` (FLOAT) en la tabla `matches` para almacenar predicciones del modelo
2. THE System SHALL crear un script de re-sincronización que restaure `home_xg`/`away_xg` con xG real desde API-Football para todos los partidos FT, usando el endpoint `/fixtures?id={api_football_id}` y extrayendo `score.xg.home`/`score.xg.away`
3. THE Script de re-sincronización SHALL respetar el rate limit de API-Football (100 requests/minuto) y procesar partidos en lotes
4. WHEN API-Football no devuelve xG para un partido FT (algunas ligas/temporadas no tienen xG), THE Script SHALL dejar `home_xg`/`away_xg` como NULL para ese partido
5. THE Script SHALL reportar estadísticas: partidos actualizados, partidos sin xG disponible, errores
6. WHEN el workflow genera predicciones, THE workflow SHALL guardar lambdas SOLO en `home_lambda`/`away_lambda`, sin modificar `home_xg`/`away_xg`
7. THE System SHALL limpiar `home_xg`/`away_xg` de partidos NS (futuros) que actualmente contienen predicciones del modelo, dejándolos como NULL

### Requisito 8: Provisión de Datos xG desde Servicios

**User Story:** Como sistema de predicción, quiero que los servicios de estadísticas provean datos xG reales desde la base de datos, para que el Lambda_Calculator tenga inputs válidos.

#### Criterios de Aceptación

1. WHEN el TeamStatisticsService calcula estadísticas de temporada, THE TeamStatisticsService SHALL poblar los campos `avg_home_xg`, `avg_home_xga`, `avg_away_xg` y `avg_away_xga` con promedios reales de xG desde la columna `home_xg` y `away_xg` de la tabla matches
2. WHEN el TeamStatisticsService calcula forma reciente, THE TeamStatisticsService SHALL poblar los campos `last5_xg` y `last5_xga` con promedios reales de xG de los últimos N partidos
3. WHEN el LeagueStatisticsService calcula promedios de liga, THE LeagueStatisticsService SHALL poblar los campos `league_avg_home_xg` y `league_avg_away_xg` con promedios reales de xG de todos los partidos terminados de la liga
4. WHEN un partido no tiene datos de xG (columnas `home_xg`/`away_xg` nulas), THE TeamStatisticsService SHALL excluir ese partido del cálculo de promedios xG

### Requisito 9: Estructura de Datos de Forma Reciente con Split Local/Visita

**User Story:** Como sistema de predicción, quiero que la forma reciente distinga entre partidos de local y visita, para que los lambdas recientes reflejen el contexto correcto.

#### Criterios de Aceptación

1. THE TeamRecentForm SHALL incluir campos separados para xG de local (`last5_home_xg_for`, `last5_home_xga`) y xG de visita (`last5_away_xg_for`, `last5_away_xga`)
2. WHEN el TeamStatisticsService calcula forma reciente, THE TeamStatisticsService SHALL calcular promedios xG separados para los últimos N partidos jugados como local y los últimos N partidos jugados como visita
3. WHEN un equipo tiene menos de N partidos en un contexto (local o visita), THE TeamStatisticsService SHALL usar todos los partidos disponibles en ese contexto

### Requisito 10: Output Estructurado del Cálculo

**User Story:** Como sistema de predicción, quiero que el resultado del cálculo incluya los componentes intermedios, para facilitar debugging y análisis del modelo.

#### Criterios de Aceptación

1. THE Lambda_Calculator SHALL retornar un resultado que incluya: `lambda_home_struct`, `lambda_away_struct`, `lambda_home_recent`, `lambda_away_recent`, `lambda_home` (final) y `lambda_away` (final)
2. THE ExpectedGoalsResult SHALL incluir los campos `lambda_home_struct`, `lambda_away_struct`, `lambda_home_recent`, `lambda_away_recent` además de los lambdas finales
3. WHEN ocurre un error en el cálculo, THE Lambda_Calculator SHALL retornar un resultado con todos los campos lambda en nulo y un mensaje de error descriptivo

### Requisito 11: Integración con el Pipeline Existente

**User Story:** Como sistema de predicción, quiero que el nuevo cálculo de lambdas se integre con el pipeline existente, para que el workflow y CLI usen los nuevos lambdas sin romper la funcionalidad actual.

#### Criterios de Aceptación

1. THE ExpectedGoalsEngine SHALL usar el Lambda_Calculator en lugar de RatingCalculator y ExpectedGoalsCalculator para calcular lambdas
2. THE ExpectedGoalsEngine SHALL pasar los lambdas finales (`lambda_home`, `lambda_away`) como `expected_home_goals` y `expected_away_goals` en el ExpectedGoalsResult
3. THE Database SHALL agregar columnas `home_lambda` (FLOAT) y `away_lambda` (FLOAT) a la tabla `matches` para persistir las predicciones del modelo, manteniendo `home_xg` y `away_xg` intactas como datos reales de xG del partido
4. WHEN el workflow persiste resultados, THE workflow SHALL guardar `lambda_home` en la columna `home_lambda` y `lambda_away` en la columna `away_lambda`, sin sobrescribir las columnas `home_xg`/`away_xg` que contienen xG real
5. THE Lambda_Calculator SHALL eliminar el factor de home advantage explícito (1.10) ya que el split local/visita en xG captura implícitamente la ventaja de local
