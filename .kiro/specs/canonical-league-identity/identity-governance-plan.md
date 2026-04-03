# Plan de Gobernanza de Identidad — Sistema de Value Betting

## Autor: Data Platform Architect
## Fecha: 2026-04-02

---

## 1. Evaluación del Estado Actual

### 1.1 Esquema de Identidad Actual

**Tabla `leagues`:**
- `id` UUID PK, `external_id` INT, `name` VARCHAR, `country` VARCHAR, `season` INT
- `league_type`, `team_type`, `competition_type`, `importance` (contexto competitivo)
- `is_sandbox` BOOLEAN (nuevo, de league-expansion-strategy)
- Constraint: `UNIQUE(external_id, season)` — una fila por liga-temporada

**Tabla `matches`:**
- `id` UUID PK, `external_id` INT, `league_id` FK→leagues, `league_name` VARCHAR (denormalizado)
- `home_team` VARCHAR, `away_team` VARCHAR (nombres del proveedor)
- `home_team_id` UUID, `away_team_id` UUID (resueltos via team_external_mappings)
- `home_team_normalized`, `away_team_normalized` (nombres normalizados)
- No hay tabla `teams` — los equipos solo existen como mappings y columnas en matches

**Tabla `team_external_mappings`:**
- `internal_team_id` UUID, `source` VARCHAR, `external_id` VARCHAR, `team_name` VARCHAR
- `team_name_normalized` VARCHAR, `season` INT
- Un equipo puede tener múltiples filas (una por temporada)
- No hay entidad canónica de equipo — el `internal_team_id` es el identificador, pero puede fragmentarse entre temporadas

**Tabla `match_external_mappings`:**
- `internal_match_id` UUID FK→matches, `source` VARCHAR, `external_id` INT
- Constraint: `UNIQUE(source, external_id)`

**Tabla `league_external_mappings`:**
- `internal_league_id` UUID FK→leagues, `source` VARCHAR, `external_id` INT

**Tabla `league_mapping` (legacy):**
- `league_id` UUID, `canonical_league_name` VARCHAR, `season` INT, `source` VARCHAR
- Usada por `LeagueStatisticsService` para agrupar ligas cross-season
- Solución informal, parcial, no integrada con el flujo de sync

**Tabla `value_picks`:**
- Referencia `match_id` UUID, `competition` VARCHAR (nombre de liga denormalizado)

**Tabla `sandbox_picks`:**
- Referencia `match_id` UUID, `league_id` UUID (sin league_name denormalizado)

### 1.2 Flujo de Creación de Entidades

```
sync_new_competition.py:
  1. Consulta API-Football /leagues → obtiene nombre, tipo, país
  2. INSERT INTO leagues (name = nombre del proveedor, external_id, season)
  3. INSERT INTO league_external_mappings
  4. Para cada fixture:
     a. Resuelve team_id via team_external_mappings (por external_id + season)
     b. Si no existe → genera UUID nuevo + INSERT mapping
     c. INSERT INTO matches (league_name = nombre del proveedor)
     d. INSERT INTO match_external_mappings

sync_calendars.py:
  1. Dict hardcodeado con {nombre: {id, season}} — 18 ligas
  2. Para cada liga: GET /fixtures?league=X&season=Y
  3. Crea/actualiza matches con league_name = nombre del dict hardcodeado
  ⚠️ El nombre en el dict puede diferir del nombre en API-Football
```

### 1.3 Problemas Concretos Identificados

| # | Problema | Ejemplo | Impacto |
|---|----------|---------|---------|
| 1 | **League name drift** | Chile: `'Primera División'` (histórico) vs `'Primera División Chile'` (sync_calendars) | Workflow no conecta históricos con fixtures nuevos |
| 2 | **Season drift** | Chile/Colombia en season 2025 cuando API-Football ya usa 2026 | sync_calendars no trae fixtures |
| 3 | **Hardcoded season config** | `sync_calendars.py` tiene dict con seasons que se desactualizan | Requiere editar código Python para cada cambio de temporada |
| 4 | **Hardcoded league list** | `sync_calendars.py` solo tenía 9 de 21 ligas de producción | Ligas de producción sin fixtures sincronizados |
| 5 | **Team ID fragmentation** | `team_external_mappings` tiene season column → mismo equipo puede tener UUIDs diferentes por temporada | xG calculation puede no encontrar históricos |
| 6 | **league_name como join key** | `MatchRetriever` filtra por `league_name IN (...)`, workflow agrupa por `league_name` | Cualquier cambio de nombre rompe el pipeline |
| 7 | **league_mapping parcial** | `LeagueStatisticsService` usa `league_mapping` para cross-season, pero no todas las ligas tienen entrada | Promedios de liga incorrectos para ligas sin mapping |
| 8 | **No hay detección de drift** | No existe mecanismo para detectar cuándo un proveedor cambia un nombre o temporada | Los problemas se descubren cuando el pipeline falla |
| 9 | **Sandbox leagues sin canonical identity** | Las 12 ligas sandbox se crearon sin `league_mapping` entries | No podrán calcular promedios de liga correctamente |

---

## 2. Gap Analysis del Requirements Actual

### 2.1 Lo que cubre bien

| Requisito | Cobertura | Nota |
|-----------|-----------|------|
| R1: Canonical League Entity | ✅ Buena | Slug, display_name, season_type — correcto |
| R2: League Source Mapping | ✅ Buena | Reemplaza el hardcoded dict de sync_calendars |
| R3: League Alias Handling | ✅ Buena | Resuelve el caso Chile |
| R5: Season Drift Prevention | ✅ Buena | current_season en canonical league |
| R6: Provider Naming Drift | ✅ Buena | Detección automática de cambios de nombre |
| R8: Architecture Compliance | ✅ Buena | Hexagonal, domain models puros |

### 2.2 Lo que falta o es incompleto

| Gap | Descripción | Severidad |
|-----|-------------|-----------|
| **No hay Canonical Team Identity** | El requirements solo cubre ligas. Los equipos tienen el mismo problema de fragmentación por temporada y naming drift | CRÍTICA |
| **No hay Match-Level Integrity** | No define cómo validar que matches tienen league_id correcto, team_ids correctos, y no son huérfanos | ALTA |
| **No hay Legacy Detection** | R4 cubre migración pero no detección continua de registros legacy o rotos | ALTA |
| **No hay Reconciliation continua** | R6 detecta naming drift pero no hay reconciliación periódica DB↔API | MEDIA |
| **No hay Health Checks** | No hay CLI de auditoría ni métricas de salud de identidad | MEDIA |
| **R4 asume migración limpia** | No contempla registros que no se pueden resolver automáticamente | MEDIA |
| **R7 es superficial** | Lista archivos a migrar pero no define la estrategia de transición (dual-mode) | MEDIA |
| **Sandbox leagues no mencionadas** | Las ligas sandbox necesitan canonical identity para scorecard y promedios | BAJA |

---

## 3. Los Seis Pilares de Gobernanza de Identidad

### Pilar 1: Canonical League Identity

**Estado:** Bien cubierto por requirements existente (R1-R3, R5-R6).

**Gaps a agregar:**

1. **Sandbox leagues** deben tener canonical identity desde el momento de activación. `SandboxSyncUseCase.activate_league()` debe crear/vincular canonical league.
2. **Season rollover automático**: Cuando API-Football cambia `current: true` a una nueva temporada, el sistema debe detectarlo y actualizar `current_season` sin editar código.
3. **sync_calendars.py debe ser data-driven**: En lugar de un dict hardcodeado, debe leer las ligas activas (producción + sandbox) de la DB con su `current_season`.

**Modelo propuesto (ya en requirements):**
```
canonical_leagues:
  id UUID PK
  slug VARCHAR UNIQUE  -- "chile-primera-division"
  display_name VARCHAR -- "Primera División Chile"
  country VARCHAR
  season_type ENUM('calendar', 'cross_year')
  current_season INT
  competition_type VARCHAR  -- "league", "cup_domestic", etc.
  team_type VARCHAR         -- "club", "national_team"
  importance VARCHAR        -- "high", "medium", "low"
  is_active BOOLEAN DEFAULT true
  created_at, updated_at

league_source_mappings:
  id UUID PK
  canonical_league_id FK→canonical_leagues
  source VARCHAR            -- "api_football"
  external_id INT
  season INT
  provider_league_name VARCHAR  -- nombre exacto del proveedor
  UNIQUE(source, external_id, season)

league_aliases:
  id UUID PK
  canonical_league_id FK→canonical_leagues
  alias_name VARCHAR
  source VARCHAR  -- "api_football", "manual", "migration"
  UNIQUE(alias_name)
```

### Pilar 2: Canonical Team Identity

**Estado:** NO cubierto por requirements. Es el gap más crítico.

**Problema actual:**
- No existe tabla `teams`. Los equipos son solo filas en `team_external_mappings`.
- `internal_team_id` es un UUID generado al vuelo durante sync. Si el mismo equipo aparece en otra temporada con un external_id diferente (o el mismo pero season diferente), puede obtener un UUID nuevo.
- `matches.home_team_id` y `matches.away_team_id` apuntan a estos UUIDs fragmentados.
- El workflow resuelve team_ids por nombre normalizado como fallback (PASO 0D), lo cual es frágil.

**Ejemplo concreto:**
- Temporada 2025: "Colo-Colo" → `internal_team_id = aaa-111`, season=2025
- Temporada 2026: "Colo-Colo" → `internal_team_id = bbb-222`, season=2026
- Matches de 2025 tienen `home_team_id = aaa-111`
- Matches de 2026 tienen `home_team_id = bbb-222`
- xG calculation busca históricos por team_id → no encuentra los de la otra temporada

**Modelo propuesto:**
```
canonical_teams:
  id UUID PK
  slug VARCHAR UNIQUE       -- "colo-colo-chile"
  display_name VARCHAR      -- "Colo-Colo"
  country VARCHAR
  is_active BOOLEAN DEFAULT true
  created_at, updated_at

team_source_mappings:
  id UUID PK
  canonical_team_id FK→canonical_teams
  source VARCHAR            -- "api_football"
  external_id VARCHAR       -- API-Football team ID
  season INT
  provider_team_name VARCHAR  -- nombre exacto del proveedor
  UNIQUE(source, external_id, season)

team_aliases:
  id UUID PK
  canonical_team_id FK→canonical_teams
  alias_name VARCHAR
  alias_name_normalized VARCHAR
  source VARCHAR
  UNIQUE(alias_name_normalized)
```

**Estrategia de resolución:**
1. Sync recibe fixture con `teams.home.id = 1234, teams.home.name = "Colo-Colo"`
2. Busca en `team_source_mappings` por `(api_football, 1234, season)`
3. Si existe → usa `canonical_team_id`
4. Si no existe pero hay mapping para `(api_football, 1234)` en otra temporada → mismo `canonical_team_id`, crear nuevo mapping para esta temporada
5. Si no existe en absoluto → crear `canonical_team` + mapping
6. `matches.home_team_id` apunta a `canonical_teams.id` (estable cross-season)

**Impacto:** Esto elimina la fragmentación de team_ids entre temporadas y hace que xG calculation funcione correctamente sin el hack de PASO 0D.

### Pilar 3: Match-Level Identity Integrity

**Estado:** Parcialmente cubierto por `MatchDeduplicationService` y `match_external_mappings`.

**Problemas actuales:**
1. `matches.league_name` es denormalizado y puede divergir del nombre real de la liga
2. `matches.home_team` / `away_team` son strings del proveedor, no del canonical
3. Matches pueden quedar con `league_id` apuntando a una liga de temporada vieja
4. No hay validación post-sync de integridad referencial

**Reglas de integridad propuestas:**

```
INVARIANTES:
1. Todo match DEBE tener un match_external_mapping con source='api_football'
2. match.league_id DEBE apuntar a una league que tenga league_source_mapping para la misma temporada
3. match.home_team_id y away_team_id DEBEN apuntar a canonical_teams (no a UUIDs huérfanos)
4. match.league_name DEBE coincidir con canonical_league.display_name (o ser un alias conocido)
5. No deben existir matches con status='NS' y fecha < NOW() - 7 días (fantasmas no limpiados)
```

**Acción propuesta:**
- Agregar `canonical_league_id` FK a `matches` (nullable durante migración, NOT NULL después)
- Reemplazar `league_name` filtering por `canonical_league_id` filtering en workflow
- Agregar constraint check que `home_team_id IS NOT NULL AND away_team_id IS NOT NULL` para matches nuevos

### Pilar 4: Detección de Registros Legacy

**Estado:** NO cubierto.

**Queries de detección propuestas:**

```sql
-- 1. Ligas sin canonical league
SELECT l.* FROM leagues l
LEFT JOIN league_source_mappings lsm ON lsm.external_id = l.external_id
WHERE lsm.id IS NULL;

-- 2. Matches sin match_external_mapping
SELECT m.id, m.home_team, m.away_team, m.league_name
FROM matches m
LEFT JOIN match_external_mappings mem ON mem.internal_match_id = m.id
WHERE mem.id IS NULL;

-- 3. Matches con league_name que no coincide con canonical
SELECT m.id, m.league_name, cl.display_name
FROM matches m
JOIN leagues l ON m.league_id = l.id
JOIN canonical_leagues cl ON cl.id = l.canonical_league_id
WHERE m.league_name != cl.display_name
AND m.league_name NOT IN (SELECT alias_name FROM league_aliases WHERE canonical_league_id = cl.id);

-- 4. Team IDs huérfanos (no apuntan a canonical_team)
SELECT DISTINCT m.home_team_id FROM matches m
LEFT JOIN canonical_teams ct ON ct.id = m.home_team_id
WHERE m.home_team_id IS NOT NULL AND ct.id IS NULL;

-- 5. Equipos con múltiples canonical_team_ids (fragmentación)
SELECT tem.team_name_normalized, COUNT(DISTINCT tem.internal_team_id) as ids
FROM team_external_mappings tem
GROUP BY tem.team_name_normalized
HAVING COUNT(DISTINCT tem.internal_team_id) > 1;

-- 6. Ligas con season desactualizada vs API-Football
-- (requiere llamada a API, se ejecuta en reconciliation)

-- 7. Matches NS con fecha pasada (fantasmas)
SELECT COUNT(*) FROM matches WHERE status = 'NS' AND fecha < NOW() - INTERVAL '7 days';
```

### Pilar 5: Reconciliación Continua

**Estado:** NO cubierto.

**Procesos propuestos:**

**5.1 Season Rollover Check (semanal)**
```
Para cada canonical_league activa:
  1. Consultar API-Football /leagues?id=X
  2. Encontrar season con current=true
  3. Si difiere de canonical_league.current_season:
     a. Log warning
     b. Crear nuevo league_source_mapping para la nueva temporada
     c. Actualizar canonical_league.current_season
     d. Notificar al operador
```

**5.2 Provider Name Drift Check (en cada sync)**
```
Para cada fixture sincronizado:
  1. Comparar league.name del fixture con provider_league_name en league_source_mapping
  2. Si difiere:
     a. Actualizar provider_league_name
     b. Crear league_alias con el nombre viejo
     c. Log el cambio
  3. Comparar team.name con provider_team_name en team_source_mapping
  4. Si difiere: mismo proceso
```

**5.3 Integrity Reconciliation (diaria, post-sync)**
```
Ejecutar las queries de Pilar 4.
Si hay anomalías:
  - Log structured con detalles
  - Intentar auto-fix para casos conocidos (ej: league_name mismatch → actualizar)
  - Reportar casos no resolubles
```

### Pilar 6: Health Checks / Audit Reporting

**Estado:** NO cubierto.

**CLI propuesto:** `py cli.py audit --identity`

**Métricas a reportar:**

```
=== IDENTITY HEALTH REPORT ===

LEAGUES:
  Total canonical leagues: 33
  With source mapping: 33/33 ✅
  Season current: 31/33 ⚠️ (2 desactualizadas)
  Sandbox leagues: 12 (all mapped ✅)

TEAMS:
  Total canonical teams: 487
  With source mapping: 485/487 ⚠️ (2 huérfanos)
  Cross-season continuity: 480/487 ✅
  Fragmented IDs: 7 ⚠️

MATCHES:
  Total matches: 15,234
  With external mapping: 15,230/15,234 ⚠️ (4 sin mapping)
  With valid league_id: 15,234/15,234 ✅
  With valid team_ids: 15,200/15,234 ⚠️ (34 sin team_id)
  Ghost matches (NS + fecha pasada): 0 ✅
  League name mismatches: 0 ✅

ALIASES:
  League aliases: 45
  Team aliases: 123
  Unresolved names: 0 ✅

SEASON STATUS:
  Leagues needing season update: 2
    - Copa Libertadores: DB=2023, API=2026
    - Copa Sudamericana: DB=2025, API=2026
```

**Umbrales de alerta:**
- Matches sin mapping > 0 → WARNING
- Teams fragmentados > 10 → WARNING
- Seasons desactualizadas > 0 → WARNING
- Ghost matches > 5 → ERROR
- League name mismatches > 0 → ERROR

---

## 4. Roadmap de Implementación

### Fase 1: Canonical League Identity + Season Automation (ALTA PRIORIDAD)
**Duración estimada:** 1-2 semanas
**Impacto:** Elimina season drift y league name drift

1. Crear tablas `canonical_leagues`, `league_source_mappings`, `league_aliases`
2. Migrar datos de `leagues` + `league_mapping` → canonical model
3. Agregar `canonical_league_id` a `matches` (nullable) y backfill
4. Hacer `sync_calendars.py` data-driven (leer ligas activas de DB)
5. Reemplazar `CALENDAR_LEAGUES` set por `canonical_league.season_type`
6. Reemplazar `league_name` filtering en workflow por `canonical_league_id`
7. Tests de propiedad para resolución de ligas

**Dependencias:** Ninguna
**Riesgo:** Bajo — es aditivo, no rompe nada existente

### Fase 2: Canonical Team Identity (ALTA PRIORIDAD)
**Duración estimada:** 1-2 semanas
**Impacto:** Elimina fragmentación de team_ids entre temporadas

1. Crear tablas `canonical_teams`, `team_source_mappings`, `team_aliases`
2. Migrar datos de `team_external_mappings` → canonical model (agrupar por external_id cross-season)
3. Actualizar `matches.home_team_id` / `away_team_id` para apuntar a canonical_teams
4. Actualizar `sync_new_competition.py` para resolver teams via canonical model
5. Eliminar PASO 0D del workflow (ya no necesario)
6. Tests de propiedad para resolución de equipos

**Dependencias:** Fase 1 (canonical leagues deben existir primero)
**Riesgo:** Medio — requiere migración de team_ids en matches

### Fase 3: Integrity + Audit + Reconciliation (MEDIA PRIORIDAD)
**Duración estimada:** 1 semana
**Impacto:** Detección y prevención de drift futuro

1. Implementar queries de detección de Pilar 4
2. Implementar `py cli.py audit --identity`
3. Implementar season rollover check (puede ser manual o scheduled)
4. Implementar provider name drift detection en sync flow
5. Agregar constraints NOT NULL para canonical_league_id y team_ids en matches nuevos

**Dependencias:** Fase 1 + Fase 2
**Riesgo:** Bajo — es observación y reporting

### Fase 4: Cleanup + Deprecation (BAJA PRIORIDAD)
**Duración estimada:** 1 semana
**Impacto:** Limpieza de deuda técnica

1. Deprecar tabla `league_mapping` (reemplazada por canonical model)
2. Deprecar `matches.league_name` (reemplazado por canonical_league_id)
3. Hacer `canonical_league_id` NOT NULL en matches
4. Limpiar registros legacy detectados en Fase 3
5. Actualizar `LeagueStatisticsService` para usar canonical model en vez de `league_mapping`

**Dependencias:** Fase 3 (audit debe confirmar que todo está migrado)
**Riesgo:** Medio — cambios breaking en queries existentes

---

## 5. Garantías Anti-Drift

### 5.1 Validación en Tiempo de Sync

```python
# En sync_new_competition.py y sync_calendars.py:
# ANTES de crear/actualizar un match:

def validate_before_persist(fixture, canonical_league, canonical_home, canonical_away):
    assert canonical_league is not None, f"Liga no resuelta: {fixture['league']['id']}"
    assert canonical_home is not None, f"Equipo home no resuelto: {fixture['teams']['home']['id']}"
    assert canonical_away is not None, f"Equipo away no resuelto: {fixture['teams']['away']['id']}"
    # Si el nombre del proveedor cambió, crear alias automáticamente
    if fixture['league']['name'] != canonical_league.provider_name:
        create_alias(canonical_league, old_name=canonical_league.provider_name)
        update_provider_name(canonical_league, new_name=fixture['league']['name'])
```

### 5.2 Pre-Persist Checks

```python
# Constraint en DB:
# matches.canonical_league_id NOT NULL (después de migración)
# matches.home_team_id NOT NULL
# matches.away_team_id NOT NULL

# En código:
# Rechazar fixtures que no se pueden resolver a canonical entities
# Log + skip en vez de crear registros huérfanos
```

### 5.3 Reconciliación Periódica

```
# Cron job o ejecución manual semanal:
py cli.py audit --identity

# Si hay anomalías:
py cli.py audit --identity --fix  # auto-fix casos conocidos
py cli.py audit --identity --report  # generar reporte detallado
```

### 5.4 Alerting

```python
# En el workflow (predict):
# Si un match no tiene canonical_league_id → WARNING + skip
# Si un team_id no resuelve a canonical_team → WARNING + intentar fallback
# Si season_type no coincide con fecha del match → WARNING

# Post-sync:
# Si se crearon aliases nuevos → INFO log
# Si se detectaron seasons desactualizadas → WARNING log
```

---

## 6. Relación con Specs Existentes

### canonical-league-identity spec
- **Recomendación:** Expandir el requirements existente para incluir Pilar 2 (teams) y Pilar 6 (audit).
- Los 8 requisitos actuales cubren bien Pilar 1. Agregar requisitos 9-14 para teams, integrity, y audit.
- Alternativamente, crear un spec separado `canonical-team-identity` y un spec `identity-audit`.

### league-expansion-strategy spec
- Las ligas sandbox DEBEN tener canonical identity.
- `SandboxSyncUseCase.activate_league()` debe crear canonical_league + league_source_mapping al activar.
- `SandboxScorecardUseCase` debe usar canonical_league_id para agrupar.
- **Acción:** Agregar tarea de integración en league-expansion-strategy después de Fase 1.

### data-sync-rules steering
- Actualizar para referenciar canonical model como la fuente de verdad para identidad.
- Agregar regla: "Toda entidad DEBE resolverse a su canonical identity antes de persistir."
- Agregar regla: "sync_calendars DEBE leer ligas activas de DB, no de código hardcodeado."

---

## 7. Decisión Arquitectónica Clave

**¿Una spec grande o múltiples specs?**

Recomendación: **3 specs incrementales:**

1. `canonical-league-identity` (existente, expandir) → Fase 1
2. `canonical-team-identity` (nuevo) → Fase 2  
3. `identity-audit-reconciliation` (nuevo) → Fase 3 + 4

Esto permite implementación incremental con valor entregado en cada fase, sin bloquear el sistema actual mientras se migra.

---

## 8. Resumen Ejecutivo

El sistema tiene un problema estructural de identidad que se manifiesta como:
- Nombres de liga que divergen entre históricos y datos nuevos
- Temporadas hardcodeadas que se desactualizan
- Team IDs fragmentados entre temporadas
- Sin detección automática de drift

La solución requiere 4 fases:
1. **Canonical leagues** (elimina season drift + league name drift)
2. **Canonical teams** (elimina team ID fragmentation)
3. **Audit + reconciliation** (detecta y previene drift futuro)
4. **Cleanup** (elimina deuda técnica)

Las fases 1 y 2 son las de mayor impacto. La fase 3 es la que garantiza que el problema no reaparezca. La fase 4 es limpieza.
