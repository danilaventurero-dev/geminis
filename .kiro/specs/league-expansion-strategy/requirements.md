# Documento de Requisitos — Estrategia de Expansión de Ligas (v2 — Exploración Permisiva)

## Introducción

El sistema de value betting genera picks de un conjunto limitado de ligas. API-Football ofrece cientos de competiciones adicionales que no están siendo aprovechadas. Esta feature define un proceso para maximizar el volumen diario de picks explorando la mayor cantidad posible de ligas.

La filosofía cambia de "filtrar primero, luego evaluar" a "dejar entrar todo, luego aprender de los datos". La entrada al sandbox es permisiva: solo se excluyen datos obviamente inválidos. La evaluación ocurre después de generar picks, no antes. Todas las decisiones de promoción o descarte son manuales — el sistema provee datos, el analista decide.

El objetivo es descubrir dónde existe señal estadística real mediante volumen de exploración, no mediante filtros estrictos de calidad inicial.

## Glosario

- **Sistema_Exploracion_Ligas**: Módulo del dominio responsable de descubrir, incorporar y observar ligas candidatas
- **Liga_Candidata**: Competición disponible en API-Football que no está actualmente en el sistema
- **Liga_Sandbox**: Competición incorporada al sistema en fase de exploración que genera picks simulados (paper trading) sin afectar el bankroll real
- **Scorecard_Liga**: Reporte cuantitativo que resume métricas observadas de una liga en sandbox, incluyendo disponibilidad de odds y volumen de picks
- **Pipeline_D**: Pipeline de producción congelado (Poisson → Calibración → Edge → Context Filter → Pick)
- **Cobertura_Odds_Observada**: Proporción de partidos de una liga para los cuales se encontraron odds de mercado durante la generación de picks (métrica post-hoc, no criterio de entrada)

## Requisitos

### Requisito 1: Descubrimiento de Ligas Candidatas

**Historia de Usuario:** Como analista de rendimiento, quiero descubrir ligas disponibles en API-Football que no están en mi sistema, para identificar oportunidades de expansión rápidamente.

#### Criterios de Aceptación

1. WHEN el analista ejecuta el comando de descubrimiento, THE Sistema_Exploracion_Ligas SHALL listar todas las ligas disponibles en API-Football que no existen en la base de datos del sistema, agrupadas por país y tipo de competición
2. THE Sistema_Exploracion_Ligas SHALL mostrar para cada Liga_Candidata: el ID externo, nombre, país, tipo (League/Cup), temporada activa, cantidad de fixtures totales y cantidad de fixtures finalizados (FT)
3. THE Sistema_Exploracion_Ligas SHALL excluir automáticamente competiciones de tipo "friendly" del listado de candidatas
4. THE Sistema_Exploracion_Ligas SHALL excluir ligas que tengan cero fixtures finalizados en la temporada actual
5. THE Sistema_Exploracion_Ligas SHALL reutilizar la lógica existente de discover_tomorrow para obtener fixtures, realizando como máximo 1 llamada a API-Football por ejecución de descubrimiento
6. THE Sistema_Exploracion_Ligas SHALL utilizar endpoints bulk de API-Football (fixtures por liga+temporada) en lugar de consultas individuales por partido

### Requisito 2: Incorporación Permisiva al Sandbox

**Historia de Usuario:** Como analista de rendimiento, quiero incorporar ligas al sandbox con criterios mínimos de exclusión, para maximizar el volumen de exploración y descubrir señal en la mayor cantidad de competiciones posible.

#### Criterios de Aceptación

1. WHEN el analista solicita activar una Liga_Candidata en sandbox, THE Sistema_Exploracion_Ligas SHALL permitir la activación si la liga tiene al menos 1 fixture finalizado (FT) en la temporada y no es de tipo "friendly"
2. THE Sistema_Exploracion_Ligas SHALL sincronizar la liga sandbox usando el flujo existente de sync_new_competition (liga, fixtures, team mappings, external mappings)
3. THE Sistema_Exploracion_Ligas SHALL permitir hasta 20 ligas en estado Liga_Sandbox simultáneamente
4. WHILE una liga está en estado Liga_Sandbox, THE Sistema_Exploracion_Ligas SHALL generar picks usando el Pipeline_D sin incluir los picks en el reporte de producción
5. WHILE una liga está en estado Liga_Sandbox, THE Sistema_Exploracion_Ligas SHALL registrar cada pick generado con: fecha, mercado, odd, probabilidad del modelo, edge, y resultado real cuando esté disponible
6. WHEN una Liga_Sandbox no genera picks durante 30 días consecutivos, THE Sistema_Exploracion_Ligas SHALL marcar la liga con una advertencia de inactividad en el scorecard

### Requisito 3: Scorecard de Observación y Aprendizaje

**Historia de Usuario:** Como analista de rendimiento, quiero ver métricas detalladas por cada liga en sandbox incluyendo volumen de picks y disponibilidad real de odds, para decidir manualmente dónde existe señal y dónde no vale la pena seguir.

#### Criterios de Aceptación

1. WHEN el analista solicita el scorecard de una Liga_Sandbox, THE Sistema_Exploracion_Ligas SHALL generar un Scorecard_Liga con: cantidad de picks generados, picks resueltos, hit rate, ROI, Brier Score, y Cobertura_Odds_Observada
2. THE Sistema_Exploracion_Ligas SHALL calcular la Cobertura_Odds_Observada como la proporción de partidos de la liga para los cuales se encontraron odds disponibles durante la generación de picks
3. THE Sistema_Exploracion_Ligas SHALL calcular el Brier Score comparando la probabilidad del modelo contra el resultado real para cada pick resuelto
4. WHEN una Liga_Sandbox tiene menos de 15 picks resueltos, THE Sistema_Exploracion_Ligas SHALL mostrar las métricas con una advertencia de muestra insuficiente para conclusiones
5. WHEN el analista solicita un resumen general, THE Sistema_Exploracion_Ligas SHALL listar todas las ligas en sandbox con sus métricas actuales ordenadas por cantidad de picks generados descendente
6. THE Sistema_Exploracion_Ligas SHALL registrar en el Scorecard_Liga la fecha de generación y la versión del Pipeline_D utilizada
7. THE Sistema_Exploracion_Ligas SHALL presentar todas las métricas del scorecard como informativas para revisión manual del analista, sin aplicar umbrales automáticos de rechazo o promoción
