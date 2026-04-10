# Pipeline Analysis: Datos Necesarios para Generación de Picks

## Resumen

Este documento analiza qué datos necesita una liga para que el pipeline de generación de picks funcione correctamente.

## Tablas Principales

### 1. leagues (Tabla de ligas)

```
league_id (PK) → matches.league_id
league_id → league_external_mappings.internal_league_id
```

**Campos necesarios:**
- `id`: UUID interno
- `external_id`: ID de API-Football
- `name`: Nombre de la liga
- `country`: País
- `season`: Temporada
- `league_type`: "League" o "Cup"
- `team_type`: "club" o "national_team"
- `competition_type`: "league", "cup_domestic", etc.
- `importance`: "high", "medium", "low"

### 2. matches (Tabla de partidos)

```
match_id (PK)
league_id (FK → leagues.id)
home_team_id (FK → teams.id) - opcional en legacy
away_team_id (FK → teams.id) - opcional en legacy
```

**Campos necesarios:**
- `id`: UUID interno
- `external_id`: ID de API-Football
- `league_id`: Referencia a liga
- `home_team`, `away_team`: Nombres de equipos (legacy)
- `home_team_id`, `away_team_id`: UUIDs de equipos (canonical)
- `status`: "NS" (Not Started), "FT" (Full Time), etc.
- `fecha`: Fecha del partido
- `home_goals`, `away_goals`: Resultados (para partidos FT)

### 3. External Mappings

**league_external_mappings:**
- `internal_league_id` → leagues.id
- `source`: "api_football"
- `external_id`: API-Football league ID

**team_external_mappings:**
- `internal_team_id` → teams.id
- `source`: "api_football"
- `external_id`: API-Football team ID
- `team_name`, `team_name_normalized`: Nombre del equipo
- `season`: Temporada

**match_external_mappings:**
- `internal_match_id` → matches.id
- `source`: "api_football"
- `external_id`: API-Football match ID

## Modelo Canónico (Hexagonal)

### CanonicalLeague
- `id`: UUID estable
- `slug`: Identifier único
- `display_name`: Nombre para mostrar
- `country`: País

### CanonicalTeam
- `id`: UUID estable
- `slug`: Identifier único
- `display_name`: Nombre para mostrar
- `country`: País

### TeamSourceMapping
- `canonical_team_id` → CanonicalTeam.id
- `source`: "api_football"
- `external_id`: ID del equipo en la fuente
- `season`: Temporada
- `provider_team_name`: Nombre exacto de la fuente
- `provider_team_name_normalized`: Nombre normalizado

## Flujo de Datos para Picks

```
1. Sincronización
   API-Football → leagues → matches
                    ↓
            league_external_mappings
            team_external_mappings
            match_external_mappings

2. Generación de Picks (pipeline actual)
   matches (NS) → Get historical matches by team
                    ↓
              ¿home_team_id y away_team_id existen?
                    ↓
              SI: Usar team_id para buscar partidos históricos
              NO: Usar home_team/away_team (nombres) - PROBLEMA!
                    ↓
              Calcular xG → Poisson → Value detection → Picks
```

## Problemas Identificados

### Problema 1: Nombres vs IDs
- El pipeline legacy busca partidos por **nombre** de equipo
- Si el nombre en DB no coincide con nombre actual de API → no encuentra datos
- **Solución**: Usar siempre `home_team_id` y `away_team_id`

### Problema 2: Equipos sin mapping
- Si un equipo no tiene `TeamSourceMapping` → no tiene `canonical_team_id`
- El pipeline no puede resolver el equipo → error o datos insuficientes

### Problema 3: Partidos huérfanos
- Partido tiene `league_id` pero no tiene `home_team_id` o `away_team_id`
- No se puede calcular xG para ese partido

## Requisitos para Liga "Lista para Picks"

Para que una liga pueda generar picks, necesita:

| Requisito | Descripción |
|-----------|-------------|
| **Liga existe** | Registro en tabla `leagues` con `external_id` y season |
| **Mapping de liga** | `league_external_mappings` con source="api_football" |
| **Equipos con mapping** | Cada equipo tiene `TeamSourceMapping` con `canonical_team_id` |
| **Partidos históricos** | >= 10 partidos FT para calcular xG (recomendado > 50) |
| **Partidos con team_ids** | Los partidos de la temporada actual tienen `home_team_id` y `away_team_id` |

## Verificaciones Necesarias

### 1. Verificar Liga
```sql
SELECT * FROM leagues 
WHERE external_id = :league_id AND season = :season
```

### 2. Verificar Mappings de Equipos
```sql
SELECT 
  m.home_team,
  m.home_team_id,
  tem.external_id as home_external_id
FROM matches m
JOIN leagues l ON l.id = m.league_id
LEFT JOIN team_external_mappings tem 
  ON tem.internal_team_id = m.home_team_id 
  AND tem.source = 'api_football'
WHERE l.external_id = :league_id AND l.season = :season
```

### 3. Contar Partidos Históricos por Equipo
```sql
SELECT 
  m.home_team_id,
  COUNT(*) as total_matches,
  COUNT(CASE WHEN m.status = 'FT' THEN 1 END) as finished_matches
FROM matches m
JOIN leagues l ON l.id = m.league_id
WHERE l.external_id = :league_id 
  AND m.home_team_id IS NOT NULL
  AND m.fecha < CURRENT_DATE
GROUP BY m.home_team_id
```

---

**Última actualización:** 2026-04-10
**Estado:** Documento de análisis completado