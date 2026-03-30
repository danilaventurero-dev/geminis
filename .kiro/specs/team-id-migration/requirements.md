# Requirements Document: Team ID Migration

## Introduction

Este documento define los requisitos para migrar el sistema de identificación de equipos desde un modelo basado en nombres (strings) a un modelo basado en IDs únicos (UUIDs) usando una arquitectura de MAPPINGS. Actualmente, el sistema usa nombres de equipos para buscar partidos históricos, lo que causa problemas cuando los nombres son inconsistentes entre diferentes fuentes de datos (ej: "Torino" vs "Torino FC" vs "Torino 1906"). Esta migración usa el patrón de `ExternalIdMapper` existente, donde `team_external_mappings` es la fuente de verdad para equipos, sin necesidad de una tabla `teams` centralizada.

## Glossary

- **Internal_Team_ID**: UUID único generado internamente para identificar un equipo de manera consistente
- **Team_External_Mapping**: Registro que mapea un Internal_Team_ID a un ID externo de una fuente específica
- **Match**: Entidad que representa un partido entre dos equipos
- **ExternalIdMapper**: Servicio de dominio que gestiona mapeos entre IDs internos y externos
- **TeamStatisticsService**: Servicio que calcula estadísticas históricas de equipos
- **API_Football**: Fuente de datos externa autorizada para crear equipos
- **Database**: Sistema de persistencia PostgreSQL
- **Migration_Script**: Script que migra datos existentes al nuevo esquema

## Requirements

### Requirement 0: Arquitectura de Mappings vs Tabla Centralizada

**User Story:** Como arquitecto del sistema, quiero usar una arquitectura basada en mappings en lugar de una tabla `teams` centralizada, para que el sistema sea más escalable y consistente con el patrón existente de `ExternalIdMapper`.

#### Acceptance Criteria

1. THE System SHALL usar `team_external_mappings` como fuente de verdad para equipos (no crear tabla `teams` separada)
2. THE System SHALL generar Internal_Team_IDs (UUID) dinámicamente al crear mappings
3. THE System SHALL permitir que un mismo equipo tenga múltiples mappings a diferentes fuentes (API-Football, The Odds API, etc.)
4. THE System SHALL soportar temporadas en mappings para equipos que cambian de liga o nombre
5. THE System SHALL seguir el mismo patrón que `match_external_mappings` para consistencia arquitectónica

#### Ventajas de esta Arquitectura

- **Consistencia:** Mismo patrón que ExternalIdMapper existente (matches, leagues)
- **Escalabilidad:** Agregar nuevas fuentes no requiere cambios estructurales
- **Flexibilidad:** Soporta equipos con nombres diferentes en distintas fuentes
- **Temporadas:** Un equipo puede cambiar de liga/nombre entre temporadas
- **Sin duplicación:** El mapping ES la fuente de verdad, no una tabla separada
- **Simplicidad:** No necesita sincronizar dos tablas (teams + mappings)

### Requirement 1: Crear Tabla de Mappings de Equipos

**User Story:** Como desarrollador del sistema, quiero una tabla de mappings de equipos que sea la fuente de verdad, para que pueda referenciar equipos de manera consistente sin duplicar información.

#### Acceptance Criteria

1. THE Database SHALL crear una tabla `team_external_mappings` con columnas: internal_team_id (UUID), source (VARCHAR), external_id (VARCHAR), team_name (VARCHAR), team_name_normalized (VARCHAR), season (INTEGER), created_at (TIMESTAMP), updated_at (TIMESTAMP)
2. THE Database SHALL establecer PRIMARY KEY en (internal_team_id, source, season)
3. THE Database SHALL crear constraint UNIQUE en (source, external_id, season)
4. THE Database SHALL crear índice en `team_name_normalized` para búsquedas por nombre
5. THE Database SHALL crear índice en `internal_team_id` para búsquedas de mappings de un equipo

### Requirement 2: Agregar Columnas de Team ID a Matches

**User Story:** Como desarrollador del sistema, quiero que los partidos referencien equipos por Internal_Team_ID en lugar de por nombre, para que las búsquedas sean más rápidas y confiables.

#### Acceptance Criteria

1. THE Database SHALL agregar columna `home_team_id` (UUID) a la tabla `matches`
2. THE Database SHALL agregar columna `away_team_id` (UUID) a la tabla `matches`
3. THE Database SHALL mantener las columnas `home_team` y `away_team` existentes durante la migración
4. THE Database SHALL crear índice compuesto en (`home_team_id`, `away_team_id`) para búsquedas de partidos
5. THE Database SHALL crear índice en `home_team_id` para búsquedas de partidos locales
6. THE Database SHALL crear índice en `away_team_id` para búsquedas de partidos visitantes

### Requirement 3: Migrar Datos Existentes

**User Story:** Como administrador del sistema, quiero migrar los 8000+ partidos existentes al nuevo esquema, para que no pierda datos históricos.

#### Acceptance Criteria

1. THE Migration_Script SHALL extraer todos los nombres únicos de equipos de las columnas `home_team` y `away_team`
2. THE Migration_Script SHALL normalizar cada nombre usando la función `normalize_name` existente
3. THE Migration_Script SHALL generar un Internal_Team_ID (UUID) único para cada nombre único
4. THE Migration_Script SHALL crear registros en `team_external_mappings` con source='legacy', external_id=nombre_normalizado, team_name=nombre_original
5. THE Migration_Script SHALL actualizar `home_team_id` en `matches` usando el Internal_Team_ID correspondiente
6. THE Migration_Script SHALL actualizar `away_team_id` en `matches` usando el Internal_Team_ID correspondiente
7. WHEN la migración encuentra un nombre que no puede mapear, THE Migration_Script SHALL registrar un error y continuar con los demás registros
8. THE Migration_Script SHALL reportar estadísticas: total de mappings creados, partidos actualizados, errores encontrados

### Requirement 4: Usar Patrón ExternalIdMapper para Equipos

**User Story:** Como desarrollador del sistema, quiero mapear IDs de equipos entre fuentes externas y el sistema interno usando el mismo patrón que matches, para que pueda sincronizar datos de múltiples APIs sin duplicar equipos.

#### Acceptance Criteria

1. THE ExternalIdMapper SHALL soportar EntityType.TEAM en todos sus métodos existentes
2. WHEN se solicita mapeo de un equipo externo, THE ExternalIdMapper SHALL consultar la tabla `team_external_mappings`
3. WHEN se crea un mapeo de equipo, THE ExternalIdMapper SHALL generar un nuevo Internal_Team_ID si no existe
4. THE ExternalIdMapper SHALL prevenir duplicados usando la constraint UNIQUE(source, external_id, season)
5. THE ExternalIdMapper SHALL permitir múltiples mappings del mismo Internal_Team_ID a diferentes fuentes (un equipo puede tener ID en API-Football y The Odds API)

### Requirement 5: Actualizar TeamStatisticsService

**User Story:** Como desarrollador del sistema, quiero que TeamStatisticsService use Internal_Team_IDs en lugar de nombres, para que las búsquedas sean más rápidas y no fallen por inconsistencias de nombres.

#### Acceptance Criteria

1. THE TeamStatisticsService SHALL aceptar `internal_team_id` (UUID) en lugar de `team_name` (string) en el método `get_season_statistics`
2. THE TeamStatisticsService SHALL aceptar `internal_team_id` (UUID) en lugar de `team_name` (string) en el método `get_recent_form`
3. WHEN se consultan partidos históricos, THE TeamStatisticsService SHALL usar `home_team_id` y `away_team_id` en lugar de `home_team_normalized` y `away_team_normalized`
4. THE TeamStatisticsService SHALL eliminar la lógica de búsqueda en `team_mapping` (ya no necesaria)
5. THE TeamStatisticsService SHALL mantener compatibilidad temporal con nombres usando un método deprecado `get_season_statistics_by_name` que busca en `team_external_mappings`

### Requirement 6: Actualizar Sincronización de API-Football

**User Story:** Como desarrollador del sistema, quiero que la sincronización de API-Football cree mappings de equipos antes de crear partidos, para que todos los partidos tengan referencias válidas a Internal_Team_IDs.

#### Acceptance Criteria

1. WHEN se sincroniza un fixture de API-Football, THE Sync_Service SHALL verificar si los equipos existen usando ExternalIdMapper con source='api_football' y external_id del fixture
2. IF un equipo no existe, THE Sync_Service SHALL generar un nuevo Internal_Team_ID (UUID)
3. THE Sync_Service SHALL crear mappings en `team_external_mappings` con: internal_team_id, source='api_football', external_id, team_name (exacto de API), team_name_normalized, season
4. THE Sync_Service SHALL usar los Internal_Team_IDs al crear o actualizar el partido en `matches`
5. WHEN se crea un mapping, THE Sync_Service SHALL normalizar el nombre usando `normalize_name` y guardarlo en `team_name_normalized`

### Requirement 7: Mantener Compatibilidad Durante Migración

**User Story:** Como administrador del sistema, quiero que el sistema funcione durante la migración, para que pueda hacer rollback si algo falla.

#### Acceptance Criteria

1. THE Database SHALL mantener las columnas `home_team` y `away_team` como NOT NULL durante la fase de migración
2. THE Database SHALL permitir que `home_team_id` y `away_team_id` sean NULL temporalmente
3. WHEN un servicio consulta partidos, THE Service SHALL intentar usar Internal_Team_IDs primero y caer back a nombres si los IDs son NULL
4. THE Migration_Script SHALL actualizar ambos sistemas (nombres e IDs) para mantener consistencia
5. WHERE la migración está completa, THE Database SHALL hacer `home_team_id` y `away_team_id` NOT NULL

### Requirement 8: Validar Integridad de Datos

**User Story:** Como administrador del sistema, quiero validar que la migración fue exitosa, para que pueda confiar en los datos migrados.

#### Acceptance Criteria

1. THE Validation_Script SHALL verificar que todos los partidos tienen `home_team_id` y `away_team_id` no nulos
2. THE Validation_Script SHALL verificar que todos los Internal_Team_IDs en `matches` existen en `team_external_mappings`
3. THE Validation_Script SHALL verificar que no hay mappings duplicados (misma combinación de source, external_id, season)
4. THE Validation_Script SHALL comparar conteos: número de equipos únicos en nombres vs número de Internal_Team_IDs únicos en mappings
5. WHEN encuentra inconsistencias, THE Validation_Script SHALL reportar detalles específicos (IDs, nombres afectados)

### Requirement 9: Actualizar Queries Legacy

**User Story:** Como desarrollador del sistema, quiero actualizar todos los scripts que usan nombres de equipos, para que el sistema sea consistente.

#### Acceptance Criteria

1. THE Migration_Task SHALL identificar todos los archivos Python que usan `home_team` o `away_team` en queries
2. THE Migration_Task SHALL actualizar queries en `workflow_con_odds_automaticas.py` para usar IDs
3. THE Migration_Task SHALL actualizar queries en `auto_update_system.py` para usar IDs
4. THE Migration_Task SHALL actualizar queries en scripts de `scripts/` que aún se usan
5. THE Migration_Task SHALL marcar scripts deprecados en `scripts/deprecated/` sin modificarlos

### Requirement 10: Documentar Cambios

**User Story:** Como desarrollador del sistema, quiero documentación clara de los cambios, para que pueda entender y mantener el nuevo sistema.

#### Acceptance Criteria

1. THE Documentation SHALL explicar la arquitectura de mappings usando `team_external_mappings` como fuente de verdad
2. THE Documentation SHALL proporcionar ejemplos de cómo buscar equipos por Internal_Team_ID
3. THE Documentation SHALL proporcionar ejemplos de cómo crear mapeos de equipos externos usando ExternalIdMapper
4. THE Documentation SHALL documentar el proceso de rollback si la migración falla
5. THE Documentation SHALL actualizar las reglas en `.kiro/steering/data-sync-rules.md` para reflejar el uso de Internal_Team_IDs y el patrón de mappings

