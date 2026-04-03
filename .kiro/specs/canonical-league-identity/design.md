# Diseño — Gobernanza de Identidad Canónica

## Overview

Este diseño introduce una capa de identidad canónica para ligas, equipos y partidos, desacoplando la identidad interna del sistema de nombres, temporadas e IDs específicos del proveedor (API-Football).

### Problema Central

El sistema actual sufre de drift de identidad a múltiples niveles:

1. **League name drift**: `league_name` denormalizado en `matches` diverge entre temporadas (ej: `'Primera División'` vs `'Primera División Chile'`).
2. **Season drift**: Temporadas hardcodeadas en `sync_calendars.py` y `CALENDAR_LEAGUES` en `season_utils.py` se desactualizan.
3. **Team ID fragmentation**: `team_external_mappings` genera UUIDs nuevos por `(external_id, season)`, fragmentando históricos de xG.
4. **Name-based filtering**: `MatchRetriever`, `workflow_con_odds_automaticas.py` y `LeagueStatisticsService` usan `league_name` como join key.

### Estrategia de Implementación: 4 Fases

El diseño se divide en 4 fases incrementales. Cada fase entrega valor independiente y tiene criterios de salida claros antes de avanzar a la siguiente.

| Fase | Alcance | Requisitos |
|------|---------|------------|
| 1 | Canonical Leagues + Season Resolution | R1-R6, R8 |
| 2 | Canonical Teams | R9-R12 |
| 3 | Match-Level Integrity + Workflow Migration | R7, R13 |
| 4 | Audit y Reconciliación Continua | R14, R15 |

## Architecture

### Diagrama de Capas

```mermaid
graph TB
    subgraph Presentation
        CLI["cli.py<br/>audit --identity<br/>sync --check-seasons<br/>sync --update-season"]
    end

    subgraph Application
        MigrationSvc["MigrationService<br/>(use case)"]
        AuditSvc["IdentityAuditService<br/>(use case)"]
        SeasonCheckUC["SeasonCheckUseCase"]
    end

    subgraph Domain
        subgraph Models
            CL["CanonicalLeague"]
            CT["CanonicalTeam"]
            LSM["LeagueSourceMapping"]
            TSM["TeamSourceMapping"]
            LA["LeagueAlias"]
            TA["TeamAlias"]
        end
        subgraph Services
            LRS["LeagueResolutionService"]
            TRS["TeamResolutionService"]
        end
        subgraph Repositories["Repository Interfaces"]
            CLRepo["CanonicalLeagueRepository"]
            CTRepo["CanonicalTeamRepository"]
        end
    end

    subgraph Infrastructure
        CLRepoImpl["CanonicalLeagueRepositoryImpl"]
        CTRepoImpl["CanonicalTeamRepositoryImpl"]
    end

    CLI --> MigrationSvc
    CLI --> AuditSvc
    CLI --> SeasonCheckUC
    MigrationSvc --> LRS
    MigrationSvc --> TRS
    AuditSvc --> CLRepo
    AuditSvc --> CTRepo
    SeasonCheckUC --> LRS
    LRS --> CLRepo
    TRS --> CTRepo
    CLRepoImpl -.->|implements| CLRepo
    CTRepoImpl -.->|implements| CTRepo
```

### Flujo de Resolución de Liga (Sync)

```mermaid
sequenceDiagram
    participant Sync as sync_calendars.py
    participant LRS as LeagueResolutionService
    participant DB as CanonicalLeagueRepository

    Sync->>DB: get active canonical leagues (is_active=true)
    DB-->>Sync: list of CanonicalLeague with current_season
    loop For each canonical league
        Sync->>LRS: resolve(source, external_id, season, provider_name)
        LRS->>DB: find LeagueSourceMapping(source, external_id, season)
        alt Mapping exists
            LRS->>LRS: check provider_name drift
            alt Name changed
                LRS->>DB: update provider_league_name
                LRS->>DB: create LeagueAlias(old_name)
            end
            LRS-->>Sync: CanonicalLeague
        else No mapping for this season
            LRS->>DB: find LeagueSourceMapping(source, external_id, any season)
            alt Found in other season
                LRS->>DB: create new LeagueSourceMapping for current season
                LRS-->>Sync: CanonicalLeague
            else Not found at all
                LRS-->>Sync: None (log warning, skip)
            end
        end
    end
```

---

## Fase 1: Canonical Leagues + Season Resolution

**Requisitos:** R1, R2, R3, R4, R5, R6, R8

### Scope

- Crear tablas `canonical_leagues`, `league_source_mappings`, `league_aliases`
- Crear domain models (frozen dataclasses) y repository interfaces
- Implementar `LeagueResolutionService`
- Migrar datos existentes de `leagues` + `league_mapping` → modelo canónico
- Agregar `canonical_league_id` a `matches` (nullable) y backfill
- Hacer `sync_calendars.py` data-driven (leer ligas activas de DB)
- Reemplazar `CALENDAR_LEAGUES` set por `season_type` de canonical league
- Implementar detección de naming drift durante sync
- Implementar CLI `sync --check-seasons` y `sync --update-season`

### Schema Changes (SQL)

```sql
-- Tabla canonical_leagues
CREATE TABLE canonical_leagues (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(100) NOT NULL UNIQUE,
    display_name VARCHAR(255) NOT NULL,
    country VARCHAR(100) NOT NULL,
    season_type VARCHAR(20) NOT NULL CHECK (season_type IN ('calendar', 'cross_year')),
    current_season INT NOT NULL,
    provider_current_season INT,
    season_last_checked_at TIMESTAMP,
    competition_type VARCHAR(30),
    team_type VARCHAR(20),
    importance VARCHAR(10),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_canonical_leagues_slug ON canonical_leagues(slug);
CREATE INDEX idx_canonical_leagues_active ON canonical_leagues(is_active);

-- Tabla league_source_mappings
CREATE TABLE league_source_mappings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
    source VARCHAR(50) NOT NULL,
    external_id INT NOT NULL,
    season INT NOT NULL,
    provider_league_name VARCHAR(255) NOT NULL,
    last_reconciled_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE(source, external_id, season)
);

CREATE INDEX idx_lsm_canonical ON league_source_mappings(canonical_league_id);
CREATE INDEX idx_lsm_source_ext ON league_source_mappings(source, external_id);

-- Tabla league_aliases
CREATE TABLE league_aliases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
    alias_name VARCHAR(255) NOT NULL UNIQUE,
    source VARCHAR(50) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_league_aliases_canonical ON league_aliases(canonical_league_id);

-- Agregar FK a matches (nullable durante migración)
ALTER TABLE matches ADD COLUMN canonical_league_id UUID REFERENCES canonical_leagues(id);
CREATE INDEX idx_matches_canonical_league ON matches(canonical_league_id);
```

### Domain Models (Python)

```python
# src/domain/models/canonical_identity.py

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass(frozen=True)
class CanonicalLeague:
    """Entidad estable que representa una competición a través de temporadas."""
    id: UUID
    slug: str                    # "chile-primera-division"
    display_name: str            # "Primera División Chile"
    country: str
    season_type: str             # "calendar" | "cross_year"
    current_season: int
    provider_current_season: Optional[int]
    season_last_checked_at: Optional[datetime]
    competition_type: Optional[str]   # "league", "cup_domestic", etc.
    team_type: Optional[str]          # "club", "national_team"
    importance: Optional[str]         # "high", "medium", "low"
    is_active: bool


@dataclass(frozen=True)
class LeagueSourceMapping:
    """Vincula identidad de liga del proveedor a canonical league."""
    id: UUID
    canonical_league_id: UUID
    source: str                  # "api_football"
    external_id: int             # API-Football league ID
    season: int
    provider_league_name: str    # nombre exacto del proveedor
    last_reconciled_at: Optional[datetime]


@dataclass(frozen=True)
class LeagueAlias:
    """Variante de nombre conocida para una canonical league."""
    id: UUID
    canonical_league_id: UUID
    alias_name: str
    source: str                  # "api_football", "manual", "migration"
```

### Repository Interface

```python
# src/domain/repositories/canonical_league_repository.py

from abc import ABC, abstractmethod
from typing import Optional, List
from uuid import UUID
from src.domain.models.canonical_identity import (
    CanonicalLeague, LeagueSourceMapping, LeagueAlias
)


class CanonicalLeagueRepository(ABC):
    """Interface para persistencia de identidad canónica de ligas."""

    @abstractmethod
    async def get_by_id(self, league_id: UUID) -> Optional[CanonicalLeague]:
        ...

    @abstractmethod
    async def get_by_slug(self, slug: str) -> Optional[CanonicalLeague]:
        ...

    @abstractmethod
    async def get_active_leagues(self) -> List[CanonicalLeague]:
        ...

    @abstractmethod
    async def save(self, league: CanonicalLeague) -> None:
        ...

    @abstractmethod
    async def update_current_season(self, league_id: UUID, season: int) -> None:
        ...

    @abstractmethod
    async def update_provider_season(
        self, league_id: UUID, provider_season: int, checked_at: datetime
    ) -> None:
        ...

    # --- Source Mappings ---

    @abstractmethod
    async def find_mapping(
        self, source: str, external_id: int, season: int
    ) -> Optional[LeagueSourceMapping]:
        ...

    @abstractmethod
    async def find_mapping_any_season(
        self, source: str, external_id: int
    ) -> Optional[LeagueSourceMapping]:
        ...

    @abstractmethod
    async def save_mapping(self, mapping: LeagueSourceMapping) -> None:
        ...

    @abstractmethod
    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str
    ) -> None:
        ...

    @abstractmethod
    async def update_mapping_reconciled_at(
        self, mapping_id: UUID, reconciled_at: datetime
    ) -> None:
        ...

    # --- Aliases ---

    @abstractmethod
    async def find_alias(self, alias_name: str) -> Optional[LeagueAlias]:
        ...

    @abstractmethod
    async def save_alias(self, alias: LeagueAlias) -> None:
        ...

    @abstractmethod
    async def get_aliases_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueAlias]:
        ...
```

### Services

```python
# src/domain/services/league_resolution_service.py

class LeagueResolutionService:
    """Resuelve datos de liga del proveedor a CanonicalLeague.
    
    Estrategia de resolución:
    1. Buscar LeagueSourceMapping por (source, external_id, season)
    2. Si no existe pero hay mapping para (source, external_id) en otra season → 
       crear nuevo mapping, misma canonical league
    3. Si no existe en absoluto → log warning, retornar None
    4. Detectar naming drift: si provider_league_name cambió → 
       actualizar mapping + crear alias
    """

    def __init__(self, repository: CanonicalLeagueRepository):
        self.repository = repository

    async def resolve(
        self, source: str, external_id: int, season: int, 
        provider_name: str
    ) -> Optional[CanonicalLeague]:
        ...

    async def resolve_by_name(self, name: str) -> Optional[CanonicalLeague]:
        """Fallback: buscar por display_name o alias."""
        ...
```

### Affected Workflows and Files

| Archivo | Cambio |
|---------|--------|
| `sync_calendars.py` | Leer ligas activas de DB en vez de dict hardcodeado. Usar `canonical_league.current_season`. |
| `src/season_utils.py` | `get_season_start_date()` acepta `season_type: str` en vez de chequear `CALENDAR_LEAGUES` set. Mantener backward compat con `league_external_id` param. |
| `src/league_statistics_service.py` | Usar `canonical_league_id` para encontrar related league_ids en vez de `league_mapping` table. |
| `scripts/sync_new_competition.py` | Al crear liga, también crear `CanonicalLeague` + `LeagueSourceMapping`. |

### Migration Steps (Data)

```sql
-- 1. Crear canonical_leagues desde leagues agrupando por external_id
INSERT INTO canonical_leagues (id, slug, display_name, country, season_type, 
    current_season, competition_type, team_type, importance, is_active)
SELECT 
    gen_random_uuid(),
    -- slug: lower + replace spaces with hyphens + append country
    LOWER(REGEXP_REPLACE(
        CONCAT(l.name, '-', l.country), 
        '[^a-z0-9]+', '-', 'gi'
    )),
    l.name,
    l.country,
    CASE WHEN l.external_id IN (71,128,265,239,13,11,34) 
         THEN 'calendar' ELSE 'cross_year' END,
    MAX(l.season),  -- current_season = max season conocida
    MAX(l.competition_type),
    MAX(l.team_type),
    MAX(l.importance),
    true
FROM leagues l
GROUP BY l.external_id, l.name, l.country;

-- 2. Crear league_source_mappings desde leagues
INSERT INTO league_source_mappings (id, canonical_league_id, source, external_id, 
    season, provider_league_name)
SELECT 
    gen_random_uuid(),
    cl.id,
    'api_football',
    l.external_id,
    l.season,
    l.name
FROM leagues l
JOIN canonical_leagues cl ON cl.slug = LOWER(REGEXP_REPLACE(
    CONCAT(l.name, '-', l.country), '[^a-z0-9]+', '-', 'gi'
));

-- 3. Crear league_aliases desde league_mapping + distinct league_names en matches
INSERT INTO league_aliases (id, canonical_league_id, alias_name, source)
SELECT DISTINCT
    gen_random_uuid(),
    cl.id,
    m.league_name,
    'migration'
FROM matches m
JOIN leagues l ON m.league_id = l.id
JOIN league_source_mappings lsm ON lsm.external_id = l.external_id 
    AND lsm.source = 'api_football'
JOIN canonical_leagues cl ON cl.id = lsm.canonical_league_id
WHERE m.league_name != cl.display_name
ON CONFLICT (alias_name) DO NOTHING;

-- 4. Backfill canonical_league_id en matches
UPDATE matches m
SET canonical_league_id = lsm.canonical_league_id
FROM leagues l
JOIN league_source_mappings lsm ON lsm.external_id = l.external_id 
    AND lsm.season = l.season AND lsm.source = 'api_football'
WHERE m.league_id = l.id;

-- 5. Migrar datos de league_mapping a aliases (si no existen ya)
INSERT INTO league_aliases (id, canonical_league_id, alias_name, source)
SELECT 
    gen_random_uuid(),
    cl.id,
    lm.canonical_league_name,
    'migration'
FROM league_mapping lm
JOIN leagues l ON lm.league_id = l.id
JOIN league_source_mappings lsm ON lsm.external_id = l.external_id 
    AND lsm.source = 'api_football'
JOIN canonical_leagues cl ON cl.id = lsm.canonical_league_id
WHERE lm.canonical_league_name != cl.display_name
ON CONFLICT (alias_name) DO NOTHING;
```

**Nota:** La migración SQL real se implementará como un script Python en `scripts/migrate_canonical_leagues.py` que ejecuta estas queries con validación y logging. Los slugs se generarán con lógica Python más robusta (usando `name_normalizer` + country).

### Risks

| Riesgo | Mitigación |
|--------|------------|
| Slug collision entre ligas con nombres similares | Generar slug con `{name}-{country}`, validar unicidad antes de INSERT |
| `league_mapping` tiene datos inconsistentes | Script de migración valida y logea registros no resolubles |
| `sync_calendars.py` falla si no hay canonical leagues | Fallback: si no hay canonical leagues, usar dict hardcodeado con deprecation warning |
| Season type incorrecto para ligas nuevas | Default a `cross_year`, operador puede corregir via CLI |

### Exit Criteria (antes de Fase 2)

- [ ] Todas las ligas existentes tienen `CanonicalLeague` + `LeagueSourceMapping`
- [ ] `matches.canonical_league_id` backfilled para >99% de matches
- [ ] `sync_calendars.py` lee ligas de DB (no dict hardcodeado)
- [ ] `season_utils.py` acepta `season_type` string
- [ ] `LeagueStatisticsService` usa canonical model en vez de `league_mapping`
- [ ] Tests de propiedad para `LeagueResolutionService` pasan

---

## Fase 2: Canonical Teams

**Requisitos:** R9, R10, R11, R12

### Scope

- Crear tablas `canonical_teams`, `team_source_mappings`, `team_aliases`
- Crear domain models y repository interface para equipos
- Implementar `TeamResolutionService`
- Migrar datos de `team_external_mappings` → modelo canónico
- Actualizar `matches.home_team_id` / `away_team_id` para apuntar a canonical teams
- Actualizar `sync_new_competition.py` para resolver teams via canonical model

### Schema Changes (SQL)

```sql
-- Tabla canonical_teams
CREATE TABLE canonical_teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(150) NOT NULL UNIQUE,
    display_name VARCHAR(255) NOT NULL,
    country VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_canonical_teams_slug ON canonical_teams(slug);
CREATE INDEX idx_canonical_teams_country ON canonical_teams(country);

-- Tabla team_source_mappings
CREATE TABLE team_source_mappings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_team_id UUID NOT NULL REFERENCES canonical_teams(id),
    source VARCHAR(50) NOT NULL,
    external_id VARCHAR(50) NOT NULL,
    season INT NOT NULL,
    provider_team_name VARCHAR(255) NOT NULL,
    provider_team_name_normalized VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE(source, external_id, season)
);

CREATE INDEX idx_tsm_canonical ON team_source_mappings(canonical_team_id);
CREATE INDEX idx_tsm_source_ext ON team_source_mappings(source, external_id);
CREATE INDEX idx_tsm_normalized ON team_source_mappings(provider_team_name_normalized);

-- Tabla team_aliases
CREATE TABLE team_aliases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_team_id UUID NOT NULL REFERENCES canonical_teams(id),
    alias_name VARCHAR(255) NOT NULL,
    alias_name_normalized VARCHAR(255) NOT NULL UNIQUE,
    source VARCHAR(50) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_team_aliases_canonical ON team_aliases(canonical_team_id);
CREATE INDEX idx_team_aliases_normalized ON team_aliases(alias_name_normalized);
```

### Domain Models (Python)

```python
# Agregar a src/domain/models/canonical_identity.py

@dataclass(frozen=True)
class CanonicalTeam:
    """Entidad estable que representa un equipo a través de temporadas."""
    id: UUID
    slug: str                    # "colo-colo-chile"
    display_name: str            # "Colo-Colo"
    country: str
    is_active: bool


@dataclass(frozen=True)
class TeamSourceMapping:
    """Vincula identidad de equipo del proveedor a canonical team."""
    id: UUID
    canonical_team_id: UUID
    source: str
    external_id: str             # API-Football team ID (string para flexibilidad)
    season: int
    provider_team_name: str
    provider_team_name_normalized: str


@dataclass(frozen=True)
class TeamAlias:
    """Variante de nombre conocida para un canonical team."""
    id: UUID
    canonical_team_id: UUID
    alias_name: str
    alias_name_normalized: str
    source: str
```

### Repository Interface

```python
# src/domain/repositories/canonical_team_repository.py

class CanonicalTeamRepository(ABC):
    """Interface para persistencia de identidad canónica de equipos."""

    @abstractmethod
    async def get_by_id(self, team_id: UUID) -> Optional[CanonicalTeam]:
        ...

    @abstractmethod
    async def get_by_slug(self, slug: str) -> Optional[CanonicalTeam]:
        ...

    @abstractmethod
    async def save(self, team: CanonicalTeam) -> None:
        ...

    # --- Source Mappings ---

    @abstractmethod
    async def find_mapping(
        self, source: str, external_id: str, season: int
    ) -> Optional[TeamSourceMapping]:
        ...

    @abstractmethod
    async def find_mapping_any_season(
        self, source: str, external_id: str
    ) -> Optional[TeamSourceMapping]:
        ...

    @abstractmethod
    async def save_mapping(self, mapping: TeamSourceMapping) -> None:
        ...

    @abstractmethod
    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str, new_normalized: str
    ) -> None:
        ...

    # --- Aliases ---

    @abstractmethod
    async def find_alias_by_normalized(
        self, normalized_name: str
    ) -> Optional[TeamAlias]:
        ...

    @abstractmethod
    async def save_alias(self, alias: TeamAlias) -> None:
        ...
```

### Services

```python
# src/domain/services/team_resolution_service.py

class TeamResolutionService:
    """Resuelve datos de equipo del proveedor a CanonicalTeam.
    
    Estrategia de resolución:
    1. Buscar TeamSourceMapping por (source, external_id) en cualquier season
    2. Si existe → usar canonical_team_id, crear mapping para season actual si falta
    3. Si no existe → crear nuevo CanonicalTeam + mapping
    4. Detectar naming drift: si provider_team_name cambió → 
       actualizar mapping + crear alias
    5. Si external_id diferente pero mismo nombre normalizado + país → 
       flag para review manual (no auto-merge)
    """

    def __init__(self, repository: CanonicalTeamRepository):
        self.repository = repository

    async def resolve(
        self, source: str, external_id: str, season: int,
        provider_name: str, country: str
    ) -> CanonicalTeam:
        ...
```

### Affected Workflows and Files

| Archivo | Cambio |
|---------|--------|
| `scripts/sync_new_competition.py` | Resolver teams via `TeamResolutionService` en vez de generar UUIDs al vuelo. `matches.home_team_id` / `away_team_id` apuntan a `canonical_teams.id`. |
| `sync_calendars.py` | Resolver teams via canonical model al crear matches nuevos. |
| `src/domain/services/external_id_mapper.py` | `get_or_create_team_mapping()` delega a `TeamResolutionService`. |

### Migration Steps (Data)

```sql
-- 1. Crear canonical_teams agrupando team_external_mappings por external_id
-- (un canonical_team por external_id único, tomando el nombre más reciente)
INSERT INTO canonical_teams (id, slug, display_name, country, is_active)
SELECT 
    gen_random_uuid(),
    -- slug generado por script Python con normalización
    LOWER(REGEXP_REPLACE(
        CONCAT(t.team_name, '-', COALESCE(l.country, 'unknown')),
        '[^a-z0-9]+', '-', 'gi'
    )),
    t.team_name,
    COALESCE(l.country, 'Unknown'),
    true
FROM (
    SELECT external_id, team_name, team_name_normalized,
           ROW_NUMBER() OVER (PARTITION BY external_id ORDER BY season DESC) as rn
    FROM team_external_mappings
    WHERE source = 'api_football'
) t
LEFT JOIN LATERAL (
    SELECT DISTINCT l.country 
    FROM matches m 
    JOIN leagues l ON m.league_id = l.id
    WHERE m.home_team_normalized = t.team_name_normalized
       OR m.away_team_normalized = t.team_name_normalized
    LIMIT 1
) l ON true
WHERE t.rn = 1;

-- 2. Crear team_source_mappings desde team_external_mappings
INSERT INTO team_source_mappings (id, canonical_team_id, source, external_id, 
    season, provider_team_name, provider_team_name_normalized)
SELECT 
    gen_random_uuid(),
    ct.id,
    tem.source,
    tem.external_id,
    tem.season,
    tem.team_name,
    tem.team_name_normalized
FROM team_external_mappings tem
JOIN canonical_teams ct ON ct.slug = LOWER(REGEXP_REPLACE(
    CONCAT(tem.team_name, '-', ct.country),
    '[^a-z0-9]+', '-', 'gi'
))
WHERE tem.source = 'api_football';

-- 3. Actualizar matches.home_team_id y away_team_id a canonical_team UUIDs
-- (script Python que itera matches y resuelve via team_source_mappings)

-- 4. Crear team_aliases desde nombres distintos en matches
INSERT INTO team_aliases (id, canonical_team_id, alias_name, 
    alias_name_normalized, source)
SELECT DISTINCT
    gen_random_uuid(),
    ct.id,
    m.home_team,
    normalize_name(m.home_team),
    'migration'
FROM matches m
JOIN team_source_mappings tsm ON tsm.external_id = 
    (SELECT external_id FROM team_external_mappings 
     WHERE internal_team_id = m.home_team_id LIMIT 1)
JOIN canonical_teams ct ON ct.id = tsm.canonical_team_id
WHERE m.home_team != ct.display_name
ON CONFLICT (alias_name_normalized) DO NOTHING;
```

**Nota:** La migración real será un script Python `scripts/migrate_canonical_teams.py` que maneja la complejidad de slug generation, country resolution, y team_id remapping con logging detallado.

### Risks

| Riesgo | Mitigación |
|--------|------------|
| Team IDs en matches apuntan a UUIDs de `team_external_mappings`, no a canonical | Script de migración crea mapping old_uuid → canonical_uuid y actualiza matches |
| Equipos con mismo nombre en países diferentes | Slug incluye country: `colo-colo-chile` vs `colo-colo-paraguay` |
| `team_external_mappings` tiene entries sin external_id válido | Log como unresolved, no bloquear migración |
| xG calculation depende de team_id estable | Después de migración, team_id apunta a canonical → cross-season queries funcionan |

### Exit Criteria (antes de Fase 3)

- [ ] Todos los equipos con `external_id` tienen `CanonicalTeam` + `TeamSourceMapping`
- [ ] `matches.home_team_id` / `away_team_id` apuntan a `canonical_teams.id` para >99% de matches
- [ ] `sync_new_competition.py` usa `TeamResolutionService`
- [ ] xG calculation funciona cross-season sin PASO 0D hack
- [ ] Tests de propiedad para `TeamResolutionService` pasan

---

## Fase 3: Match-Level Integrity + Workflow Migration

**Requisitos:** R7, R13

### Scope

- Hacer `canonical_league_id` NOT NULL en matches (después de backfill completo)
- Validar integridad referencial: todo match tiene canonical_league_id, home_team_id, away_team_id válidos
- Migrar workflows de `league_name` a `canonical_league_id`
- Implementar pre-persist validation en sync
- Deprecar `league_mapping` table

### Schema Changes (SQL)

```sql
-- Después de confirmar que backfill está completo:
ALTER TABLE matches ALTER COLUMN canonical_league_id SET NOT NULL;

-- Constraint: matches nuevos deben tener team_ids
-- (no se aplica retroactivamente a matches viejos sin team_ids)
-- Se implementa como validación en código, no como DB constraint,
-- para no romper matches históricos.
```

### Services

No se crean servicios nuevos. Los cambios son en workflows existentes:

```python
# workflow_con_odds_automaticas.py — cambio principal
# ANTES:
query = text("""
    SELECT DISTINCT m.league_name FROM matches m
    WHERE m.status = 'NS' AND EXISTS (...)
""")
synced_competitions = [row[0] for row in result.fetchall()]
retriever = MatchRetriever(db, synced_competitions)

# DESPUÉS:
query = text("""
    SELECT DISTINCT m.canonical_league_id, cl.display_name
    FROM matches m
    JOIN canonical_leagues cl ON cl.id = m.canonical_league_id
    WHERE m.status = 'NS' AND cl.is_active = true AND EXISTS (...)
""")
# MatchRetriever acepta canonical_league_ids en vez de league_names
retriever = MatchRetriever(db, canonical_league_ids)
```

### Affected Workflows and Files

| Archivo | Cambio |
|---------|--------|
| `workflow_con_odds_automaticas.py` | Filtrar por `canonical_league_id` en vez de `league_name`. High-confidence query usa canonical model. |
| `src/workflow/match_retriever.py` | `MatchRetriever.__init__` acepta `canonical_league_ids: List[UUID]` en vez de `synced_competitions: List[str]`. Query filtra por `canonical_league_id IN (...)`. |
| `src/league_statistics_service.py` | Reemplazar query a `league_mapping` por query a `league_source_mappings` + `canonical_leagues`. |
| `src/backtest/performance_analyzer.py` | Agrupar por `canonical_league_id` / slug en vez de `league_name`. |
| `src/backtest/coverage_analyzer.py` | Reportar coverage por canonical league. |
| `value_picks` table | `competition` column sigue siendo string (display_name), pero se resuelve desde canonical. No se cambia schema. |

### Migration Steps

1. Verificar que `canonical_league_id` está backfilled en >99.9% de matches
2. Actualizar `MatchRetriever` para aceptar ambos modos (transitional)
3. Actualizar `workflow_con_odds_automaticas.py`
4. Actualizar `LeagueStatisticsService`
5. Hacer `canonical_league_id` NOT NULL
6. Deprecar `league_mapping` table (no eliminar aún, solo dejar de usar)

### Risks

| Riesgo | Mitigación |
|--------|------------|
| Matches sin `canonical_league_id` al hacer NOT NULL | Verificar con query antes de ALTER. Matches no resolubles se logean y se les asigna manualmente. |
| `MatchRetriever` breaking change | Modo transitional: acepta ambos params, `canonical_league_ids` tiene precedencia. |
| `value_picks.competition` sigue siendo string | No se cambia — es un campo de display, no de join. Se resuelve desde canonical al crear el pick. |

### Exit Criteria (antes de Fase 4)

- [ ] `canonical_league_id` es NOT NULL en matches
- [ ] `workflow_con_odds_automaticas.py` usa `canonical_league_id`
- [ ] `MatchRetriever` filtra por `canonical_league_id`
- [ ] `LeagueStatisticsService` no usa `league_mapping`
- [ ] Sync rechaza fixtures sin canonical league/team resolution
- [ ] Pipeline de producción (`py cli.py predict --high-confidence`) funciona correctamente

---

## Fase 4: Audit y Reconciliación Continua

**Requisitos:** R14, R15

### Scope

- Implementar `IdentityAuditService` (application layer)
- Implementar CLI `audit --identity` y `audit --identity --fix`
- Implementar reconciliación continua durante sync
- Implementar detección de staleness

### Domain Models

No se crean modelos nuevos. El audit service produce un report dataclass:

```python
# src/domain/models/identity_audit.py

@dataclass(frozen=True)
class IdentityHealthReport:
    """Reporte de salud de identidad del sistema."""
    # Leagues
    total_canonical_leagues: int
    leagues_with_mapping: int
    leagues_with_season_drift: int
    stale_leagues: int  # no reconciled in 30+ days
    
    # Teams
    total_canonical_teams: int
    teams_with_mapping: int
    fragmented_teams: int  # multiple internal_team_ids for same external_id
    
    # Matches
    total_matches: int
    matches_with_external_mapping: int
    matches_with_canonical_league: int
    matches_with_valid_team_ids: int
    ghost_matches: int  # NS + fecha > 7 days ago
    league_name_mismatches: int
    
    generated_at: datetime


@dataclass(frozen=True)
class SeasonDriftEntry:
    """Liga con discrepancia de temporada."""
    league_slug: str
    display_name: str
    db_season: int
    provider_season: int


@dataclass(frozen=True)
class AuditAnomaly:
    """Anomalía detectada por el audit."""
    category: str  # "league", "team", "match"
    severity: str  # "error", "warning", "info"
    description: str
    entity_id: Optional[UUID]
    auto_fixable: bool
```

### Services

```python
# src/application/identity_audit_use_case.py

class IdentityAuditUseCase:
    """Use case que ejecuta auditoría de identidad."""

    def __init__(
        self,
        league_repo: CanonicalLeagueRepository,
        team_repo: CanonicalTeamRepository,
        db_manager: DatabaseManager,
    ):
        ...

    async def generate_report(self) -> IdentityHealthReport:
        """Genera reporte completo de salud de identidad."""
        ...

    async def detect_anomalies(self) -> List[AuditAnomaly]:
        """Detecta anomalías específicas con detalle."""
        ...

    async def auto_fix(self) -> List[str]:
        """Intenta corregir anomalías auto-fixables.
        
        Auto-fixes:
        - league_name mismatch → update to canonical display_name
        - fragmented team_ids → remap to canonical UUID
        - ghost matches → delete NS matches with fecha > 7 days ago
        
        Returns:
            Lista de descripciones de fixes aplicados
        """
        ...
```

### Affected Workflows and Files

| Archivo | Cambio |
|---------|--------|
| `cli.py` | Agregar comando `audit --identity` y `audit --identity --fix` |
| `src/presentation/cli/audit_command.py` | Nuevo archivo: CLI command para audit |
| `sync_calendars.py` | Agregar reconciliation: comparar provider name/season con stored, log discrepancies, update `last_reconciled_at` |
| `scripts/sync_new_competition.py` | Agregar team name drift detection durante sync |

### Reconciliation During Sync

```python
# Integrado en sync_calendars.py, ejecutado para cada fixture:

async def reconcile_fixture(fixture, canonical_league, league_mapping):
    """Reconciliación inline durante sync."""
    provider_name = fixture['league']['name']
    stored_name = league_mapping.provider_league_name
    
    if provider_name != stored_name:
        # Naming drift detectado
        logger.warning("league_name_drift", 
            slug=canonical_league.slug,
            old_name=stored_name, 
            new_name=provider_name)
        await repo.update_mapping_provider_name(league_mapping.id, provider_name)
        await repo.save_alias(LeagueAlias(
            id=uuid4(), 
            canonical_league_id=canonical_league.id,
            alias_name=stored_name, 
            source='api_football'))
    
    await repo.update_mapping_reconciled_at(league_mapping.id, datetime.utcnow())
```

### CLI Output Format

```
$ py cli.py audit --identity

=== IDENTITY HEALTH REPORT ===

LEAGUES:
  Total canonical leagues: 33
  With source mapping: 33/33 ✅
  Season current: 31/33 ⚠️ (2 with drift)
  Stale (>30 days): 0 ✅

TEAMS:
  Total canonical teams: 487
  With source mapping: 485/487 ⚠️
  Fragmented IDs: 7 ⚠️

MATCHES:
  Total: 15,234
  With external mapping: 15,230/15,234 ⚠️
  With canonical league: 15,234/15,234 ✅
  With valid team IDs: 15,200/15,234 ⚠️
  Ghost matches: 0 ✅
  Name mismatches: 0 ✅

Run `py cli.py audit --identity --fix` to auto-fix 41 issues.
```

### Risks

| Riesgo | Mitigación |
|--------|------------|
| Auto-fix modifica datos incorrectamente | `--fix` solo aplica fixes conservadores (name updates, ghost cleanup). Nunca elimina canonical entities. |
| Reconciliation durante sync agrega latencia | Checks son queries simples (lookup by PK). Overhead < 1ms por fixture. |
| Staleness false positives para ligas fuera de temporada | Threshold de 30 días es configurable. Ligas inactivas (`is_active=false`) se excluyen. |

### Exit Criteria

- [ ] `py cli.py audit --identity` genera reporte completo
- [ ] `py cli.py audit --identity --fix` corrige anomalías auto-fixables
- [ ] Sync detecta y logea naming drift
- [ ] `last_reconciled_at` se actualiza en cada sync
- [ ] Staleness detection funciona para ligas no reconciliadas en 30+ días

---

## Components and Interfaces

### Component Map

| Componente | Capa | Archivo | Responsabilidad |
|-----------|------|---------|-----------------|
| `CanonicalLeague` | Domain/Models | `src/domain/models/canonical_identity.py` | Frozen dataclass, entidad canónica de liga |
| `CanonicalTeam` | Domain/Models | `src/domain/models/canonical_identity.py` | Frozen dataclass, entidad canónica de equipo |
| `LeagueSourceMapping` | Domain/Models | `src/domain/models/canonical_identity.py` | Frozen dataclass, mapping proveedor→canonical |
| `TeamSourceMapping` | Domain/Models | `src/domain/models/canonical_identity.py` | Frozen dataclass, mapping proveedor→canonical |
| `LeagueAlias` | Domain/Models | `src/domain/models/canonical_identity.py` | Frozen dataclass, alias de nombre |
| `TeamAlias` | Domain/Models | `src/domain/models/canonical_identity.py` | Frozen dataclass, alias de nombre |
| `IdentityHealthReport` | Domain/Models | `src/domain/models/identity_audit.py` | Frozen dataclass, reporte de salud |
| `LeagueResolutionService` | Domain/Services | `src/domain/services/league_resolution_service.py` | Resuelve liga del proveedor a canonical |
| `TeamResolutionService` | Domain/Services | `src/domain/services/team_resolution_service.py` | Resuelve equipo del proveedor a canonical |
| `CanonicalLeagueRepository` | Domain/Repositories | `src/domain/repositories/canonical_league_repository.py` | Interface de persistencia de ligas |
| `CanonicalTeamRepository` | Domain/Repositories | `src/domain/repositories/canonical_team_repository.py` | Interface de persistencia de equipos |
| `CanonicalLeagueRepositoryImpl` | Infrastructure | `src/infrastructure/database/canonical_league_repository.py` | Implementación PostgreSQL |
| `CanonicalTeamRepositoryImpl` | Infrastructure | `src/infrastructure/database/canonical_team_repository.py` | Implementación PostgreSQL |
| `MigrationService` | Application | `src/application/sync/migration_service.py` | Migración de datos legacy → canonical |
| `IdentityAuditUseCase` | Application | `src/application/identity_audit_use_case.py` | Auditoría y health checks |
| `SeasonCheckUseCase` | Application | `src/application/sync/season_check_use_case.py` | Verificación de temporadas vs proveedor |

### Interface Contracts

**LeagueResolutionService → CanonicalLeagueRepository:**
- `resolve(source, external_id, season, provider_name) → Optional[CanonicalLeague]`
- `resolve_by_name(name) → Optional[CanonicalLeague]` (fallback via aliases)

**TeamResolutionService → CanonicalTeamRepository:**
- `resolve(source, external_id, season, provider_name, country) → CanonicalTeam`
- Siempre retorna un team (crea uno nuevo si no existe)

**Sync scripts → Resolution Services:**
- `sync_calendars.py` llama `LeagueResolutionService.resolve()` para cada fixture
- `sync_new_competition.py` llama `TeamResolutionService.resolve()` para cada equipo

**IdentityAuditUseCase → Repositories:**
- Lee datos de ambos repos + queries directas a matches/mappings para detectar anomalías

---

## Data Models

### Entity Relationship Diagram

```mermaid
erDiagram
    canonical_leagues ||--o{ league_source_mappings : "has mappings"
    canonical_leagues ||--o{ league_aliases : "has aliases"
    canonical_leagues ||--o{ matches : "referenced by"
    
    canonical_teams ||--o{ team_source_mappings : "has mappings"
    canonical_teams ||--o{ team_aliases : "has aliases"
    canonical_teams ||--o{ matches : "home_team_id"
    canonical_teams ||--o{ matches : "away_team_id"
    
    leagues ||--o{ matches : "league_id (legacy)"
    leagues ||--o{ league_source_mappings : "via external_id"

    canonical_leagues {
        UUID id PK
        VARCHAR slug UK
        VARCHAR display_name
        VARCHAR country
        VARCHAR season_type
        INT current_season
        INT provider_current_season
        TIMESTAMP season_last_checked_at
        VARCHAR competition_type
        VARCHAR team_type
        VARCHAR importance
        BOOLEAN is_active
    }

    league_source_mappings {
        UUID id PK
        UUID canonical_league_id FK
        VARCHAR source
        INT external_id
        INT season
        VARCHAR provider_league_name
        TIMESTAMP last_reconciled_at
    }

    league_aliases {
        UUID id PK
        UUID canonical_league_id FK
        VARCHAR alias_name UK
        VARCHAR source
    }

    canonical_teams {
        UUID id PK
        VARCHAR slug UK
        VARCHAR display_name
        VARCHAR country
        BOOLEAN is_active
    }

    team_source_mappings {
        UUID id PK
        UUID canonical_team_id FK
        VARCHAR source
        VARCHAR external_id
        INT season
        VARCHAR provider_team_name
        VARCHAR provider_team_name_normalized
    }

    team_aliases {
        UUID id PK
        UUID canonical_team_id FK
        VARCHAR alias_name
        VARCHAR alias_name_normalized UK
        VARCHAR source
    }

    matches {
        UUID id PK
        UUID league_id FK
        UUID canonical_league_id FK
        VARCHAR league_name
        UUID home_team_id FK
        UUID away_team_id FK
        VARCHAR home_team
        VARCHAR away_team
    }

    leagues {
        UUID id PK
        INT external_id
        VARCHAR name
        INT season
    }
```

### Key Constraints

| Constraint | Table | Columns | Purpose |
|-----------|-------|---------|---------|
| `UNIQUE` | `canonical_leagues` | `slug` | Una canonical league por slug |
| `UNIQUE` | `league_source_mappings` | `(source, external_id, season)` | Un mapping por proveedor+liga+temporada |
| `UNIQUE` | `league_aliases` | `alias_name` | Un alias no puede pertenecer a dos ligas |
| `UNIQUE` | `canonical_teams` | `slug` | Un canonical team por slug |
| `UNIQUE` | `team_source_mappings` | `(source, external_id, season)` | Un mapping por proveedor+equipo+temporada |
| `UNIQUE` | `team_aliases` | `alias_name_normalized` | Un alias normalizado no puede pertenecer a dos equipos |
| `FK` | `matches` | `canonical_league_id → canonical_leagues.id` | Integridad referencial (NOT NULL post-migración) |
| `FK` | `matches` | `home_team_id → canonical_teams.id` | Integridad referencial (post-migración) |
| `FK` | `matches` | `away_team_id → canonical_teams.id` | Integridad referencial (post-migración) |

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Cross-season league resolution stability

*For any* canonical league and any two seasons S1 and S2, if a `LeagueSourceMapping` exists for `(source, external_id, S1)` pointing to that canonical league, then resolving `(source, external_id, S2)` via `LeagueResolutionService` SHALL yield the same `canonical_league_id`. Resolution is by `(source, external_id)`, never by `provider_league_name`.

**Validates: Requirements 1.3, 2.3, 2.4, 6.3**

### Property 2: League alias resolution fallback

*For any* canonical league with a known alias A, calling `LeagueResolutionService.resolve_by_name(A)` SHALL return that canonical league. Conversely, for any string that is neither a `display_name` nor a known `alias_name`, resolution SHALL return None.

**Validates: Requirements 3.2, 3.4**

### Property 3: Provider name preservation (round-trip)

*For any* provider name string stored in a `LeagueSourceMapping.provider_league_name` or `TeamSourceMapping.provider_team_name`, retrieving the mapping and reading the provider name SHALL return the exact original string without modification.

**Validates: Requirements 2.6, 10.6**

### Property 4: League naming drift detection

*For any* `LeagueSourceMapping` with `provider_league_name = N1`, if a fixture arrives with the same `(source, external_id, season)` but `provider_league_name = N2` where `N1 != N2`, then after resolution: (a) the mapping's `provider_league_name` SHALL be `N2`, and (b) a `LeagueAlias` with `alias_name = N1` SHALL exist for the same canonical league. The same property applies to `TeamSourceMapping` and `TeamAlias` for team naming drift.

**Validates: Requirements 6.1, 6.2, 11.2, 15.1, 15.2**

### Property 5: League migration grouping

*For any* set of `leagues` rows that share the same `external_id` across different seasons, the `MigrationService` SHALL produce exactly one `CanonicalLeague`, one `LeagueSourceMapping` per `(external_id, season)` pair, and `LeagueAlias` records for any distinct `league_name` values in `matches` that differ from the canonical `display_name`. After migration, every match with a valid `league_id` SHALL have a non-null `canonical_league_id`.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5**

### Property 6: Season start date calculation

*For any* `(season, season_type)` pair, `get_season_start_date(season, season_type='calendar')` SHALL return January 1 of `season - 1`, and `get_season_start_date(season, season_type='cross_year')` SHALL return July 1 of `season`. This replaces the `CALENDAR_LEAGUES` set lookup.

**Validates: Requirements 5.4, 5.8**

### Property 7: Season drift flagging (no auto-update)

*For any* canonical league where `provider_current_season != current_season` and both are non-null, the season check SHALL report a discrepancy. The `current_season` value SHALL NOT be modified by the check — only `provider_current_season` and `season_last_checked_at` are updated.

**Validates: Requirements 5.6, 14.3**

### Property 8: Season check throttling

*For any* canonical league with `season_last_checked_at` within the last 24 hours, the `SeasonCheckUseCase` SHALL skip the API call and return the cached `provider_current_season`.

**Validates: Requirements 5.12**

### Property 9: New mapping triggers season update

*For any* canonical league with `current_season = S1`, when a new `LeagueSourceMapping` is created for season `S2 != S1`, the canonical league's `current_season` SHALL be updated to `S2`.

**Validates: Requirements 5.10**

### Property 10: Cross-season team resolution stability

*For any* canonical team and any two seasons S1 and S2, if a `TeamSourceMapping` exists for `(source, external_id, S1)` pointing to that canonical team, then resolving `(source, external_id, S2)` via `TeamResolutionService` SHALL yield the same `canonical_team_id` and create a new `TeamSourceMapping` for S2 if one doesn't exist.

**Validates: Requirements 9.3, 10.3, 10.5**

### Property 11: Unknown team creates new canonical entity

*For any* `(source, external_id)` that has no `TeamSourceMapping` in any season, calling `TeamResolutionService.resolve()` SHALL create a new `CanonicalTeam` and a `TeamSourceMapping` for the given season, and return the new canonical team.

**Validates: Requirements 10.4**

### Property 12: Ambiguous team flagging (no auto-merge)

*For any* two teams with different `external_id` values but the same `provider_team_name_normalized` and `country`, the `TeamResolutionService` SHALL NOT merge them into the same `CanonicalTeam`. They SHALL remain as separate canonical teams, and the system SHALL flag the situation for manual review.

**Validates: Requirements 9.4**

### Property 13: Team migration grouping

*For any* set of `team_external_mappings` rows that share the same `external_id` across different seasons, the `MigrationService` SHALL produce exactly one `CanonicalTeam` and one `TeamSourceMapping` per `(external_id, season)` pair. After migration, `matches.home_team_id` and `matches.away_team_id` SHALL reference `canonical_teams.id` UUIDs.

**Validates: Requirements 12.1, 12.2, 12.3, 9.5**

### Property 14: Cross-season team query completeness

*For any* canonical team, querying matches by `home_team_id = canonical_team.id` or `away_team_id = canonical_team.id` SHALL return matches from all seasons where that team participated, not just the current season.

**Validates: Requirements 12.4**

### Property 15: Post-migration match integrity

*For any* fixture synced after migration is complete, if the fixture cannot be resolved to a valid `CanonicalLeague` and two valid `CanonicalTeam` entities, the `Sync_Service` SHALL reject the fixture and NOT create a match record. All successfully created matches SHALL have non-null `canonical_league_id`, `home_team_id`, and `away_team_id`.

**Validates: Requirements 13.2, 13.3**

### Property 16: Match system invariants

*For any* match in the system: (a) if `status = 'NS'` then `fecha` SHALL be within the last 7 days (no ghost matches), and (b) there SHALL exist a corresponding `match_external_mappings` entry with `source = 'api_football'` (no orphan matches).

**Validates: Requirements 13.4, 13.5**

### Property 17: Staleness detection

*For any* active canonical league where ALL of its `LeagueSourceMapping` entries have `last_reconciled_at` older than 30 days (or NULL), the `IdentityAuditService` SHALL flag it as stale.

**Validates: Requirements 15.4**

### Property 18: Non-destructive reconciliation

*For any* reconciliation operation, the set of `canonical_leagues` and `canonical_teams` records before and after reconciliation SHALL be identical (no deletions, no ID changes). Reconciliation SHALL only add new mappings, aliases, and update `provider_league_name` / `provider_team_name` / `last_reconciled_at`.

**Validates: Requirements 15.5**

### Property 19: Frozen domain models

*For any* instance of `CanonicalLeague`, `CanonicalTeam`, `LeagueSourceMapping`, `TeamSourceMapping`, `LeagueAlias`, or `TeamAlias`, attempting to modify any attribute SHALL raise a `FrozenInstanceError`.

**Validates: Requirements 8.5**

### Property 20: Dual-mode resolution (transitional)

*For any* match query during the migration period, if `canonical_league_id` is available it SHALL take precedence for filtering. If `canonical_league_id` is NULL, the system SHALL fall back to `league_name`-based resolution. The `LeagueStatisticsService` SHALL find all related league_ids through the canonical model when available.

**Validates: Requirements 7.2, 7.5**

---

## Error Handling

### Resolution Failures

| Scenario | Behavior | Severity |
|----------|----------|----------|
| League `(source, external_id)` not found in any season | Log warning, skip fixture, do NOT create orphan league | WARNING |
| Team `(source, external_id)` not found in any season | Create new `CanonicalTeam` + `TeamSourceMapping` (auto-create) | INFO |
| Alias name collision (two leagues claim same alias) | DB UNIQUE constraint prevents it. If attempted programmatically, log error and reject the second alias | ERROR |
| Slug collision during migration | Append numeric suffix (e.g. `primera-division-chile-2`), log warning | WARNING |
| Match cannot resolve to canonical league + both teams | Reject match, log with fixture details, continue sync | WARNING |

### Migration Failures

| Scenario | Behavior |
|----------|----------|
| `leagues` row with no `external_id` | Skip, log as unresolvable |
| `team_external_mappings` row with no valid `external_id` | Skip, log as unresolvable |
| Match with `league_id` pointing to non-existent league | Log, leave `canonical_league_id` NULL, report in audit |
| Match with `home_team_id` / `away_team_id` not in any mapping | Log, leave team_id unchanged, report in audit |
| `league_mapping` entry with no matching league in DB | Skip, log |

### Runtime Errors

| Scenario | Behavior |
|----------|----------|
| API-Football returns no seasons for a league | Retain existing `current_season`, log warning |
| API-Football rate limit hit during season check | Retry with backoff (existing `APIClient` handles this) |
| DB connection failure during migration | Transaction rollback, log, allow retry |
| Concurrent sync creates duplicate mapping | `ON CONFLICT DO NOTHING` on UNIQUE constraints |

### Logging Strategy

All identity-related events use structured logging via `structlog`:

```python
import structlog
logger = structlog.get_logger()

# Resolution events
logger.info("league_resolved", slug=league.slug, source=source, external_id=ext_id, season=season)
logger.warning("league_not_found", source=source, external_id=ext_id, season=season)
logger.info("league_name_drift", slug=league.slug, old_name=old, new_name=new)
logger.info("season_mapping_created", slug=league.slug, season=new_season)
logger.warning("season_drift_detected", slug=league.slug, db_season=db, provider_season=prov)

# Migration events
logger.info("migration_league_created", slug=slug, external_id=ext_id, seasons=seasons)
logger.warning("migration_unresolvable", entity_type="match", entity_id=match_id, reason=reason)

# Audit events
logger.info("audit_complete", report=report.to_dict())
logger.warning("audit_anomaly", category=cat, severity=sev, description=desc)
```

---

## Testing Strategy

### Dual Testing Approach

This feature requires both unit tests and property-based tests:

- **Unit tests**: Specific examples, edge cases, integration points, migration scenarios
- **Property tests**: Universal properties across all inputs using `hypothesis`

### Property-Based Testing Configuration

- **Library**: `hypothesis` (already in project dependencies)
- **Minimum iterations**: 100 per property test (`@settings(max_examples=100)`)
- **Each property test MUST reference its design document property**
- **Tag format**: `# Feature: canonical-league-identity, Property {N}: {title}`
- **Each correctness property is implemented by a SINGLE property-based test**

### Test Organization

```
tests/
├── test_league_resolution_service.py      # Properties 1, 2, 3, 4, 9
├── test_team_resolution_service.py        # Properties 10, 11, 12, 3
├── test_season_utils.py                   # Property 6
├── test_season_check.py                   # Properties 7, 8
├── test_migration_service.py              # Properties 5, 13
├── test_match_integrity.py                # Properties 15, 16
├── test_identity_audit.py                 # Properties 17, 20
├── test_reconciliation.py                 # Properties 4, 18
├── test_canonical_models.py               # Property 19
└── test_cross_season_queries.py           # Property 14
```

### Unit Test Focus Areas

- Specific migration scenarios (e.g. Chile league name change)
- Edge cases: empty provider response, NULL seasons, duplicate slugs
- Integration: sync_calendars reads from DB, MatchRetriever uses canonical_league_id
- CLI output format for audit report

### Property Test Strategy by Phase

**Phase 1 (Leagues):** Properties 1-9, 19, 20
**Phase 2 (Teams):** Properties 10-14, 19
**Phase 3 (Match Integrity):** Properties 15-16
**Phase 4 (Audit):** Properties 17-18

### Hypothesis Strategies (Generators)

```python
from hypothesis import strategies as st

# Canonical League generator
canonical_leagues = st.builds(
    CanonicalLeague,
    id=st.uuids(),
    slug=st.from_regex(r'[a-z][a-z0-9\-]{3,50}', fullmatch=True),
    display_name=st.text(min_size=3, max_size=100),
    country=st.text(min_size=2, max_size=50),
    season_type=st.sampled_from(['calendar', 'cross_year']),
    current_season=st.integers(min_value=2020, max_value=2030),
    provider_current_season=st.one_of(st.none(), st.integers(2020, 2030)),
    season_last_checked_at=st.one_of(st.none(), st.datetimes()),
    competition_type=st.sampled_from(['league', 'cup_domestic', 'cup_international', 'qualifier']),
    team_type=st.sampled_from(['club', 'national_team']),
    importance=st.sampled_from(['high', 'medium', 'low']),
    is_active=st.booleans(),
)

# Season pairs for cross-season testing
season_pairs = st.tuples(
    st.integers(min_value=2020, max_value=2030),
    st.integers(min_value=2020, max_value=2030),
).filter(lambda p: p[0] != p[1])

# Provider names (realistic football league/team names)
provider_names = st.text(
    alphabet=st.characters(whitelist_categories=('L', 'N', 'Z')),
    min_size=3, max_size=100,
)
```
