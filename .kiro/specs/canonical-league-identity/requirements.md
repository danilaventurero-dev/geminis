# Documento de Requisitos — Gobernanza de Identidad del Sistema

## Introducción

El sistema sufre de drift de identidad a múltiples niveles: ligas, equipos y partidos dependen de strings denormalizados (`league_name`, `home_team`, `away_team`) y de configuraciones hardcodeadas de temporada que divergen con el tiempo respecto al proveedor de datos.

Ejemplos concretos del problema:
- **League name drift:** La primera división de Chile aparece como `'Primera División'` en datos históricos y `'Primera División Chile'` en datos nuevos, rompiendo filtrado, agrupación y tracking de performance.
- **Season drift:** Chile y Colombia estaban configuradas con `season=2025` cuando API-Football ya usa `season=2026`, causando que `sync_calendars.py` no trajera fixtures.
- **Team ID fragmentation:** El mismo equipo puede tener UUIDs diferentes entre temporadas porque `team_external_mappings` genera un nuevo UUID por `(external_id, season)`, fragmentando los históricos de xG.
- **Hardcoded configs:** `sync_calendars.py` tenía un dict con 9 de 21 ligas de producción, y `season_utils.py` tiene un set `CALENDAR_LEAGUES` que requiere editar código Python para cada cambio.

Esta feature introduce una capa de identidad canónica que desacopla la identidad interna del sistema de nombres, temporadas e IDs específicos del proveedor. Cubre ligas, equipos, integridad de partidos, detección de registros legacy, y auditoría continua.

La tabla `league_mapping` existente (usada por `league_statistics_service.py`) es una solución parcial e informal. Esta feature la formaliza y reemplaza con un modelo canónico completo.

## Glosario

- **Canonical_League**: Entidad estable e independiente del proveedor que representa una competición de fútbol a través de todas las temporadas. Identificada por UUID interno. Ejemplo: la primera división de Chile es una Canonical_League sin importar si API-Football la llama `'Primera División'` o `'Primera División Chile'`.
- **Canonical_Team**: Entidad estable e independiente del proveedor que representa un equipo de fútbol a través de todas las temporadas. Identificada por UUID interno. Ejemplo: Colo-Colo es un Canonical_Team sin importar si tiene external_id diferente por temporada.
- **League_Source_Mapping**: Registro que vincula una identidad de liga específica del proveedor (source + external_id + season) a una Canonical_League.
- **Team_Source_Mapping**: Registro que vincula una identidad de equipo específica del proveedor (source + external_id + season) a un Canonical_Team.
- **League_Alias**: Variante de nombre conocida para una Canonical_League, almacenada para matching y reconciliación histórica.
- **Team_Alias**: Variante de nombre conocida para un Canonical_Team.
- **Provider**: Fuente de datos externa. Actualmente solo API-Football. El modelo soporta futuros proveedores.
- **Season_Resolution**: Proceso de determinar la temporada activa correcta para cada liga, combinando metadata del proveedor con el tipo de temporada (calendar vs cross_year).
- **League_Resolution_Service**: Servicio de dominio que resuelve datos de liga del proveedor (source, external_id, name) a una Canonical_League.
- **Team_Resolution_Service**: Servicio de dominio que resuelve datos de equipo del proveedor (source, external_id, name) a un Canonical_Team.
- **Identity_Audit_Service**: Servicio que detecta anomalías de identidad: registros huérfanos, mappings rotos, drift de nombres, temporadas desactualizadas.
- **Migration_Service**: Proceso único que backfills registros canónicos desde las tablas existentes.

## Requisitos

### Requisito 1: Entidad Canonical League

**Historia de Usuario:** Como operador del sistema, quiero que cada competición de fútbol tenga una identidad única y estable, para que filtrado, agrupación y tracking de performance funcionen consistentemente a través de temporadas y cambios de nombre del proveedor.

#### Criterios de Aceptación

1. THE Canonical_League SHALL have a UUID primary key, a unique `slug` (e.g. `chile-primera-division`), a `display_name`, a `country`, and a `season_type` field indicating `calendar` or `cross_year`.
2. THE Canonical_League SHALL be independent of any provider-specific naming or external ID.
3. WHEN two league records from different seasons refer to the same competition, THE League_Resolution_Service SHALL resolve both to the same Canonical_League.
4. THE Canonical_League `slug` SHALL be unique and immutable after creation.
5. THE Canonical_League SHALL store `competition_type` (league, cup_domestic, cup_international, qualifier), `team_type` (club, national_team), and `importance` (high, medium, low) for competitive context classification.
6. THE Canonical_League SHALL store `is_active` (boolean) indicating whether the league is currently tracked by the system (production or sandbox).

### Requisito 2: League Source Mapping

**Historia de Usuario:** Como operador del sistema, quiero que las identidades de liga específicas del proveedor estén mapeadas a ligas canónicas, para que sync pueda resolver cualquier dato de liga del proveedor a la identidad interna correcta.

#### Criterios de Aceptación

1. THE League_Source_Mapping SHALL store `source` (provider name), `external_id` (provider's league ID), `season`, `provider_league_name` (name as received from provider), and a foreign key to Canonical_League.
2. THE League_Source_Mapping SHALL enforce a unique constraint on `(source, external_id, season)`.
3. WHEN a fixture is synced from API-Football, THE Sync_Service SHALL resolve the league using League_Source_Mapping by `(source, external_id, season)` before creating or updating matches.
4. IF no League_Source_Mapping exists for a given `(source, external_id, season)` BUT a mapping exists for the same `(source, external_id)` in a different season, THEN THE Sync_Service SHALL create a new League_Source_Mapping for the new season pointing to the same Canonical_League, and log the event.
5. IF no League_Source_Mapping exists for a given `(source, external_id)` in any season, THEN THE Sync_Service SHALL log a warning and skip the fixture rather than creating an orphan league record.
6. THE League_Source_Mapping SHALL store the `provider_league_name` exactly as received from the provider without modification.

### Requisito 3: League Alias Handling

**Historia de Usuario:** Como operador del sistema, quiero que las variantes de nombre conocidas para cada liga estén almacenadas como aliases, para que registros históricos con nombres viejos se conecten a la liga canónica correcta.

#### Criterios de Aceptación

1. THE League_Alias SHALL store an `alias_name`, a foreign key to Canonical_League, and a `source` indicating where the alias originated (e.g. `api_football`, `manual`, `migration`).
2. WHEN a match record contains a `league_name` that does not match any Canonical_League `display_name`, THE League_Resolution_Service SHALL search League_Alias records to find the correct Canonical_League.
3. THE League_Alias `alias_name` SHALL be unique across all Canonical_Leagues (no two leagues can share the same alias).
4. IF a `league_name` matches aliases from multiple distinct Canonical_Leagues, THEN THE League_Resolution_Service SHALL reject the resolution and log an error rather than guessing.

### Requisito 4: Reconexión de Registros Históricos

**Historia de Usuario:** Como operador del sistema, quiero que los partidos y registros de liga existentes se conecten a ligas canónicas, para que los datos históricos de performance no se pierdan ni fragmenten.

#### Criterios de Aceptación

1. THE Migration_Service SHALL create Canonical_League records from existing `leagues` table entries, grouping rows that share the same `external_id` across different seasons into one Canonical_League.
2. THE Migration_Service SHALL create League_Source_Mapping records from existing `leagues` rows, linking each `(external_id, season)` pair to the corresponding Canonical_League.
3. THE Migration_Service SHALL populate League_Alias records from distinct `league_name` values found in the `matches` table for each Canonical_League.
4. THE Migration_Service SHALL add a `canonical_league_id` foreign key to the `matches` table and backfill it for all existing matches using their `league_id` → Canonical_League resolution.
5. THE Migration_Service SHALL migrate data from the existing `league_mapping` table into the new League_Source_Mapping and League_Alias structures, then deprecate `league_mapping`.
6. IF a match record cannot be resolved to a Canonical_League, THEN THE Migration_Service SHALL log the unresolved record and continue processing remaining records.

### Requisito 5: Season Resolution Policy

**Historia de Usuario:** Como operador del sistema, quiero que la temporada activa de cada liga se determine automáticamente desde el proveedor y se almacene en el modelo canónico, para que sync, predict y queries de alta confianza siempre usen la temporada correcta sin depender de valores hardcodeados.

#### Criterios de Aceptación

1. THE Canonical_League SHALL store `season_type` (`calendar` or `cross_year`) replacing the hardcoded `CALENDAR_LEAGUES` set in `season_utils.py`.
2. THE Canonical_League SHALL store `current_season` (integer) representing the active season for sync purposes, `provider_current_season` (integer, nullable) representing the last known active season from the provider, and `season_last_checked_at` (timestamp, nullable) recording when the provider was last queried for season information.
3. WHEN `sync_calendars.py` determines which season to sync for a league, THE Sync_Service SHALL read `current_season` from the Canonical_League instead of using the hardcoded `leagues_config` dictionary.
4. THE `get_season_start_date` function in `season_utils.py` SHALL accept a `season_type` string from Canonical_League instead of checking membership in the `CALENDAR_LEAGUES` set.
5. THE Season_Resolution process SHALL determine the active season from the provider by querying the API-Football `/leagues?id=X` endpoint and finding the season entry where `current = true`. The resulting season year SHALL be stored in `provider_current_season` and `season_last_checked_at` SHALL be updated to the current timestamp.
6. WHEN `provider_current_season` differs from `current_season` on a Canonical_League, THE system SHALL log a structured warning indicating the league slug, the DB season, and the provider season. THE system SHALL NOT auto-update `current_season` — it SHALL flag the discrepancy for operator review.
7. THE system SHALL provide a CLI command (`py cli.py sync --check-seasons`) that queries the provider for all active Canonical_Leagues, compares `provider_current_season` with `current_season`, and reports discrepancies. THE operator SHALL then update `current_season` via a separate CLI command (`py cli.py sync --update-season <league-slug> <season>`).
8. FOR `calendar` type leagues (e.g. Brasileirão, Argentina, Chile), THE Season_Resolution SHALL infer the active season as the calendar year matching the provider's `current = true` entry. FOR `cross_year` type leagues (e.g. Premier League, La Liga), THE Season_Resolution SHALL infer the active season as the start year of the season span (e.g. 2025 for the 2025-2026 season).
9. IF the provider does not return a season with `current = true` for a given league, THE Season_Resolution SHALL fall back to the most recent season by year in the provider's response. IF no seasons are available, THE system SHALL retain the existing `current_season` and log a warning.
10. WHEN a new League_Source_Mapping is created for a season that differs from `current_season`, THE Sync_Service SHALL update `current_season` on the Canonical_League to match the new season, and log the season transition event.
11. THE `sync_calendars.py` SHALL read the list of leagues to sync from the database (all Canonical_Leagues where `is_active = true`) with their `current_season`, instead of using a hardcoded dictionary. This eliminates the need to edit Python source code when adding leagues or updating seasons.
12. THE Season_Resolution check SHALL be executed at most once per league per day to avoid unnecessary API calls. `season_last_checked_at` SHALL be used to throttle checks.

### Requisito 6: Prevención de Drift de Nombres del Proveedor

**Historia de Usuario:** Como operador del sistema, quiero que el sistema detecte cuando un proveedor cambia el nombre de una liga, para que el cambio se capture como un nuevo alias sin romper datos existentes.

#### Criterios de Aceptación

1. WHEN a synced fixture contains a `provider_league_name` that differs from the stored `provider_league_name` in the League_Source_Mapping for the same `(source, external_id, season)`, THE Sync_Service SHALL update the League_Source_Mapping with the new name and create a League_Alias for the old name.
2. WHEN a new League_Alias is created from a provider naming change, THE Sync_Service SHALL log the event with the old name, new name, and Canonical_League slug.
3. THE Sync_Service SHALL resolve leagues by `(source, external_id)` and not by `provider_league_name`, ensuring provider name changes do not affect league resolution.

### Requisito 7: Migración de Workflows de league_name a canonical_league_id

**Historia de Usuario:** Como operador del sistema, quiero que los workflows de predicción y performance usen identidad canónica de liga en vez de strings `league_name`, para que filtrado y agrupación sean estables a través de cambios de nombre.

#### Criterios de Aceptación

1. THE `workflow_con_odds_automaticas.py` SHALL use `canonical_league_id` instead of `league_name` for league-based filtering and grouping of matches.
2. THE `league_statistics_service.py` SHALL resolve related league IDs through League_Source_Mapping and Canonical_League instead of the legacy `league_mapping` table.
3. THE `performance_analyzer.py` in backtest SHALL group picks by `canonical_league_id` (or Canonical_League slug) instead of `league_name`.
4. THE `coverage_analyzer.py` SHALL report coverage per Canonical_League instead of per `leagues.name`.
5. WHILE the migration is in progress, THE system SHALL support both `league_name`-based and `canonical_league_id`-based resolution as a transitional measure, with `canonical_league_id` taking precedence when available.

### Requisito 8: Cumplimiento de Arquitectura de Dominio

**Historia de Usuario:** Como analista técnico, quiero que la solución de identidad canónica respete los límites de la arquitectura hexagonal, para que el sistema siga siendo mantenible y testeable.

#### Criterios de Aceptación

1. THE Canonical_League, Canonical_Team, League_Source_Mapping, Team_Source_Mapping, League_Alias, and Team_Alias domain models SHALL reside in `src/domain/models/` with no dependencies on SQLAlchemy or infrastructure.
2. THE League_Resolution_Service and Team_Resolution_Service SHALL reside in `src/domain/services/` and depend only on repository interfaces defined in `src/domain/repositories/`.
3. THE repository implementations for canonical identity persistence SHALL reside in `src/infrastructure/database/`.
4. THE Migration_Service and Identity_Audit_Service SHALL reside in `src/application/` as use cases that orchestrate domain services and infrastructure repositories.
5. ALL canonical identity domain models SHALL be frozen dataclasses with no mutable state.

### Requisito 9: Entidad Canonical Team

**Historia de Usuario:** Como operador del sistema, quiero que cada equipo de fútbol tenga una identidad única y estable a través de temporadas, para que el cálculo de xG y los históricos de rendimiento no se fragmenten cuando cambia la temporada o el proveedor cambia el nombre del equipo.

#### Criterios de Aceptación

1. THE Canonical_Team SHALL have a UUID primary key, a unique `slug` (e.g. `colo-colo-chile`), a `display_name`, a `country`, and an `is_active` boolean.
2. THE Canonical_Team SHALL be independent of any provider-specific naming, external ID, or season.
3. WHEN the same team appears in different seasons with the same provider `external_id`, THE Team_Resolution_Service SHALL resolve both to the same Canonical_Team.
4. WHEN a team appears with a different provider `external_id` but the same normalized name and country, THE Team_Resolution_Service SHALL flag it for manual review rather than auto-merging.
5. THE `matches.home_team_id` and `matches.away_team_id` columns SHALL reference Canonical_Team UUIDs, ensuring that historical match queries by team_id return results across all seasons.

### Requisito 10: Team Source Mapping

**Historia de Usuario:** Como operador del sistema, quiero que las identidades de equipo específicas del proveedor estén mapeadas a equipos canónicos, para que sync pueda resolver cualquier equipo del proveedor a la identidad interna correcta sin crear UUIDs duplicados por temporada.

#### Criterios de Aceptación

1. THE Team_Source_Mapping SHALL store `source`, `external_id` (provider's team ID), `season`, `provider_team_name` (name as received from provider), `provider_team_name_normalized`, and a foreign key to Canonical_Team.
2. THE Team_Source_Mapping SHALL enforce a unique constraint on `(source, external_id, season)`.
3. WHEN a fixture is synced, THE Sync_Service SHALL resolve each team using Team_Source_Mapping by `(source, external_id)` first (any season), falling back to `(source, external_id, season)` if needed.
4. IF no Team_Source_Mapping exists for a given `(source, external_id)` in any season, THEN THE Sync_Service SHALL create a new Canonical_Team and a Team_Source_Mapping for the current season.
5. IF a Team_Source_Mapping exists for `(source, external_id)` in a previous season but not the current one, THEN THE Sync_Service SHALL create a new Team_Source_Mapping for the current season pointing to the same Canonical_Team, and log the season extension.
6. THE Team_Source_Mapping SHALL store the `provider_team_name` exactly as received from the provider without modification.

### Requisito 11: Team Alias Handling

**Historia de Usuario:** Como operador del sistema, quiero que las variantes de nombre conocidas para cada equipo estén almacenadas como aliases, para que registros históricos con nombres viejos se conecten al equipo canónico correcto.

#### Criterios de Aceptación

1. THE Team_Alias SHALL store an `alias_name`, `alias_name_normalized`, a foreign key to Canonical_Team, and a `source` indicating origin.
2. WHEN a synced fixture contains a `provider_team_name` that differs from the stored `provider_team_name` in the Team_Source_Mapping for the same `(source, external_id, season)`, THE Sync_Service SHALL update the Team_Source_Mapping with the new name and create a Team_Alias for the old name.
3. THE Team_Alias `alias_name_normalized` SHALL be unique across all Canonical_Teams.
4. THE Migration_Service SHALL populate Team_Alias records from distinct `home_team` and `away_team` values found in the `matches` table for each Canonical_Team.

### Requisito 12: Reconexión de Registros Históricos de Equipos

**Historia de Usuario:** Como operador del sistema, quiero que los team_ids existentes en matches se reconecten a equipos canónicos, para que los cálculos de xG y promedios de liga usen el historial completo de cada equipo sin fragmentación.

#### Criterios de Aceptación

1. THE Migration_Service SHALL create Canonical_Team records from existing `team_external_mappings` entries, grouping rows that share the same `external_id` across different seasons into one Canonical_Team.
2. THE Migration_Service SHALL create Team_Source_Mapping records from existing `team_external_mappings` rows.
3. THE Migration_Service SHALL update `matches.home_team_id` and `matches.away_team_id` to point to the corresponding Canonical_Team UUIDs.
4. AFTER migration, THE xG calculation (LambdaCalculator, team_statistics_service) SHALL query historical matches by Canonical_Team UUID, returning results across all seasons without the PASO 0D team_id resolution hack.
5. IF a `team_external_mappings` entry cannot be resolved to a Canonical_Team (e.g. orphan UUID with no external_id), THEN THE Migration_Service SHALL log the unresolved record and continue.

### Requisito 13: Integridad a Nivel de Partido

**Historia de Usuario:** Como operador del sistema, quiero que cada partido tenga referencias válidas a liga canónica y equipos canónicos, para que no existan registros huérfanos o con referencias rotas que causen fallos silenciosos en el pipeline.

#### Criterios de Aceptación

1. THE `matches` table SHALL have a `canonical_league_id` foreign key to Canonical_League (nullable during migration, NOT NULL after migration completes).
2. AFTER migration, ALL new matches SHALL have `canonical_league_id`, `home_team_id`, and `away_team_id` set to valid canonical entity UUIDs before being persisted.
3. THE Sync_Service SHALL reject and log any fixture that cannot be resolved to a Canonical_League and two Canonical_Teams, rather than creating a match with NULL or orphan references.
4. THE system SHALL NOT have matches with `status = 'NS'` and `fecha` older than 7 days (ghost matches). The existing ghost cleanup in PASO 0C SHALL continue to enforce this.
5. THE system SHALL NOT have matches without a corresponding `match_external_mappings` entry for `source = 'api_football'`. Orphan matches SHALL be detected and reported by the Identity_Audit_Service.

### Requisito 14: Auditoría de Identidad y Health Checks

**Historia de Usuario:** Como operador del sistema, quiero un comando CLI que reporte el estado de salud de la identidad del sistema, para detectar drift, registros huérfanos y desalineaciones antes de que causen fallos en el pipeline.

#### Criterios de Aceptación

1. THE system SHALL provide a CLI command `py cli.py audit --identity` that generates an identity health report.
2. THE identity health report SHALL include: total canonical leagues (with/without source mapping), leagues with season discrepancies (DB vs provider), total canonical teams (with/without source mapping), teams with cross-season fragmentation, total matches (with/without external mapping, with/without valid canonical_league_id, with/without valid team_ids), ghost match count, and league name mismatch count.
3. THE Identity_Audit_Service SHALL detect leagues where `current_season` differs from `provider_current_season` and report them as season drift warnings.
4. THE Identity_Audit_Service SHALL detect teams that have multiple `internal_team_id` values in `team_external_mappings` for the same `external_id` across seasons (fragmentation) and report them.
5. THE Identity_Audit_Service SHALL detect matches where `league_name` does not match the Canonical_League `display_name` and is not a known alias, and report them as naming drift.
6. THE system SHALL provide a CLI command `py cli.py audit --identity --fix` that attempts to auto-fix known anomalies: update `league_name` to match canonical `display_name`, resolve fragmented team_ids to canonical UUIDs, and remove ghost matches.
7. THE audit report SHALL use structured output with clear status indicators (✅, ⚠️, ❌) and counts, suitable for both human review and automated monitoring.

### Requisito 15: Reconciliación Continua con el Proveedor

**Historia de Usuario:** Como operador del sistema, quiero que el sistema detecte y reporte automáticamente desalineaciones entre la base de datos y el proveedor durante cada sync, para que los problemas se identifiquen inmediatamente en vez de acumularse silenciosamente.

#### Criterios de Aceptación

1. DURING each execution of `sync_calendars.py`, THE Sync_Service SHALL compare the provider's league name and season with the stored League_Source_Mapping and Canonical_League, and log any discrepancies found.
2. DURING each execution of `sync_new_competition.py`, THE Sync_Service SHALL compare the provider's team names with stored Team_Source_Mappings, and create Team_Aliases for any name changes detected.
3. THE Sync_Service SHALL maintain a `last_reconciled_at` timestamp on each League_Source_Mapping, updated after each successful sync, to track staleness.
4. IF a Canonical_League has not been reconciled (no sync activity) for more than 30 days, THE Identity_Audit_Service SHALL flag it as potentially stale.
5. THE reconciliation process SHALL NOT make destructive changes (delete records, change canonical IDs). It SHALL only add new mappings, aliases, and log discrepancies for operator review.
