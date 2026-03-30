# Soporte de Contextos Competitivos en el Modelo de Apuestas

## Objetivo
Permitir que el sistema de prediccion y seleccion de apuestas soporte cualquier tipo de partido de futbol (clubes o selecciones) sin requerir cambios especificos por competicion, mediante la incorporacion de contexto competitivo como dimension principal del analisis.

## Problema
El sistema actual:
- Esta optimizado para partidos de clubes con datos estables de temporada
- No distingue explicitamente el contexto del partido
- Asume homogeneidad en calidad de datos, estabilidad de equipos y relevancia competitiva
- Genera perdida de precision en selecciones nacionales, sobreestimacion de probabilidades (edge falso) y necesidad de parches por competicion

## Alcance
El sistema debe analizar correctamente partidos de:
- Clubes (ligas, copas)
- Selecciones nacionales (amistosos, eliminatorias, torneos oficiales)

Sin introducir logica especifica por nombre de torneo.

## Datos disponibles de API-Football
- `league.type`: "League" o "Cup"
- `league.country`: "World" para internacionales, nombre del pais para domesticas
- `league.id`: Identificador unico de la competicion
- `league.name`: Nombre de la competicion

### Mapeo de contexto derivable
| API type | API country | Contexto derivado | Tipo equipo | Importancia |
|----------|-------------|-------------------|-------------|-------------|
| League   | != World    | league_domestic    | club        | high        |
| Cup      | != World    | cup_domestic       | club        | high        |
| Cup      | World       | (ver nombre)       | varies      | varies      |

Para `Cup + World`, se clasifica por `league.id`:
- Champions League (2), Europa League (3), Conference League (848) -> cup_international, club, high
- World Cup (1), Copa America (9), Euro Championship -> tournament_official, national_team, high
- WC Qualifiers (32, 34, etc.) -> qualifier, national_team, medium
- Nations League (5) -> qualifier, national_team, medium
- Friendlies (10) -> friendly, national_team, low
- Club World Cup (15) -> cup_international, club, medium

## Requisitos funcionales

### RF-1: Modelo de contexto del partido
El sistema debe identificar y almacenar atributos de contexto para cada liga/competicion:
- `team_type`: club | national_team
- `competition_type`: league | cup_domestic | cup_international | qualifier | tournament_official | friendly
- `importance`: high | medium | low

Estos atributos se derivan de los datos de API-Football y se persisten en la tabla `leagues`.

### RF-2: Configuracion de contexto competitivo
Crear `CompetitiveContextConfig` (dataclass configurable, no hardcode) que defina por `competition_type`:
- `min_historical_matches`: minimo de partidos historicos para calcular xG (default 20 para liga, 8 para selecciones)
- `recent_matches_window`: ventana de forma reciente (5 para clubes, 3 para selecciones)
- `min_edge_threshold`: edge minimo para seleccionar pick (0.08 para liga, 0.12 para qualifier, 0.15 para friendly)
- `confidence_penalty`: factor multiplicativo sobre la probabilidad del modelo (1.0 para liga, 0.95 para qualifier, 0.85 para friendly)
- `include_in_predictions`: bool (False para friendly por defecto)
- `sample_filter`: que tipos de partidos incluir en la muestra historica (ej: para selecciones, excluir amistosos de la muestra)

### RF-3: Adaptacion de la muestra estadistica
`TeamStatisticsService` y `LeagueStatisticsService` deben:
- Recibir el contexto competitivo como parametro
- Ajustar la ventana de partidos recientes segun `recent_matches_window`
- Filtrar partidos historicos segun `sample_filter` (ej: excluir amistosos al calcular xG de selecciones en eliminatorias)
- Considerar que selecciones tienen menos partidos por temporada

### RF-4: Evaluacion diferenciada del riesgo
El workflow de seleccion de picks debe:
- Aplicar `min_edge_threshold` segun contexto
- Aplicar `confidence_penalty` sobre la probabilidad calibrada
- Excluir contextos con `include_in_predictions=False`
- Mostrar el contexto en la salida del pick (ej: "[qualifier] Chile vs Argentina")

### RF-5: Separacion de metricas por contexto
El sistema de performance debe permitir filtrar y agrupar por:
- `team_type` (club vs national_team)
- `competition_type`
- `importance`
Metricas: ROI, hit rate, Brier score, CLV

### RF-6: Compatibilidad con modelo actual
- El modelo matematico base (Poisson + xG + LambdaCalculator) NO se modifica
- Las adaptaciones ocurren en: construccion de inputs, interpretacion de outputs, seleccion de picks
- LambdaConfig V2.0.0 permanece FROZEN
- Los cambios no deben afectar negativamente el rendimiento actual en partidos de clubes

## Requisitos no funcionales

### RNF-1: Escalabilidad
Nuevas competiciones se soportan sin cambios de codigo, solo agregando su `league.id` al mapeo de contexto o dejando que se clasifique automaticamente por `type` + `country`.

### RNF-2: Configurabilidad
Todas las reglas via `CompetitiveContextConfig`, no hardcode. Archivo JSON o dataclass con defaults sensatos.

### RNF-3: Trazabilidad
Cada pick debe incluir en su output y en DB:
- `competition_type`
- `team_type`
- `importance`
- Si se aplico penalty o ajuste, indicarlo

### RNF-4: Aislamiento de impacto
Para competiciones tipo `league_domestic` (el caso actual), el comportamiento debe ser identico al actual. Zero regression.

## Restricciones
- No introducir logica `if "World Cup"...` — usar el modelo de contexto
- No duplicar el modelo para cada tipo de torneo
- No degradar el pipeline actual de clubes
- Respetar arquitectura hexagonal (contexto es domain, clasificacion es domain service)

## Criterios de exito
- Puede procesar partidos de selecciones sin errores ni ajustes manuales
- No requiere cambios adicionales al agregar nuevas competiciones
- Mantiene o mejora calibracion (Brier score) y ROI por contexto
- Reduce generacion de picks de bajo valor en contextos de alta incertidumbre
