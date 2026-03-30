---
inclusion: always
---

# Reglas de Sincronización de Datos

## Principios Fundamentales

### 1. Fuente Única de Verdad
**API-Football es la ÚNICA fuente de datos del sistema.**

No hay otras fuentes. The Odds API fue eliminada por causar duplicados de partidos con team_ids inconsistentes que rompían el modelo xG.

### 2. Zona Horaria
**La base de datos SIEMPRE guarda fechas en UTC.**

Para queries y visualización, usar `get_chile_day_range_utc()` de `src/timezone_utils.py` para convertir fechas de Chile a rangos UTC.

```python
# ✅ CORRECTO
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

today_chile = get_chile_today()
start_utc, end_utc = get_chile_day_range_utc(today_chile)

query = text("""
    SELECT * FROM matches 
    WHERE fecha >= :start_utc AND fecha <= :end_utc
""")
```

```python
# ❌ INCORRECTO
today = date.today()  # Fecha del servidor, no de Chile
query = text("SELECT * FROM matches WHERE fecha::date = :today")
```

### 3. Mapeo de IDs Externos
**SIEMPRE usar mapeos para relacionar IDs entre fuentes.**

Nunca confiar en nombres de equipos para matching. Usar `ExternalIdMapper` para buscar y crear mapeos.

### 4. Nombres Canónicos de Equipos
**SIEMPRE usar los nombres EXACTOS que devuelve API-Football.**

No modificar, no agregar sufijos, no traducir.

### 5. NO usar The Odds API
**The Odds API fue ELIMINADA del sistema.**

`src/the_odds_api_client.py` lanza RuntimeError si se intenta instanciar.
`DataSource` enum solo tiene `API_FOOTBALL`.
Las env vars `THE_ODDS_API_KEY` y `ODDS_API_KEY` están comentadas.

## Arquitectura y Módulos

### Estructura de Capas (Hexagonal Architecture)

```
Presentation → Application → Domain ← Infrastructure
```

### Módulos del Sistema

#### 1. CLI Unificado (`cli.py` + `src/presentation/cli/`)
- Comandos: predict, sync, performance, backtest
- NO debe tener lógica de negocio

#### 2. Workflow Legacy (`workflow_con_odds_automaticas.py`)
- Script legacy que sigue funcionando
- Debe respetar reglas de mapeo y zona horaria

#### 3. Auto Update System (`auto_update_system.py`)
- Actualización automática de resultados desde API-Football
- Debe usar zona horaria Chile para filtros

**IMPORTANTE:** Los 3 módulos deben seguir las mismas reglas:
- ✅ Usar `get_chile_day_range_utc()` para fechas
- ✅ Usar `ExternalIdMapper` para IDs
- ✅ Solo API-Football crea entidades
- ✅ Respetar arquitectura hexagonal

## Flujo de Sincronización

### Sincronización de Partidos (API-Football)

```python
async def sync_matches_from_api_football():
    fixtures = await api_football.get_fixtures(league_id, season)
    
    for fixture in fixtures:
        # VALIDAR TEMPORADA Y LIGA antes de guardar
        fixture_season = fixture['league']['season']
        fixture_league_id = fixture['league']['id']
        
        if fixture_season != expected_season:
            continue
        
        if fixture_league_id != expected_league_id:
            continue
        
        match_id = await dedup_service.get_or_create_match_from_api_football(
            api_football_id=fixture['fixture']['id'],
            match_data=fixture
        )
```

### MatchRetriever filtra por API-Football mapping

El `MatchRetriever` usa `INNER JOIN match_external_mappings` para solo devolver partidos con mapping a API-Football, evitando procesar partidos huérfanos.

## Prevención de Duplicados

```python
internal_id = await mapper.get_internal_id(
    entity_type=EntityType.MATCH,
    source=DataSource.API_FOOTBALL,
    external_id=api_football_id
)

if internal_id:
    await update_match(internal_id, data)
else:
    internal_id = await create_match(data)
    await mapper.create_mapping(...)
```

## Checklist de Implementación

- [ ] ¿Estoy usando API-Football para crear entidades?
- [ ] ¿Estoy verificando mappings antes de crear?
- [ ] ¿Estoy usando MatchDeduplicationService?
- [ ] ¿Estoy creando mappings después de crear entidades?
- [ ] ¿NO estoy usando The Odds API?
