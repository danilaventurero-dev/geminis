# Resumen: Solución al Problema de Duplicados y Odds

## Problema Original

**Síntoma:** El workflow encontraba 6 partidos pero solo 1 tenía odds en API-Football.

**Causa Raíz Identificada:**
1. **Partidos duplicados** en la base de datos con diferentes `external_id`
2. **No existía sistema de mapeo** de IDs externos
3. **Consultas de odds** usaban el `external_id` incorrecto

## Análisis Realizado

### 1. Verificación de Partidos de Hoy
- **Encontrados:** 9 partidos para 2026-03-13
- **Sin odds:** 9 partidos (100%)
- **Duplicados detectados:** 8 pares de partidos

### 2. Prueba de Odds en API-Football
- **Fixture 1391089** (Alaves vs Villarreal): ✅ SÍ tiene odds
- **Fixture 544481** (Deportivo Alavés vs Villarreal CF): ❌ NO tiene odds

### 3. Duplicados Encontrados
```
1. Athletic Club vs Real Betis (IDs: 1391099, 544491)
2. Sevilla vs Valencia (IDs: 1391107, 544496)
3. Villarreal vs Real Sociedad (IDs: 544500, 1391108)
4. Liverpool vs Galatasaray (IDs: 552077, 1528329)
5. Manchester City vs Real Madrid (IDs: 1528326, 552078)
6. Rayo Vallecano vs Levante (IDs: 544489, 1391095)
7. Real Madrid vs Elche (IDs: 1391096, 544487)
8. Girona vs Athletic Club (IDs: 1391093, 544486)
```

## Soluciones Implementadas

### ✅ 1. Tabla de Mapeo de IDs Externos
**Archivo:** `create_simple_mappings.py`

Creada tabla `match_external_mappings`:
```sql
CREATE TABLE match_external_mappings (
    id UUID PRIMARY KEY,
    internal_match_id UUID REFERENCES matches(id),
    source VARCHAR(50),  -- 'api_football', 'the_odds_api', etc.
    external_id BIGINT,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(source, external_id),
    UNIQUE(internal_match_id, source)
);
```

**Propósito:**
- Mapear IDs internos a IDs de fuentes externas
- Prevenir duplicados
- Permitir consultas correctas por ID externo

### ✅ 2. Eliminación de Duplicados
**Archivo:** `fix_duplicates_today.py`

- **Eliminados:** 8 partidos duplicados
- **Criterio:** Mantener el que tiene odds, o el primero por defecto
- **Resultado:** Base de datos limpia

### ✅ 3. Scripts de Diagnóstico
**Archivos creados:**
- `check_todays_matches.py` - Ver partidos de hoy y sus odds
- `test_api_football_odds.py` - Probar consulta de odds en API-Football
- `compare_fixtures.py` - Comparar fixtures para detectar duplicados
- `check_mappings.py` - Verificar estado de la tabla de mapeos

## Pendientes (TODO)

### 🔴 CRÍTICO: Poblar Tabla de Mapeos
**Problema:** La tabla `match_external_mappings` está vacía.

**Solución:**
```sql
INSERT INTO match_external_mappings (internal_match_id, source, external_id)
SELECT id, 'api_football', external_id
FROM matches
WHERE external_id IS NOT NULL
ON CONFLICT DO NOTHING;
```

### 🔴 CRÍTICO: Actualizar Workflow para Usar Mapeos
**Archivo a modificar:** `workflow_con_odds_automaticas.py`

**Cambio necesario:**
```python
# ❌ ANTES (incorrecto)
odds = await api_client.get_fixture_odds(fixture_id=match.external_id)

# ✅ DESPUÉS (correcto con mapeo)
# 1. Buscar external_id en tabla de mapeos
mapping_query = text("""
    SELECT external_id 
    FROM match_external_mappings 
    WHERE internal_match_id = :match_id 
    AND source = 'api_football'
""")
result = await session.execute(mapping_query, {'match_id': match.id})
external_id = result.scalar()

if external_id:
    odds = await api_client.get_fixture_odds(fixture_id=external_id)
```

### 🟡 IMPORTANTE: Implementar Servicio de Deduplicación
**Archivo:** `src/domain/services/match_deduplication_service.py`

**Funciones necesarias:**
1. `get_or_create_match_from_api_football()` - Verificar si existe antes de crear
2. `find_match_for_external_source()` - Buscar partido por mapeo
3. `validate_no_duplicates()` - Validación periódica

### 🟡 IMPORTANTE: Implementar Repositorio de Mapeos
**Archivo:** `src/infrastructure/database/mapping_repository.py`

**Métodos necesarios:**
1. `get_internal_id()` - ID interno desde ID externo
2. `get_external_id()` - ID externo desde ID interno
3. `create_mapping()` - Crear nuevo mapeo
4. `bulk_create_mappings()` - Crear múltiples mapeos

### 🟢 OPCIONAL: Migrar CLI y Auto Update
**Archivos:**
- `src/presentation/cli/predict_command.py`
- `auto_update_system.py`

**Objetivo:** Que todos los módulos usen el sistema de mapeo.

## Reglas de Sincronización (Documentadas)

**Archivo:** `.kiro/steering/data-sync-rules.md`

### Principios Fundamentales:
1. **API-Football es la ÚNICA fuente** para crear partidos
2. **Zona horaria:** Siempre UTC en DB, usar `get_chile_day_range_utc()`
3. **Mapeo de IDs:** SIEMPRE usar `ExternalIdMapper`

### Flujo Correcto:
```python
# 1. Verificar si existe
internal_id = await mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    external_id=api_football_id
)

# 2. Si existe, actualizar; si no, crear
if internal_id:
    await update_match(internal_id, data)
else:
    internal_id = await create_match(data)
    await mapper.create_mapping(...)
```

## Comandos Útiles

```bash
# Ver partidos de hoy
py check_todays_matches.py

# Probar odds en API-Football
py test_api_football_odds.py

# Crear tabla de mapeos
py create_simple_mappings.py

# Eliminar duplicados
py fix_duplicates_today.py

# Verificar mapeos
py check_mappings.py
```

## Próximos Pasos

1. **Poblar tabla de mapeos** con datos existentes
2. **Actualizar workflow** para usar mapeos al consultar odds
3. **Implementar servicio de deduplicación** completo
4. **Probar workflow** con partidos de hoy
5. **Validar** que todos los partidos tienen odds correctas

## Notas Importantes

- La tabla `match_external_mappings` está creada pero **VACÍA**
- Los 9 partidos de hoy **NO tienen odds** en la DB
- El workflow necesita ser actualizado para usar el sistema de mapeo
- Se recomienda ejecutar validación de duplicados periódicamente
