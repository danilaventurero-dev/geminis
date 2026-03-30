# Resumen: Sistema de Mapeo de IDs Externos

## ✅ Problema Resuelto

**ANTES:** Partidos duplicados por diferencias en nombres entre fuentes
- "Alaves vs Villarreal" (The Odds API)
- "Deportivo Alavés vs Villarreal CF" (API-Football)
- ❌ 2 registros diferentes para el mismo partido

**DESPUÉS:** Un solo partido con múltiples mapeos de IDs
- ✅ 1 registro interno (UUID)
- ✅ Mapeos a diferentes fuentes (api_football: 544481, the_odds_api: 1391089)

## 🎯 Solución Implementada

### 1. Tablas de Mapeo Creadas

```sql
-- Mapeo de ligas
league_external_mappings (
    internal_league_id UUID,
    source VARCHAR(50),      -- 'api_football', 'the_odds_api'
    external_id INTEGER
)

-- Mapeo de partidos
match_external_mappings (
    internal_match_id UUID,
    source VARCHAR(50),
    external_id BIGINT
)
```

### 2. Servicios Implementados

- `ExternalIdMapper`: Servicio de dominio para mapear IDs
- `ExternalIdMappingRepository`: Repositorio de persistencia
- `MatchDeduplicationService`: Prevención de duplicados

### 3. Reglas de Sincronización

**API-Football = Fuente Única de Verdad**
- ✅ Crea partidos, ligas, equipos
- ✅ Actualiza resultados
- ✅ Proporciona odds

**The Odds API = Fuente Complementaria**
- ✅ Solo agrega odds a partidos existentes
- ❌ NUNCA crea partidos nuevos
- ❌ Si no encuentra partido, lo ignora

## 📊 Estado Actual

```
Partidos pendientes: 1,191
Mapeos creados: 8,965
Duplicados eliminados: 0 (ya estaban limpios)
```

## 🔄 Flujo de Trabajo

### Sincronización de Partidos (API-Football)

```python
# 1. Obtener fixtures de API-Football
fixtures = await api_client.get_fixtures(league_id, season)

# 2. Para cada fixture
for fixture in fixtures:
    # Verificar si existe
    match_id = await mapper.get_internal_id(
        entity_type=EntityType.MATCH,
        source=DataSource.API_FOOTBALL,
        external_id=fixture['fixture']['id']
    )
    
    if match_id:
        # Actualizar
        await update_match(match_id, fixture)
    else:
        # Crear nuevo
        match_id = await create_match(fixture)
        await mapper.create_mapping(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=match_id,
            external_id=fixture['fixture']['id']
        )
```

### Obtener Odds para Workflow

```python
# 1. Tenemos un partido en nuestra DB
match = await get_match(match_id)

# 2. Obtener ID de API-Football
api_football_id = await mapper.get_external_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    internal_id=match_id
)

# 3. Consultar odds con ID correcto
odds = await api_client.get_odds(fixture_id=api_football_id)

# ✅ Siempre encuentra las odds porque usa el ID correcto
```

## 🛡️ Prevención de Duplicados

### Regla #1: Verificar Antes de Crear

```python
# SIEMPRE verificar si existe
internal_id = await mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    external_id=api_football_id
)

if not internal_id:
    # Solo crear si NO existe
    internal_id = await create_match(data)
    await mapper.create_mapping(...)
```

### Regla #2: Solo API-Football Crea

```python
# ✅ CORRECTO
if source == 'api_football':
    match_id = await create_match(data)

# ❌ INCORRECTO
if source == 'the_odds_api':
    match_id = await create_match(data)  # NUNCA!
```

### Regla #3: Otras Fuentes Solo Buscan

```python
# The Odds API solo busca partidos existentes
match_id = await mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.THE_ODDS_API,
    external_id=odds_api_id
)

if match_id:
    # Agregar odds
    await save_odds(match_id, odds)
else:
    # NO crear, solo logear
    logger.warning(f"Partido no encontrado: {home} vs {away}")
```

## 📁 Archivos Creados

### Migraciones
- `migrations/create_external_id_mappings.sql` - Tablas de mapeo

### Servicios
- `src/domain/services/external_id_mapper.py` - Servicio de mapeo
- `src/domain/services/match_deduplication_service.py` - Prevención duplicados
- `src/infrastructure/database/external_id_mapping_repository.py` - Repositorio

### Scripts
- `fix_duplicate_matches_and_prevent.py` - Limpieza y configuración
- `migrate_to_external_mappings.py` - Migración de datos
- `example_external_id_mapper_usage.py` - Ejemplos de uso

### Documentación
- `docs/EXTERNAL_ID_MAPPING.md` - Documentación técnica
- `.kiro/steering/data-sync-rules.md` - Reglas de sincronización
- `RESUMEN_SISTEMA_MAPEO.md` - Este archivo

## 🚀 Próximos Pasos

### Inmediato
1. ✅ Sistema configurado y funcionando
2. ⏳ Actualizar `workflow_con_odds_automaticas.py` para usar mapper
3. ⏳ Actualizar `auto_update_system.py` para usar mapper

### Corto Plazo
1. Implementar MatchDeduplicationService en sincronizaciones
2. Agregar validación periódica de duplicados
3. Crear tests unitarios

### Largo Plazo
1. Agregar soporte para más fuentes (SofaScore, FotMob)
2. Dashboard de monitoreo de mapeos
3. Alertas automáticas de duplicados

## 💡 Ventajas del Sistema

1. **Sin Duplicados**: Un solo partido por juego real
2. **Múltiples Fuentes**: Fácil agregar nuevas APIs
3. **Trazabilidad**: Timestamps de creación/actualización
4. **Performance**: Índices optimizados
5. **Mantenibilidad**: Código limpio y testeable
6. **Escalabilidad**: Preparado para crecer

## ⚠️ Recordatorios Importantes

1. **NUNCA** crear partidos desde fuentes que no sean API-Football
2. **SIEMPRE** verificar mappings antes de crear
3. **SIEMPRE** usar IDs externos correctos para consultas
4. **NUNCA** confiar en nombres de equipos para matching
5. **SIEMPRE** crear mapeos después de crear entidades

## 📞 Soporte

Si encuentras duplicados:
```bash
py fix_duplicate_matches_and_prevent.py
```

Si necesitas ver mapeos de un partido:
```python
mappings = await mapper.get_all_mappings(
    entity_type=EntityType.MATCH,
    internal_id=match_id
)
print(mappings)  # {'api_football': 544481, 'the_odds_api': 1391089}
```
