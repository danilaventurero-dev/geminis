# Design Document: Team ID Migration

## Overview

Este documento describe el diseño técnico para migrar el sistema de identificación de equipos desde un modelo basado en nombres (strings) a un modelo basado en UUIDs usando una arquitectura de mappings. La migración sigue el patrón existente de `ExternalIdMapper` donde `team_external_mappings` actúa como fuente de verdad, eliminando la necesidad de una tabla `teams` centralizada.

### Problema Actual

El sistema actual usa nombres de equipos (strings) para identificar y buscar equipos en consultas históricas. Esto causa problemas críticos:

- **Inconsistencia de nombres:** "Torino" vs "Torino FC" vs "Torino 1906" se tratan como equipos diferentes
- **Fallas en cálculo de xG:** TeamStatisticsService no encuentra partidos históricos debido a nombres inconsistentes
- **Búsquedas lentas:** Queries usan LIKE y normalización de strings en lugar de índices UUID
- **Duplicación de datos:** Mismo equipo aparece múltiples veces con nombres ligeramente diferentes
- **Dificultad para integrar fuentes:** Cada API usa nombres diferentes para el mismo equipo

### Solución Propuesta

Implementar una arquitectura de mappings donde:

1. **`team_external_mappings` es la fuente de verdad:** No se crea tabla `teams` separada
2. **Internal_Team_ID (UUID):** Identificador único generado dinámicamente al crear mappings
3. **Múltiples mappings por equipo:** Un equipo puede tener IDs en API-Football, The Odds API, etc.
4. **Soporte de temporadas:** Equipos que cambian de liga/nombre entre temporadas
5. **Consistencia arquitectónica:** Mismo patrón que `match_external_mappings` y `league_external_mappings`

### Beneficios

- **Performance:** Búsquedas por UUID con índices en lugar de LIKE sobre strings
- **Consistencia:** Un equipo = un UUID, independiente de variaciones de nombre
- **Escalabilidad:** Agregar nuevas fuentes de datos sin cambios estructurales
- **Confiabilidad:** TeamStatisticsService encuentra todos los partidos históricos
- **Mantenibilidad:** Patrón consistente con el resto del sistema



## Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Presentation Layer                       │
│  (CLI, workflow_con_odds_automaticas.py, auto_update.py)   │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                    Application Layer                         │
│         (Use Cases: SyncFixtures, GeneratePicks)            │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                      Domain Layer                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │         ExternalIdMapper (Service)                    │  │
│  │  - get_internal_id(EntityType.TEAM, ...)            │  │
│  │  - create_mapping(EntityType.TEAM, ...)             │  │
│  │  - get_all_mappings(EntityType.TEAM, ...)           │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │      TeamStatisticsService (Service)                  │  │
│  │  - get_season_statistics(internal_team_id, ...)     │  │
│  │  - get_recent_form(internal_team_id, ...)           │  │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                  Infrastructure Layer                        │
│  ┌──────────────────────────────────────────────────────┐  │
│  │   ExternalIdMappingRepository                         │  │
│  │  - Acceso a team_external_mappings                   │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │   Database (PostgreSQL)                               │  │
│  │  - team_external_mappings (fuente de verdad)        │  │
│  │  - matches (con home_team_id, away_team_id)         │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### Mappings Architecture (No Centralized Teams Table)

A diferencia de un diseño tradicional con tabla `teams` centralizada, usamos una arquitectura de mappings pura:

**Arquitectura Tradicional (NO usada):**
```
teams (id, name, ...) ←─┐
                         ├─ team_mappings (team_id, source, external_id)
                         └─ matches (home_team_id, away_team_id)
```

**Arquitectura de Mappings (Usada):**
```
team_external_mappings (internal_team_id, source, external_id, team_name, ...)
    ↑
    └─ matches (home_team_id, away_team_id)
```

**Ventajas:**
- **Simplicidad:** Una sola tabla en lugar de dos
- **Consistencia:** Mismo patrón que matches y leagues
- **Flexibilidad:** Nombres pueden variar por fuente sin conflictos
- **Temporadas:** Soporta equipos que cambian entre temporadas
- **Sin sincronización:** No hay que mantener dos tablas sincronizadas



### Data Flow

#### 1. Sync Flow (API-Football → Database)

```
API-Football Fixture
    │
    ├─ teams.home.id = 489
    ├─ teams.home.name = "Torino"
    ├─ teams.away.id = 497
    └─ teams.away.name = "AS Roma"
    │
    ▼
ExternalIdMapper.get_internal_id(TEAM, API_FOOTBALL, 489)
    │
    ├─ EXISTS? → Return UUID
    └─ NOT EXISTS? → Generate new UUID
    │
    ▼
ExternalIdMapper.create_mapping(
    entity_type=TEAM,
    source=API_FOOTBALL,
    internal_id=<uuid>,
    external_id=489,
    team_name="Torino",
    team_name_normalized="torino",
    season=2024
)
    │
    ▼
Create/Update Match(
    home_team_id=<uuid_torino>,
    away_team_id=<uuid_roma>,
    home_team="Torino",  # Mantener durante migración
    away_team="AS Roma"
)
```

#### 2. Query Flow (TeamStatisticsService)

```
get_season_statistics(internal_team_id=<uuid>)
    │
    ▼
SELECT * FROM matches
WHERE home_team_id = <uuid> OR away_team_id = <uuid>
AND league_id = <league_uuid>
AND fecha < <reference_date>
AND status = 'FT'
    │
    ▼
Calculate statistics from results
```

#### 3. Migration Flow (Legacy Data)

```
Existing Matches Table
    │
    ├─ home_team = "Torino FC"
    ├─ away_team = "Roma"
    └─ (8000+ matches)
    │
    ▼
Extract Unique Team Names
    │
    ├─ "Torino FC"
    ├─ "Roma"
    ├─ "Inter"
    └─ ... (200+ teams)
    │
    ▼
For each unique name:
    1. Normalize: normalize_name("Torino FC") → "torino fc"
    2. Generate UUID: uuid4()
    3. Create mapping: (uuid, 'legacy', normalized, original, season)
    │
    ▼
Update Matches:
    home_team_id = lookup_uuid(home_team)
    away_team_id = lookup_uuid(away_team)
```



## Components and Interfaces

### 1. Database Schema

#### team_external_mappings Table

```sql
CREATE TABLE team_external_mappings (
    internal_team_id UUID NOT NULL,
    source VARCHAR(50) NOT NULL,
    external_id VARCHAR(100) NOT NULL,
    team_name VARCHAR(255) NOT NULL,
    team_name_normalized VARCHAR(255) NOT NULL,
    season INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    PRIMARY KEY (internal_team_id, source, season),
    UNIQUE (source, external_id, season)
);

-- Índices para performance
CREATE INDEX idx_team_mappings_internal_id ON team_external_mappings(internal_team_id);
CREATE INDEX idx_team_mappings_normalized ON team_external_mappings(team_name_normalized);
CREATE INDEX idx_team_mappings_source_external ON team_external_mappings(source, external_id);
```

**Campos:**
- `internal_team_id`: UUID único generado internamente (no auto-increment)
- `source`: Fuente de datos ('api_football', 'the_odds_api', 'legacy')
- `external_id`: ID del equipo en la fuente externa (string para flexibilidad)
- `team_name`: Nombre exacto del equipo según la fuente
- `team_name_normalized`: Nombre normalizado para búsquedas (usando `normalize_name()`)
- `season`: Temporada (permite equipos que cambian de liga/nombre)
- `created_at`, `updated_at`: Timestamps de auditoría

**Constraints:**
- PRIMARY KEY: Permite múltiples mappings del mismo equipo a diferentes fuentes/temporadas
- UNIQUE: Previene duplicados de la misma fuente/external_id/temporada

#### matches Table (Modificaciones)

```sql
-- Agregar nuevas columnas
ALTER TABLE matches ADD COLUMN home_team_id UUID;
ALTER TABLE matches ADD COLUMN away_team_id UUID;

-- Índices para performance
CREATE INDEX idx_matches_home_team_id ON matches(home_team_id);
CREATE INDEX idx_matches_away_team_id ON matches(away_team_id);
CREATE INDEX idx_matches_team_ids ON matches(home_team_id, away_team_id);

-- Después de migración completa:
-- ALTER TABLE matches ALTER COLUMN home_team_id SET NOT NULL;
-- ALTER TABLE matches ALTER COLUMN away_team_id SET NOT NULL;
```

**Estrategia de Migración:**
1. Agregar columnas como NULLABLE
2. Migrar datos existentes
3. Validar integridad
4. Hacer columnas NOT NULL
5. Eventualmente deprecar `home_team` y `away_team` (mantener por compatibilidad)

### 2. Domain Services

#### ExternalIdMapper (Extensión)

```python
# Ya existe, solo agregar soporte para EntityType.TEAM

class EntityType(str, Enum):
    TEAM = "team"      # ← NUEVO
    LEAGUE = "league"
    MATCH = "match"

# Todos los métodos existentes funcionan automáticamente:
# - get_internal_id(EntityType.TEAM, DataSource.API_FOOTBALL, external_id)
# - create_mapping(EntityType.TEAM, ...)
# - get_all_mappings(EntityType.TEAM, internal_id)
```

**Métodos Nuevos Necesarios:**

```python
async def get_or_create_team_mapping(
    self,
    source: DataSource,
    external_id: str,
    team_name: str,
    season: int
) -> UUID:
    """
    Obtener o crear mapping de equipo.
    
    Si el mapping existe, retorna el internal_team_id.
    Si no existe, genera nuevo UUID y crea el mapping.
    
    Args:
        source: Fuente de datos
        external_id: ID externo del equipo
        team_name: Nombre del equipo (se normalizará automáticamente)
        season: Temporada
    
    Returns:
        internal_team_id (UUID)
    """
    pass

async def find_team_by_normalized_name(
    self,
    normalized_name: str,
    season: int
) -> Optional[UUID]:
    """
    Buscar equipo por nombre normalizado.
    
    Útil para migración y fallback cuando no hay external_id.
    
    Args:
        normalized_name: Nombre normalizado del equipo
        season: Temporada
    
    Returns:
        internal_team_id o None
    """
    pass
```



#### TeamStatisticsService (Refactorización)

**API Actual (Deprecar):**
```python
async def get_season_statistics(
    self,
    team_name: str,  # ← String
    league_id: UUID,
    reference_date: datetime
) -> TeamSeasonStatistics:
    pass
```

**Nueva API:**
```python
async def get_season_statistics(
    self,
    internal_team_id: UUID,  # ← UUID
    league_id: UUID,
    reference_date: datetime
) -> TeamSeasonStatistics:
    """
    Calcular estadísticas de temporada usando internal_team_id.
    
    Query simplificado:
    - WHERE home_team_id = internal_team_id (en lugar de home_team_normalized)
    - WHERE away_team_id = internal_team_id (en lugar de away_team_normalized)
    - No necesita buscar en team_mapping
    - No necesita normalizar nombres
    """
    pass

async def get_season_statistics_by_name(
    self,
    team_name: str,
    league_id: UUID,
    reference_date: datetime,
    season: int
) -> TeamSeasonStatistics:
    """
    DEPRECATED: Usar get_season_statistics() con UUID.
    
    Método de compatibilidad que busca el UUID y llama al método principal.
    Se eliminará en versión futura.
    """
    # 1. Buscar UUID en team_external_mappings
    internal_team_id = await self._find_team_id_by_name(team_name, season)
    
    if not internal_team_id:
        raise ValueError(f"Team not found: {team_name}")
    
    # 2. Llamar método principal
    return await self.get_season_statistics(internal_team_id, league_id, reference_date)
```

**Cambios en Queries:**

```python
# ANTES (usando nombres)
query = text("""
    SELECT * FROM matches
    WHERE home_team_normalized = :team_normalized
    AND league_id = ANY(:league_ids)
    AND fecha < :reference_date
    AND status = 'FT'
""")

# DESPUÉS (usando UUIDs)
query = text("""
    SELECT * FROM matches
    WHERE home_team_id = :internal_team_id
    AND league_id = ANY(:league_ids)
    AND fecha < :reference_date
    AND status = 'FT'
""")
```

**Beneficios:**
- Queries más simples y rápidos (índice UUID vs LIKE sobre strings)
- No necesita lógica de normalización
- No necesita buscar en team_mapping
- Encuentra todos los partidos históricos correctamente

### 3. Infrastructure Layer

#### ExternalIdMappingRepository (Extensión)

El repositorio existente ya soporta múltiples entity types mediante `_get_table_name()`:

```python
def _get_table_name(self, entity_type: str) -> str:
    """Obtener nombre de tabla según tipo de entidad."""
    return f"{entity_type}_external_mappings"
    # EntityType.TEAM → "team_external_mappings"
```

**Métodos Nuevos Necesarios:**

```python
async def get_or_create_team_mapping(
    self,
    source: str,
    external_id: str,
    team_name: str,
    season: int
) -> UUID:
    """
    Implementación de get_or_create para equipos.
    
    1. Buscar mapping existente por (source, external_id, season)
    2. Si existe, retornar internal_team_id
    3. Si no existe:
       a. Generar nuevo UUID
       b. Normalizar team_name
       c. Insertar mapping
       d. Retornar UUID
    """
    pass

async def find_team_by_normalized_name(
    self,
    normalized_name: str,
    season: int
) -> Optional[UUID]:
    """
    Buscar equipo por nombre normalizado.
    
    Query:
    SELECT internal_team_id
    FROM team_external_mappings
    WHERE team_name_normalized = :normalized_name
    AND season = :season
    LIMIT 1
    """
    pass

async def get_team_mappings_by_season(
    self,
    season: int
) -> List[Dict]:
    """
    Obtener todos los mappings de una temporada.
    
    Útil para validación y reportes.
    """
    pass
```



### 4. Application Layer (Use Cases)

#### SyncFixturesUseCase (Modificación)

```python
async def sync_fixture_from_api_football(
    self,
    fixture_data: dict
) -> UUID:
    """
    Sincronizar fixture de API-Football.
    
    Flujo:
    1. Extraer datos de equipos del fixture
    2. Obtener/crear mappings de equipos
    3. Crear/actualizar match con team_ids
    4. Crear mapping de match
    """
    # Extraer datos
    home_team_external_id = fixture_data['teams']['home']['id']
    home_team_name = fixture_data['teams']['home']['name']
    away_team_external_id = fixture_data['teams']['away']['id']
    away_team_name = fixture_data['teams']['away']['name']
    season = fixture_data['league']['season']
    
    # Obtener/crear mappings de equipos
    home_team_id = await self.external_id_mapper.get_or_create_team_mapping(
        source=DataSource.API_FOOTBALL,
        external_id=str(home_team_external_id),
        team_name=home_team_name,
        season=season
    )
    
    away_team_id = await self.external_id_mapper.get_or_create_team_mapping(
        source=DataSource.API_FOOTBALL,
        external_id=str(away_team_external_id),
        team_name=away_team_name,
        season=season
    )
    
    # Crear/actualizar match
    match_id = await self._create_or_update_match(
        fixture_data=fixture_data,
        home_team_id=home_team_id,
        away_team_id=away_team_id
    )
    
    return match_id
```

### 5. Migration Scripts

#### migrate_teams_to_uuids.py

```python
"""
Script de migración de equipos a UUIDs.

Fases:
1. Crear tabla team_external_mappings
2. Agregar columnas a matches
3. Extraer equipos únicos
4. Crear mappings legacy
5. Actualizar matches con team_ids
6. Validar integridad
"""

async def main():
    # Fase 1: Schema
    await create_team_mappings_table()
    await add_team_id_columns_to_matches()
    
    # Fase 2: Extraer equipos únicos
    unique_teams = await extract_unique_teams()
    logger.info(f"Found {len(unique_teams)} unique teams")
    
    # Fase 3: Crear mappings
    mappings_created = 0
    for team_name in unique_teams:
        internal_team_id = uuid4()
        normalized_name = normalize_name(team_name)
        
        await create_team_mapping(
            internal_team_id=internal_team_id,
            source='legacy',
            external_id=normalized_name,
            team_name=team_name,
            team_name_normalized=normalized_name,
            season=2024  # Usar temporada actual o detectar
        )
        mappings_created += 1
    
    logger.info(f"Created {mappings_created} team mappings")
    
    # Fase 4: Actualizar matches
    matches_updated = await update_matches_with_team_ids()
    logger.info(f"Updated {matches_updated} matches")
    
    # Fase 5: Validar
    validation_errors = await validate_migration()
    if validation_errors:
        logger.error(f"Validation failed: {validation_errors}")
    else:
        logger.info("Migration completed successfully")
```

#### validate_team_migration.py

```python
"""
Script de validación de migración.

Validaciones:
1. Todos los matches tienen team_ids no nulos
2. Todos los team_ids existen en team_external_mappings
3. No hay mappings duplicados
4. Conteos coinciden (equipos únicos en nombres vs UUIDs)
"""

async def validate_migration() -> List[str]:
    errors = []
    
    # 1. Matches sin team_ids
    null_team_ids = await check_null_team_ids()
    if null_team_ids:
        errors.append(f"{null_team_ids} matches without team_ids")
    
    # 2. Team_ids huérfanos
    orphan_ids = await check_orphan_team_ids()
    if orphan_ids:
        errors.append(f"{len(orphan_ids)} orphan team_ids: {orphan_ids}")
    
    # 3. Mappings duplicados
    duplicates = await check_duplicate_mappings()
    if duplicates:
        errors.append(f"{len(duplicates)} duplicate mappings")
    
    # 4. Conteos
    name_count = await count_unique_team_names()
    uuid_count = await count_unique_team_uuids()
    if name_count != uuid_count:
        errors.append(f"Count mismatch: {name_count} names vs {uuid_count} UUIDs")
    
    return errors
```



## Data Models

### Team External Mapping

```python
from dataclasses import dataclass
from uuid import UUID
from datetime import datetime

@dataclass
class TeamExternalMapping:
    """Mapeo entre internal_team_id y ID externo."""
    
    internal_team_id: UUID
    source: str  # 'api_football', 'the_odds_api', 'legacy'
    external_id: str
    team_name: str
    team_name_normalized: str
    season: int
    created_at: datetime
    updated_at: datetime
    
    def __post_init__(self):
        """Validar datos."""
        if not self.internal_team_id:
            raise ValueError("internal_team_id is required")
        if not self.source:
            raise ValueError("source is required")
        if not self.external_id:
            raise ValueError("external_id is required")
        if not self.team_name:
            raise ValueError("team_name is required")
        if self.season < 2000 or self.season > 2100:
            raise ValueError(f"Invalid season: {self.season}")
```

### Match (Modificación)

```python
@dataclass
class Match:
    """Entidad de partido (modificada)."""
    
    id: UUID
    league_id: UUID
    fecha: datetime
    
    # NUEVO: Referencias UUID a equipos
    home_team_id: Optional[UUID]  # Nullable durante migración
    away_team_id: Optional[UUID]  # Nullable durante migración
    
    # LEGACY: Mantener durante migración
    home_team: str
    away_team: str
    home_team_normalized: str
    away_team_normalized: str
    
    # Otros campos...
    home_goals: Optional[int]
    away_goals: Optional[int]
    status: str
```

### TeamSeasonStatistics (Sin cambios en estructura)

```python
@dataclass
class TeamSeasonStatistics:
    """Estadísticas de temporada de un equipo."""
    
    team_name: str  # Mantener para display
    league_id: UUID
    
    # Home stats
    avg_home_goals_scored: Optional[float]
    avg_home_goals_conceded: Optional[float]
    avg_home_xg: Optional[float]
    avg_home_xga: Optional[float]
    home_matches_count: int
    
    # Away stats
    avg_away_goals_scored: Optional[float]
    avg_away_goals_conceded: Optional[float]
    avg_away_xg: Optional[float]
    avg_away_xga: Optional[float]
    away_matches_count: int
```

Nota: La estructura no cambia, pero el método para obtenerla ahora usa `internal_team_id` en lugar de `team_name`.



## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: UUID Generation for New Mappings

*For any* team mapping creation request (from migration, API-Football sync, or any other source), when a mapping does not already exist for that (source, external_id, season) combination, the system should generate a new valid UUID and use it consistently as the internal_team_id.

**Validates: Requirements 0.2, 3.3, 4.3, 6.2**

### Property 2: Multiple Source Mappings

*For any* internal_team_id, the system should allow multiple mappings to different sources (api_football, the_odds_api, legacy) where each mapping has a unique (source, external_id, season) combination.

**Validates: Requirements 0.3, 4.5**

### Property 3: Season Support in Mappings

*For any* team, the system should allow multiple mappings with different season values, enabling teams that change leagues or names between seasons to maintain separate mappings per season.

**Validates: Requirements 0.4**

### Property 4: Mapping Creation with Complete Data

*For any* team mapping creation (whether from migration or sync), the created mapping should contain all required fields: internal_team_id (UUID), source, external_id, team_name, team_name_normalized, and season.

**Validates: Requirements 3.4, 6.3**

### Property 5: Name Normalization Consistency

*For any* team name being stored in a mapping, the team_name_normalized field should equal the result of applying normalize_name() to the team_name field.

**Validates: Requirements 3.2, 6.5**

### Property 6: Match Team ID Population

*For any* match record after migration, both home_team_id and away_team_id should be populated with valid UUIDs that correspond to mappings in team_external_mappings.

**Validates: Requirements 3.5, 3.6**

### Property 7: ExternalIdMapper Team Support

*For any* operation supported by ExternalIdMapper (get_internal_id, get_external_id, create_mapping, get_all_mappings), when called with EntityType.TEAM, the operation should execute successfully and query/modify the team_external_mappings table.

**Validates: Requirements 4.1, 4.2**

### Property 8: Duplicate Prevention

*For any* attempt to create a mapping with a (source, external_id, season) combination that already exists, the system should reject the creation and maintain the existing mapping unchanged.

**Validates: Requirements 4.4**

### Property 9: TeamStatisticsService Query Efficiency

*For any* query in TeamStatisticsService after migration, when searching for matches involving a team, the query should use home_team_id and away_team_id columns with UUID equality comparisons rather than home_team_normalized and away_team_normalized with string matching.

**Validates: Requirements 5.3**

### Property 10: Sync Service Mapping Verification

*For any* fixture being synchronized from API-Football, before creating or updating the match record, the sync service should verify or create team mappings for both home and away teams using ExternalIdMapper.

**Validates: Requirements 6.1, 6.4**

### Property 11: Migration Dual-Write Consistency

*For any* match record updated during migration, both the legacy columns (home_team, away_team) and new columns (home_team_id, away_team_id) should be updated together to maintain consistency between the two systems.

**Validates: Requirements 7.4**

### Property 12: Fallback Query Logic

*For any* service querying matches during the migration phase, when home_team_id or away_team_id is NULL, the service should fall back to using home_team_normalized and away_team_normalized for the query.

**Validates: Requirements 7.3**

### Property 13: Referential Integrity Validation

*For any* team_id value present in the matches table (home_team_id or away_team_id), there should exist at least one corresponding record in team_external_mappings with that internal_team_id.

**Validates: Requirements 8.2**

### Property 14: Unique Team ID per Normalized Name

*For any* unique normalized team name in a given season during migration, exactly one internal_team_id should be generated and used consistently across all matches involving that team.

**Validates: Requirements 3.1, 3.3**



## Error Handling

### 1. Migration Errors

**Scenario:** Team name cannot be mapped during migration

**Handling:**
```python
try:
    internal_team_id = await create_team_mapping(team_name)
except Exception as e:
    logger.error(f"Failed to map team '{team_name}': {e}")
    # Continue with other teams, don't fail entire migration
    error_log.append({
        'team_name': team_name,
        'error': str(e),
        'timestamp': datetime.now()
    })
    continue
```

**Recovery:** Manual review of error log and creation of mappings for failed teams

### 2. Duplicate Mapping Attempts

**Scenario:** Attempting to create mapping that violates UNIQUE constraint

**Handling:**
```python
try:
    await create_mapping(source, external_id, season, ...)
except IntegrityError as e:
    if 'unique constraint' in str(e).lower():
        # Mapping already exists, fetch and return existing
        existing_id = await get_internal_id(source, external_id, season)
        logger.info(f"Mapping already exists: {existing_id}")
        return existing_id
    else:
        raise
```

**Recovery:** Use existing mapping instead of creating duplicate

### 3. Orphan Team IDs

**Scenario:** Match references team_id that doesn't exist in mappings

**Handling:**
```python
# During validation
orphan_ids = await find_orphan_team_ids()
if orphan_ids:
    logger.error(f"Found {len(orphan_ids)} orphan team IDs")
    for team_id in orphan_ids:
        # Attempt to reconstruct mapping from match data
        team_name = await get_team_name_from_matches(team_id)
        if team_name:
            await create_legacy_mapping(team_id, team_name)
        else:
            # Cannot recover, flag for manual intervention
            logger.critical(f"Cannot recover orphan team_id: {team_id}")
```

**Recovery:** Reconstruct mappings from match data or manual intervention

### 4. ExternalIdMapper Failures

**Scenario:** ExternalIdMapper cannot find or create team mapping

**Handling:**
```python
try:
    team_id = await mapper.get_or_create_team_mapping(...)
except Exception as e:
    logger.error(f"ExternalIdMapper failed: {e}")
    # Fallback to legacy name-based lookup
    team_id = await fallback_find_by_name(team_name, season)
    if not team_id:
        # Cannot proceed, skip this match
        logger.error(f"Cannot sync match without team mapping")
        return None
```

**Recovery:** Fallback to name-based lookup, skip match if all methods fail

### 5. TeamStatisticsService Query Failures

**Scenario:** Query fails because team_id is NULL during migration

**Handling:**
```python
async def get_season_statistics(self, internal_team_id, ...):
    if internal_team_id is None:
        raise ValueError("internal_team_id cannot be None")
    
    try:
        # Try UUID-based query
        results = await query_by_team_id(internal_team_id)
    except Exception as e:
        logger.error(f"UUID query failed: {e}")
        # During migration, fallback to deprecated method
        if self.migration_mode:
            team_name = await get_team_name_from_mapping(internal_team_id)
            results = await query_by_team_name(team_name)
        else:
            raise
    
    return results
```

**Recovery:** Fallback to name-based queries during migration phase

### 6. Validation Failures

**Scenario:** Post-migration validation detects inconsistencies

**Handling:**
```python
validation_errors = await validate_migration()

if validation_errors:
    logger.error("Migration validation failed")
    
    # Categorize errors
    critical_errors = [e for e in validation_errors if e.severity == 'critical']
    warnings = [e for e in validation_errors if e.severity == 'warning']
    
    if critical_errors:
        # Rollback migration
        logger.critical("Critical errors found, initiating rollback")
        await rollback_migration()
        raise MigrationError(f"Critical errors: {critical_errors}")
    else:
        # Log warnings but allow migration to proceed
        logger.warning(f"Migration completed with warnings: {warnings}")
```

**Recovery:** Rollback for critical errors, manual review for warnings



## Testing Strategy

### Dual Testing Approach

This feature requires both unit tests and property-based tests for comprehensive coverage:

- **Unit tests:** Verify specific examples, edge cases, schema changes, and integration points
- **Property tests:** Verify universal properties across all inputs using randomized data

### Unit Testing

**Focus Areas:**

1. **Schema Validation (Examples)**
   - Verify team_external_mappings table exists with correct columns
   - Verify PRIMARY KEY constraint on (internal_team_id, source, season)
   - Verify UNIQUE constraint on (source, external_id, season)
   - Verify indexes exist on team_name_normalized, internal_team_id
   - Verify matches table has home_team_id and away_team_id columns

2. **Migration Script (Examples)**
   - Test migration with small dataset (10 matches, 5 teams)
   - Test error handling when team name cannot be mapped
   - Test statistics reporting (mappings created, matches updated)
   - Test idempotency (running migration twice produces same result)

3. **Integration Points (Examples)**
   - Test SyncFixturesUseCase creates team mappings before match
   - Test TeamStatisticsService deprecated method calls new method
   - Test fallback logic when team_id is NULL

4. **Edge Cases**
   - Empty team name handling
   - Very long team names (>255 chars)
   - Special characters in team names
   - NULL values in legacy data
   - Matches with same team as home and away

### Property-Based Testing

**Configuration:**
- Library: Hypothesis (Python)
- Minimum iterations: 100 per property
- Tag format: `# Feature: team-id-migration, Property {N}: {description}`

**Property Tests:**

1. **Property 1: UUID Generation**
```python
@given(
    source=st.sampled_from(['api_football', 'the_odds_api', 'legacy']),
    external_id=st.text(min_size=1, max_size=100),
    team_name=st.text(min_size=1, max_size=255),
    season=st.integers(min_value=2000, max_value=2100)
)
@settings(max_examples=100)
async def test_uuid_generation_for_new_mappings(source, external_id, team_name, season):
    """
    Feature: team-id-migration, Property 1: UUID Generation for New Mappings
    
    For any team mapping creation request, when a mapping does not exist,
    the system should generate a new valid UUID.
    """
    # Ensure mapping doesn't exist
    await delete_mapping_if_exists(source, external_id, season)
    
    # Create mapping
    team_id = await mapper.get_or_create_team_mapping(
        source=source,
        external_id=external_id,
        team_name=team_name,
        season=season
    )
    
    # Verify UUID is valid
    assert isinstance(team_id, UUID)
    assert team_id.version == 4  # UUID4
    
    # Verify consistency: calling again returns same UUID
    team_id_2 = await mapper.get_or_create_team_mapping(
        source=source,
        external_id=external_id,
        team_name=team_name,
        season=season
    )
    assert team_id == team_id_2
```

2. **Property 2: Multiple Source Mappings**
```python
@given(
    internal_team_id=st.uuids(),
    sources=st.lists(
        st.sampled_from(['api_football', 'the_odds_api', 'legacy']),
        min_size=2,
        max_size=3,
        unique=True
    ),
    external_ids=st.lists(st.text(min_size=1), min_size=2, max_size=3),
    season=st.integers(min_value=2000, max_value=2100)
)
@settings(max_examples=100)
async def test_multiple_source_mappings(internal_team_id, sources, external_ids, season):
    """
    Feature: team-id-migration, Property 2: Multiple Source Mappings
    
    For any internal_team_id, the system should allow multiple mappings
    to different sources.
    """
    # Create mappings for same team across different sources
    for source, external_id in zip(sources, external_ids):
        await mapper.create_mapping(
            entity_type=EntityType.TEAM,
            source=source,
            internal_id=internal_team_id,
            external_id=external_id,
            team_name=f"Team {internal_team_id}",
            season=season
        )
    
    # Verify all mappings exist
    all_mappings = await mapper.get_all_mappings(
        entity_type=EntityType.TEAM,
        internal_id=internal_team_id
    )
    
    assert len(all_mappings) >= len(sources)
    for source in sources:
        assert source in all_mappings
```

3. **Property 5: Name Normalization Consistency**
```python
@given(
    team_name=st.text(min_size=1, max_size=255)
)
@settings(max_examples=100)
async def test_name_normalization_consistency(team_name):
    """
    Feature: team-id-migration, Property 5: Name Normalization Consistency
    
    For any team name, the team_name_normalized field should equal
    normalize_name(team_name).
    """
    # Create mapping
    team_id = await mapper.get_or_create_team_mapping(
        source='test',
        external_id=str(uuid4()),
        team_name=team_name,
        season=2024
    )
    
    # Fetch mapping
    mapping = await repository.get_mapping(team_id, 'test', 2024)
    
    # Verify normalization
    expected_normalized = normalize_name(team_name)
    assert mapping.team_name_normalized == expected_normalized
```

4. **Property 8: Duplicate Prevention**
```python
@given(
    source=st.sampled_from(['api_football', 'the_odds_api']),
    external_id=st.text(min_size=1, max_size=100),
    season=st.integers(min_value=2000, max_value=2100),
    team_name_1=st.text(min_size=1, max_size=255),
    team_name_2=st.text(min_size=1, max_size=255)
)
@settings(max_examples=100)
async def test_duplicate_prevention(source, external_id, season, team_name_1, team_name_2):
    """
    Feature: team-id-migration, Property 8: Duplicate Prevention
    
    For any attempt to create a mapping with existing (source, external_id, season),
    the system should reject the creation.
    """
    # Create first mapping
    team_id_1 = await mapper.get_or_create_team_mapping(
        source=source,
        external_id=external_id,
        team_name=team_name_1,
        season=season
    )
    
    # Attempt to create duplicate with different name
    team_id_2 = await mapper.get_or_create_team_mapping(
        source=source,
        external_id=external_id,
        team_name=team_name_2,  # Different name
        season=season
    )
    
    # Should return same UUID, not create new mapping
    assert team_id_1 == team_id_2
    
    # Verify only one mapping exists
    count = await count_mappings(source, external_id, season)
    assert count == 1
```

5. **Property 13: Referential Integrity**
```python
@given(
    matches=st.lists(
        st.tuples(
            st.uuids(),  # home_team_id
            st.uuids()   # away_team_id
        ),
        min_size=1,
        max_size=50
    )
)
@settings(max_examples=100)
async def test_referential_integrity(matches):
    """
    Feature: team-id-migration, Property 13: Referential Integrity Validation
    
    For any team_id in matches table, there should exist a corresponding
    record in team_external_mappings.
    """
    # Create mappings for all team IDs
    all_team_ids = set()
    for home_id, away_id in matches:
        all_team_ids.add(home_id)
        all_team_ids.add(away_id)
    
    for team_id in all_team_ids:
        await create_test_mapping(team_id)
    
    # Create matches
    for home_id, away_id in matches:
        await create_test_match(home_team_id=home_id, away_team_id=away_id)
    
    # Validate referential integrity
    orphan_ids = await find_orphan_team_ids()
    assert len(orphan_ids) == 0
```

### Test Coverage Goals

- **Unit tests:** 80%+ code coverage
- **Property tests:** 100% of correctness properties implemented
- **Integration tests:** All critical paths (sync, migration, queries)
- **Performance tests:** Query performance comparison (names vs UUIDs)



## Migration Strategy

### Phase 1: Preparation (No Downtime)

**Duration:** 1-2 hours

**Steps:**

1. **Backup Database**
```bash
pg_dump -h localhost -U postgres sports_betting > backup_pre_migration.sql
```

2. **Create team_external_mappings Table**
```sql
-- Execute DDL from schema section
CREATE TABLE team_external_mappings (...);
CREATE INDEX ...;
```

3. **Add Columns to matches Table**
```sql
ALTER TABLE matches ADD COLUMN home_team_id UUID;
ALTER TABLE matches ADD COLUMN away_team_id UUID;
CREATE INDEX idx_matches_home_team_id ON matches(home_team_id);
CREATE INDEX idx_matches_away_team_id ON matches(away_team_id);
```

4. **Deploy Code Changes (Backward Compatible)**
   - ExternalIdMapper with EntityType.TEAM support
   - New repository methods
   - TeamStatisticsService with both old and new methods
   - Sync services with dual-write logic

**Validation:**
- Schema changes applied successfully
- No errors in application logs
- Existing functionality still works



### Phase 2: Data Migration (Minimal Downtime)

**Duration:** 2-4 hours (depending on data volume)

**Steps:**

1. **Run Migration Script**
```bash
py migrate_teams_to_uuids.py --dry-run  # Test first
py migrate_teams_to_uuids.py            # Execute
```

2. **Migration Script Logic**
```python
async def migrate():
    # Step 1: Extract unique teams
    unique_teams = await extract_unique_teams()
    logger.info(f"Found {len(unique_teams)} unique teams")
    
    # Step 2: Create mappings
    team_id_map = {}
    for team_name in unique_teams:
        normalized = normalize_name(team_name)
        team_id = uuid4()
        
        await create_team_mapping(
            internal_team_id=team_id,
            source='legacy',
            external_id=normalized,
            team_name=team_name,
            team_name_normalized=normalized,
            season=2024
        )
        
        team_id_map[normalized] = team_id
    
    # Step 3: Update matches in batches
    batch_size = 1000
    total_matches = await count_matches()
    
    for offset in range(0, total_matches, batch_size):
        matches = await fetch_matches_batch(offset, batch_size)
        
        for match in matches:
            home_normalized = normalize_name(match.home_team)
            away_normalized = normalize_name(match.away_team)
            
            home_team_id = team_id_map.get(home_normalized)
            away_team_id = team_id_map.get(away_normalized)
            
            if home_team_id and away_team_id:
                await update_match_team_ids(
                    match.id,
                    home_team_id,
                    away_team_id
                )
            else:
                logger.error(f"Cannot map match {match.id}")
        
        logger.info(f"Processed {offset + len(matches)}/{total_matches}")
    
    # Step 4: Report statistics
    stats = {
        'unique_teams': len(unique_teams),
        'mappings_created': len(team_id_map),
        'matches_updated': await count_matches_with_team_ids(),
        'matches_failed': await count_matches_without_team_ids()
    }
    
    logger.info(f"Migration complete: {stats}")
    return stats
```

**Validation:**
```bash
py validate_team_migration.py
```

Expected output:
```
✓ All matches have team_ids
✓ No orphan team_ids
✓ No duplicate mappings
✓ Count match: 200 unique teams
✓ Migration successful
```



### Phase 3: Validation and Testing (No Downtime)

**Duration:** 1-2 hours

**Steps:**

1. **Run Validation Script**
```bash
py validate_team_migration.py --verbose
```

2. **Manual Spot Checks**
```sql
-- Check random matches
SELECT 
    m.id,
    m.home_team,
    m.away_team,
    m.home_team_id,
    m.away_team_id,
    ht.team_name as home_mapping,
    at.team_name as away_mapping
FROM matches m
LEFT JOIN team_external_mappings ht ON m.home_team_id = ht.internal_team_id
LEFT JOIN team_external_mappings at ON m.away_team_id = at.internal_team_id
ORDER BY RANDOM()
LIMIT 10;
```

3. **Test TeamStatisticsService**
```python
# Test with known team
team_id = await mapper.find_team_by_normalized_name('torino', 2024)
stats = await team_stats_service.get_season_statistics(
    internal_team_id=team_id,
    league_id=serie_a_id,
    reference_date=datetime.now()
)
print(f"Torino stats: {stats}")
```

4. **Test Sync Flow**
```bash
# Sync new fixtures to verify team mapping creation
py cli.py sync --league serie-a --days 7
```

**Validation:**
- All validation checks pass
- Spot checks show correct mappings
- TeamStatisticsService returns expected results
- New syncs create team mappings correctly

### Phase 4: Finalization (Minimal Downtime)

**Duration:** 30 minutes

**Steps:**

1. **Make team_id Columns NOT NULL**
```sql
-- Only after validation passes
ALTER TABLE matches ALTER COLUMN home_team_id SET NOT NULL;
ALTER TABLE matches ALTER COLUMN away_team_id SET NOT NULL;
```

2. **Update Application Code**
   - Remove fallback logic from TeamStatisticsService
   - Remove deprecated methods (mark for future removal)
   - Update all queries to use team_ids

3. **Deploy Final Version**
```bash
git tag v2.0.0-team-uuid-migration
git push origin v2.0.0-team-uuid-migration
```

4. **Update Documentation**
   - Update data-sync-rules.md with team mapping examples
   - Update API documentation
   - Create migration runbook

**Validation:**
- Application starts without errors
- All workflows function correctly
- Performance improvements visible in logs



### Rollback Plan

**If migration fails in Phase 2:**

1. **Stop Migration Script**
```bash
# Ctrl+C or kill process
```

2. **Restore from Backup**
```bash
# Drop modified tables
psql -h localhost -U postgres sports_betting -c "DROP TABLE IF EXISTS team_external_mappings CASCADE;"
psql -h localhost -U postgres sports_betting -c "ALTER TABLE matches DROP COLUMN IF EXISTS home_team_id;"
psql -h localhost -U postgres sports_betting -c "ALTER TABLE matches DROP COLUMN IF EXISTS away_team_id;"

# Restore backup
psql -h localhost -U postgres sports_betting < backup_pre_migration.sql
```

3. **Revert Code Changes**
```bash
git revert <migration-commit>
git push origin main
```

4. **Verify System**
```bash
py cli.py predict --high-confidence  # Test workflow
```

**If issues found in Phase 3:**

1. **Keep Schema Changes** (already applied)
2. **Fix Data Issues**
```python
# Re-run migration for specific teams
py fix_team_mappings.py --teams "Torino,Inter,Roma"
```

3. **Re-validate**
```bash
py validate_team_migration.py
```

**If issues found in Phase 4:**

1. **Revert NOT NULL Constraints**
```sql
ALTER TABLE matches ALTER COLUMN home_team_id DROP NOT NULL;
ALTER TABLE matches ALTER COLUMN away_team_id DROP NOT NULL;
```

2. **Re-enable Fallback Logic**
   - Restore deprecated methods
   - Re-enable name-based queries

3. **Investigate and Fix**
   - Identify root cause
   - Fix data or code
   - Re-run Phase 3 validation

### Post-Migration Monitoring

**Metrics to Monitor:**

1. **Query Performance**
```sql
-- Compare query times before/after
EXPLAIN ANALYZE
SELECT * FROM matches
WHERE home_team_id = '<uuid>';
```

2. **Error Rates**
   - TeamStatisticsService errors
   - Sync service errors
   - Validation script errors

3. **Data Quality**
```bash
# Run daily for first week
py validate_team_migration.py --daily-check
```

4. **Application Logs**
   - Search for "team_id" errors
   - Search for "mapping not found" warnings

**Success Criteria:**

- ✓ Zero validation errors
- ✓ Query performance improved (>50% faster)
- ✓ No increase in error rates
- ✓ All workflows functioning normally
- ✓ New syncs creating mappings correctly



## API Changes

### ExternalIdMapper

**New Methods:**

```python
async def get_or_create_team_mapping(
    self,
    source: DataSource,
    external_id: str,
    team_name: str,
    season: int
) -> UUID:
    """
    Get existing or create new team mapping.
    
    Args:
        source: Data source (API_FOOTBALL, THE_ODDS_API, etc.)
        external_id: External ID from source
        team_name: Team name from source
        season: Season year
    
    Returns:
        internal_team_id (UUID)
    
    Example:
        team_id = await mapper.get_or_create_team_mapping(
            source=DataSource.API_FOOTBALL,
            external_id="489",
            team_name="Torino",
            season=2024
        )
    """
    pass

async def find_team_by_normalized_name(
    self,
    normalized_name: str,
    season: int
) -> Optional[UUID]:
    """
    Find team by normalized name.
    
    Args:
        normalized_name: Normalized team name
        season: Season year
    
    Returns:
        internal_team_id or None
    
    Example:
        team_id = await mapper.find_team_by_normalized_name(
            normalized_name="torino",
            season=2024
        )
    """
    pass
```

### TeamStatisticsService

**Modified Methods:**

```python
# NEW SIGNATURE (Primary)
async def get_season_statistics(
    self,
    internal_team_id: UUID,  # Changed from team_name: str
    league_id: UUID,
    reference_date: datetime
) -> TeamSeasonStatistics:
    """
    Calculate season statistics using internal_team_id.
    
    Args:
        internal_team_id: UUID of the team
        league_id: UUID of the league
        reference_date: Only consider matches before this date
    
    Returns:
        TeamSeasonStatistics
    
    Example:
        stats = await service.get_season_statistics(
            internal_team_id=UUID('...'),
            league_id=UUID('...'),
            reference_date=datetime.now()
        )
    """
    pass

async def get_recent_form(
    self,
    internal_team_id: UUID,  # Changed from team_name: str
    league_id: UUID,
    reference_date: datetime
) -> TeamRecentForm:
    """
    Calculate recent form using internal_team_id.
    
    Args:
        internal_team_id: UUID of the team
        league_id: UUID of the league
        reference_date: Only consider matches before this date
    
    Returns:
        TeamRecentForm
    
    Example:
        form = await service.get_recent_form(
            internal_team_id=UUID('...'),
            league_id=UUID('...'),
            reference_date=datetime.now()
        )
    """
    pass

# DEPRECATED (Backward Compatibility)
@deprecated("Use get_season_statistics(internal_team_id, ...) instead")
async def get_season_statistics_by_name(
    self,
    team_name: str,
    league_id: UUID,
    reference_date: datetime,
    season: int
) -> TeamSeasonStatistics:
    """
    DEPRECATED: Calculate season statistics using team name.
    
    This method will be removed in v3.0.0.
    Use get_season_statistics(internal_team_id, ...) instead.
    """
    pass
```

### SyncFixturesUseCase

**Modified Method:**

```python
async def sync_fixture_from_api_football(
    self,
    fixture_data: dict
) -> UUID:
    """
    Sync fixture from API-Football.
    
    NOW INCLUDES: Team mapping creation before match creation
    
    Args:
        fixture_data: Fixture data from API-Football
    
    Returns:
        match_id (UUID)
    
    Example:
        match_id = await use_case.sync_fixture_from_api_football({
            'fixture': {'id': 12345, ...},
            'teams': {
                'home': {'id': 489, 'name': 'Torino'},
                'away': {'id': 497, 'name': 'AS Roma'}
            },
            'league': {'season': 2024, ...}
        })
    """
    # NEW: Create team mappings first
    home_team_id = await self.mapper.get_or_create_team_mapping(...)
    away_team_id = await self.mapper.get_or_create_team_mapping(...)
    
    # Then create/update match with team_ids
    match_id = await self._create_or_update_match(
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        ...
    )
    
    return match_id
```

### Breaking Changes

**For External Consumers:**

1. **TeamStatisticsService.get_season_statistics()**
   - **Before:** `get_season_statistics(team_name: str, ...)`
   - **After:** `get_season_statistics(internal_team_id: UUID, ...)`
   - **Migration:** Use `find_team_by_normalized_name()` to get UUID first

2. **TeamStatisticsService.get_recent_form()**
   - **Before:** `get_recent_form(team_name: str, ...)`
   - **After:** `get_recent_form(internal_team_id: UUID, ...)`
   - **Migration:** Use `find_team_by_normalized_name()` to get UUID first

**Backward Compatibility:**

- Deprecated methods available until v3.0.0
- Fallback logic during migration phase
- Clear deprecation warnings in logs

### Database Schema Changes

**New Table:**

```sql
team_external_mappings (
    internal_team_id UUID,
    source VARCHAR(50),
    external_id VARCHAR(100),
    team_name VARCHAR(255),
    team_name_normalized VARCHAR(255),
    season INTEGER,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    PRIMARY KEY (internal_team_id, source, season),
    UNIQUE (source, external_id, season)
)
```

**Modified Table:**

```sql
matches (
    -- Existing columns...
    home_team VARCHAR(255) NOT NULL,
    away_team VARCHAR(255) NOT NULL,
    
    -- NEW columns
    home_team_id UUID,  -- NULL during migration, NOT NULL after
    away_team_id UUID,  -- NULL during migration, NOT NULL after
    
    -- Existing columns...
)
```

