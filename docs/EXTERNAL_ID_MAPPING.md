# Sistema de Mapeo de IDs Externos

## Problema

Cada fuente de datos externa (API-Football, The Odds API, etc.) usa sus propios IDs para identificar equipos, ligas y partidos. Esto causa problemas:

- **Duplicados**: El mismo equipo aparece múltiples veces con diferentes IDs
- **Sincronización**: Difícil relacionar datos de diferentes fuentes
- **Mantenimiento**: Código frágil que depende de nombres de equipos

## Solución

Sistema de mapeo centralizado que relaciona IDs internos (UUID) con IDs externos de cada fuente.

### Arquitectura

```
┌─────────────────────────────────────────────────────────────┐
│                    Sistema Interno                          │
│                                                              │
│  ┌──────────┐      ┌──────────┐      ┌──────────┐         │
│  │  Teams   │      │ Leagues  │      │ Matches  │         │
│  │  (UUID)  │      │  (UUID)  │      │  (UUID)  │         │
│  └────┬─────┘      └────┬─────┘      └────┬─────┘         │
│       │                 │                  │                │
│       └─────────────────┴──────────────────┘                │
│                         │                                   │
│              ┌──────────▼──────────┐                        │
│              │  External Mappings  │                        │
│              │                     │                        │
│              │  internal_id (UUID) │                        │
│              │  source (string)    │                        │
│              │  external_id (int)  │                        │
│              └──────────┬──────────┘                        │
│                         │                                   │
└─────────────────────────┼───────────────────────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        │                 │                 │
   ┌────▼────┐      ┌─────▼─────┐    ┌─────▼─────┐
   │   API   │      │   The     │    │  Futura   │
   │ Football│      │ Odds API  │    │  Fuente   │
   │         │      │           │    │           │
   │ ID: 140 │      │ ID: 2014  │    │ ID: ???   │
   └─────────┘      └───────────┘    └───────────┘
```

### Tablas de Base de Datos

#### team_external_mappings
```sql
CREATE TABLE team_external_mappings (
    id UUID PRIMARY KEY,
    internal_team_id UUID REFERENCES teams(id),
    source VARCHAR(50),  -- 'api_football', 'the_odds_api'
    external_id INTEGER,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(source, external_id),
    UNIQUE(internal_team_id, source)
);
```

#### league_external_mappings
```sql
CREATE TABLE league_external_mappings (
    id UUID PRIMARY KEY,
    internal_league_id UUID REFERENCES leagues(id),
    source VARCHAR(50),
    external_id INTEGER,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(source, external_id),
    UNIQUE(internal_league_id, source)
);
```

#### match_external_mappings
```sql
CREATE TABLE match_external_mappings (
    id UUID PRIMARY KEY,
    internal_match_id UUID REFERENCES matches(id),
    source VARCHAR(50),
    external_id BIGINT,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(source, external_id),
    UNIQUE(internal_match_id, source)
);
```

## Uso

### 1. Inicializar el Mapper

```python
from src.database_manager import DatabaseManager
from src.domain.services.external_id_mapper import (
    ExternalIdMapper, DataSource, EntityType
)
from src.infrastructure.database.external_id_mapping_repository import (
    ExternalIdMappingRepository
)

# Setup
db = DatabaseManager(db_config)
await db.initialize()

repository = ExternalIdMappingRepository(db)
mapper = ExternalIdMapper(repository)
```

### 2. Buscar ID Interno desde ID Externo

```python
# Recibimos datos de API-Football con league_id=140
internal_league_id = await mapper.get_internal_id(
    entity_type=EntityType.LEAGUE,
    source=DataSource.API_FOOTBALL,
    external_id=140
)

if internal_league_id:
    # Liga existe, actualizar datos
    await update_league(internal_league_id, data)
else:
    # Liga nueva, crear
    internal_league_id = await create_league(data)
    await mapper.create_mapping(
        entity_type=EntityType.LEAGUE,
        source=DataSource.API_FOOTBALL,
        internal_id=internal_league_id,
        external_id=140
    )
```

### 3. Buscar ID Externo desde ID Interno

```python
# Necesitamos consultar API-Football para un partido
api_football_id = await mapper.get_external_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    internal_id=match_uuid
)

if api_football_id:
    # Consultar API
    data = await api_client.get_match(api_football_id)
```

### 4. Crear Mapeos en Batch

```python
# Sincronizar múltiples equipos
mappings = [
    (team1_uuid, 50),  # Real Madrid
    (team2_uuid, 51),  # Barcelona
    (team3_uuid, 52),  # Atletico
]

count = await mapper.bulk_create_mappings(
    entity_type=EntityType.TEAM,
    source=DataSource.API_FOOTBALL,
    mappings=mappings
)

print(f"Creados {count} mapeos")
```

### 5. Obtener Todos los Mapeos de una Entidad

```python
# Ver todos los IDs externos de una liga
all_mappings = await mapper.get_all_mappings(
    entity_type=EntityType.LEAGUE,
    internal_id=league_uuid
)

# Resultado: {'api_football': 140, 'the_odds_api': 2014}
```

## Migración

### Paso 1: Ejecutar Migración SQL

```bash
py migrate_to_external_mappings.py
```

Esto:
- Crea las tablas de mapeo
- Migra external_ids existentes de leagues y matches
- Mantiene compatibilidad con código existente

### Paso 2: Actualizar Código Gradualmente

**Antes:**
```python
# Buscar liga por external_id directamente
query = text("SELECT * FROM leagues WHERE external_id = :ext_id")
result = await session.execute(query, {'ext_id': 140})
```

**Después:**
```python
# Usar mapper
internal_id = await mapper.get_internal_id(
    entity_type=EntityType.LEAGUE,
    source=DataSource.API_FOOTBALL,
    external_id=140
)

query = text("SELECT * FROM leagues WHERE id = :id")
result = await session.execute(query, {'id': str(internal_id)})
```

## Fuentes de Datos Soportadas

### Actuales
- `api_football`: API-Football (principal fuente de datos)
- `the_odds_api`: The Odds API (odds y líneas)

### Futuras
- `sofascore`: SofaScore (estadísticas detalladas)
- `fotmob`: FotMob (datos en vivo)
- `understat`: Understat (xG avanzado)

## Ventajas

1. **Flexibilidad**: Fácil agregar nuevas fuentes de datos
2. **Consistencia**: Un solo ID interno para cada entidad
3. **Trazabilidad**: Timestamps de creación/actualización
4. **Performance**: Índices optimizados para búsquedas
5. **Mantenibilidad**: Código más limpio y testeable

## Ejemplo Completo: Sincronización de Partido

```python
async def sync_match_from_api_football(api_data):
    """Sincronizar partido desde API-Football."""
    
    # 1. Buscar si el partido ya existe
    internal_match_id = await mapper.get_internal_id(
        entity_type=EntityType.MATCH,
        source=DataSource.API_FOOTBALL,
        external_id=api_data['fixture']['id']
    )
    
    if internal_match_id:
        # Partido existe, actualizar
        await update_match(internal_match_id, api_data)
    else:
        # Partido nuevo
        
        # 2. Resolver equipos
        home_team_id = await mapper.get_internal_id(
            entity_type=EntityType.TEAM,
            source=DataSource.API_FOOTBALL,
            external_id=api_data['teams']['home']['id']
        )
        
        away_team_id = await mapper.get_internal_id(
            entity_type=EntityType.TEAM,
            source=DataSource.API_FOOTBALL,
            external_id=api_data['teams']['away']['id']
        )
        
        # 3. Resolver liga
        league_id = await mapper.get_internal_id(
            entity_type=EntityType.LEAGUE,
            source=DataSource.API_FOOTBALL,
            external_id=api_data['league']['id']
        )
        
        # 4. Crear partido
        internal_match_id = await create_match(
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            league_id=league_id,
            data=api_data
        )
        
        # 5. Crear mapeo
        await mapper.create_mapping(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=internal_match_id,
            external_id=api_data['fixture']['id']
        )
```

## Testing

```python
import pytest
from src.domain.services.external_id_mapper import ExternalIdMapper

@pytest.mark.asyncio
async def test_create_and_retrieve_mapping(mapper):
    # Crear mapeo
    success = await mapper.create_mapping(
        entity_type=EntityType.LEAGUE,
        source=DataSource.API_FOOTBALL,
        internal_id=test_uuid,
        external_id=140
    )
    assert success
    
    # Recuperar
    internal_id = await mapper.get_internal_id(
        entity_type=EntityType.LEAGUE,
        source=DataSource.API_FOOTBALL,
        external_id=140
    )
    assert internal_id == test_uuid
```

## Próximos Pasos

1. ✅ Crear tablas y servicios
2. ✅ Migrar datos existentes
3. ⏳ Actualizar `auto_update_system.py` para usar mapper
4. ⏳ Actualizar `workflow_con_odds_automaticas.py`
5. ⏳ Agregar soporte para The Odds API
6. ⏳ Crear tests unitarios
7. ⏳ Documentar en steering files
