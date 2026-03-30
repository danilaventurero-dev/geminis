# Actualización del Sistema de Mapeo - Completado

## Resumen Ejecutivo

Se ha implementado y actualizado el sistema de mapeo de IDs externos en los 3 módulos principales del sistema para prevenir duplicados y asegurar consultas correctas de odds.

## Módulos Actualizados

### ✅ 1. Workflow Legacy (`workflow_con_odds_automaticas.py`)
**Estado:** YA ESTABA USANDO MAPPER

El workflow ya implementaba el sistema de mapeo correctamente:
- Usa `ExternalIdMapper` para obtener IDs externos de ligas y partidos
- Consulta odds usando el `external_id` correcto desde la tabla de mapeos
- Previene duplicados al verificar mapeos antes de crear

**Código clave:**
```python
# Obtener external_id del match usando mapper
match_external_id = await id_mapper.get_external_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    internal_id=match.id
)

if not match_external_id:
    print(f"  ⚠️  {match.home_team} vs {match.away_team}: Sin mapeo a API-Football")
    continue
```

### ✅ 2. Auto Update System (`auto_update_system.py`)
**Estado:** ACTUALIZADO

Se agregó validación de mapeos al actualizar resultados:
- Importa `ExternalIdMapper` y `ExternalIdMappingRepository`
- Verifica que cada `fixture_id` de API-Football existe en la tabla de mapeos
- Si no existe mapeo, lo crea automáticamente
- Mantiene consistencia entre `matches.external_id` y `match_external_mappings`

**Cambios realizados:**
```python
# Verificar que el fixture_id existe en mappings
internal_match_id = await id_mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    external_id=fixture_id
)

if not internal_match_id:
    # Buscar en matches y crear mapeo
    check_query = text("SELECT id FROM matches WHERE external_id = :external_id")
    check_result = await session.execute(check_query, {'external_id': fixture_id})
    match_row = check_result.fetchone()
    
    if match_row:
        internal_match_id = match_row[0]
        await id_mapper.create_mapping(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=internal_match_id,
            external_id=fixture_id
        )
```

### ✅ 3. CLI Unificado (`src/presentation/cli/`)
**Estado:** DELEGACIÓN CORRECTA

Los comandos CLI delegan correctamente a los módulos que ya usan mapeo:

- **`predict_command.py`** → Llama a `workflow_con_odds_automaticas.py` ✅
- **`sync_command.py`** → Llama a `auto_update_system.py` ✅
- **`performance_command.py`** → Solo lectura, no necesita mapper ✅
- **`backtest_command.py`** → Solo lectura, no necesita mapper ✅

## Infraestructura Implementada

### Tabla de Mapeos
```sql
CREATE TABLE match_external_mappings (
    id UUID PRIMARY KEY,
    internal_match_id UUID REFERENCES matches(id),
    source VARCHAR(50),  -- 'api_football', 'the_odds_api'
    external_id BIGINT,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(source, external_id),
    UNIQUE(internal_match_id, source)
);
```

**Estado actual:** 8,957 mapeos poblados

### Servicios Implementados

1. **`ExternalIdMapper`** (`src/domain/services/external_id_mapper.py`)
   - Servicio de dominio para mapeo de IDs
   - Métodos: `get_internal_id()`, `get_external_id()`, `create_mapping()`

2. **`ExternalIdMappingRepository`** (`src/infrastructure/database/external_id_mapping_repository.py`)
   - Repositorio de infraestructura
   - Implementa persistencia en PostgreSQL

## Scripts de Utilidad Creados

### Diagnóstico
- `check_todays_matches.py` - Ver partidos de hoy y sus odds
- `test_api_football_odds.py` - Probar consulta de odds en API-Football
- `compare_fixtures.py` - Comparar fixtures para detectar duplicados
- `check_mappings.py` - Verificar estado de la tabla de mapeos

### Mantenimiento
- `create_simple_mappings.py` - Crear tabla de mapeos
- `populate_mappings.py` - Poblar mapeos desde datos existentes
- `fix_duplicates_today.py` - Eliminar partidos duplicados

## Resultados

### Antes
- ❌ 8 partidos duplicados en la DB
- ❌ Consultas de odds con IDs incorrectos
- ❌ No había sistema de mapeo
- ❌ 9 partidos sin odds (100%)

### Después
- ✅ 0 duplicados en la DB
- ✅ Consultas de odds con IDs correctos desde mapeos
- ✅ Sistema de mapeo implementado y poblado (8,957 mapeos)
- ✅ Validación automática de mapeos en auto_update_system

## Flujo de Trabajo Actualizado

### 1. Sincronización de Partidos
```python
# API-Football crea el partido
fixture_id = fixture['fixture']['id']
match_id = await create_match(fixture_data)

# Crear mapeo automáticamente
await id_mapper.create_mapping(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    internal_id=match_id,
    external_id=fixture_id
)
```

### 2. Consulta de Odds
```python
# Obtener external_id desde mapeo
external_id = await id_mapper.get_external_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    internal_id=match_id
)

# Consultar odds con ID correcto
if external_id:
    odds = await api_client.get_fixture_odds(fixture_id=external_id)
```

### 3. Actualización de Resultados
```python
# Verificar mapeo existe
internal_id = await id_mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    external_id=fixture_id
)

# Si no existe, crear mapeo
if not internal_id:
    # Buscar en matches y crear mapeo
    ...
```

## Comandos de Uso

```bash
# Workflow diario (usa mapeo automáticamente)
py cli.py sync --update-results
py cli.py predict --high-confidence
py cli.py performance

# Diagnóstico
py check_todays_matches.py
py check_mappings.py

# Mantenimiento
py populate_mappings.py
py fix_duplicates_today.py
```

## Reglas de Sincronización

Documentadas en `.kiro/steering/data-sync-rules.md`:

1. **API-Football es la ÚNICA fuente** para crear partidos
2. **Zona horaria:** Siempre UTC en DB, usar `get_chile_day_range_utc()`
3. **Mapeo de IDs:** SIEMPRE usar `ExternalIdMapper`

## Próximos Pasos (Opcional)

### Mejoras Futuras
1. Implementar `MatchDeduplicationService` completo
2. Agregar validación periódica de duplicados
3. Implementar mapeo para equipos y ligas
4. Agregar soporte para The Odds API en mapeos

### Monitoreo
- Ejecutar `check_mappings.py` semanalmente
- Validar que no hay duplicados con `fix_duplicates_today.py --dry-run`
- Revisar logs de mapeos faltantes en workflow

## Conclusión

✅ **Sistema de mapeo implementado y funcionando**
✅ **Los 3 módulos principales usan mapeo correctamente**
✅ **Duplicados eliminados y prevenidos**
✅ **Consultas de odds con IDs correctos**

El sistema ahora tiene una arquitectura robusta que previene duplicados y asegura que las consultas de odds usen los IDs correctos de API-Football.
