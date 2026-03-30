# Sistema de Sincronización de Calendarios

## ✅ Implementado y Funcional

El sistema de sincronización de calendarios permite obtener fixtures futuros desde las APIs y almacenarlos en la base de datos para evitar consultas repetidas.

## Características

### 1. Sincronización Multi-Fuente
- **API-Football**: Champions, La Liga, Premier, Bundesliga, Serie A
- **The Odds API**: Libertadores, Liga Argentina, Brasileirão

### 2. Normalización Automática
- Usa `team_mapping` para normalizar nombres de equipos
- Genera `external_id` único para cada partido
- Evita duplicados verificando antes de insertar

### 3. Rango Configurable
- Por defecto: próximos 30 días desde hoy
- Basado en la fecha actual del sistema

## Uso

### Sincronizar Calendarios

```bash
py sync_calendars.py
```

### Ver Próximos Partidos

```bash
py view_upcoming_matches.py
```

## Cómo Funciona

### API-Football
1. Consulta fixtures desde hoy hasta +30 días
2. Usa el `fixture_id` de la API como `external_id`
3. Verifica si el partido ya existe (home_team, away_team, fecha)
4. Inserta nuevos partidos o actualiza status si cambió

### The Odds API
1. Consulta fixtures disponibles
2. Genera `external_id` único usando hash MD5 de:
   - Equipo local + Equipo visitante + Fecha
   - Usa 7 caracteres hex para no exceder int32
3. Normaliza nombres usando `team_mapping`
4. Verifica si existe (con tolerancia de ±1 hora en fecha)
5. Inserta nuevos partidos

## Estructura de Datos

### Tabla `matches`
```sql
CREATE TABLE matches (
    id UUID PRIMARY KEY,
    external_id INTEGER UNIQUE NOT NULL,  -- ID de API o hash generado
    league_id UUID NOT NULL,
    league_name VARCHAR(255) NOT NULL,
    home_team VARCHAR(255) NOT NULL,
    away_team VARCHAR(255) NOT NULL,
    fecha TIMESTAMP NOT NULL,  -- UTC sin zona horaria
    status VARCHAR(20) NOT NULL,  -- 'NS', 'FT', etc.
    ...
)
```

### Tabla `leagues`
```sql
CREATE TABLE leagues (
    id UUID PRIMARY KEY,
    external_id INTEGER NOT NULL,  -- ID de API o hash generado
    name VARCHAR(255) NOT NULL,
    country VARCHAR(100) NOT NULL,
    season INTEGER NOT NULL,
    ...
)
```

## Ejemplo de Salida

```
================================================================================
SINCRONIZACIÓN DE CALENDARIOS
================================================================================

Sincronizando fixtures desde 2026-03-10 hasta 2026-04-09

================================================================================
SINCRONIZANDO DESDE API-FOOTBALL
================================================================================

UEFA Champions League...
  ⏳ No hay fixtures programados

La Liga...
  ⏳ No hay fixtures programados

================================================================================
SINCRONIZANDO DESDE THE ODDS API
================================================================================

Copa Libertadores...
  ✓ 4 fixtures encontrados
    Nuevos: 4, Actualizados: 0

Liga Argentina...
  ✓ 30 fixtures encontrados
    Nuevos: 30, Actualizados: 0

Brasileirão...
  ✓ 30 fixtures encontrados
    Nuevos: 30, Actualizados: 0

================================================================================
RESUMEN
================================================================================
Fixtures nuevos: 64
Fixtures actualizados: 0
Total procesados: 64
================================================================================
```

## Ventajas

1. **Evita consultas repetidas**: Los fixtures se almacenan localmente
2. **Normalización consistente**: Usa los mismos mapeos que el resto del sistema
3. **Sin duplicados**: Verifica antes de insertar
4. **Multi-fuente**: Combina datos de múltiples APIs
5. **Actualización incremental**: Solo inserta nuevos o actualiza cambios

## Integración con el Sistema

### Workflow Completo

```bash
# 1. Sincronizar calendarios (una vez al día o cuando sea necesario)
py sync_calendars.py

# 2. Ver próximos partidos
py view_upcoming_matches.py

# 3. Generar picks para partidos próximos
py workflow_completo_con_modelo.py

# 4. Sistema de actualización automática se encarga del resto
py auto_update_system.py
```

## Configuración

### Variables de Entorno

```env
# API-Football
API_KEY=tu_api_key_aqui

# The Odds API
THE_ODDS_API_KEY=tu_odds_api_key_aqui

# Base de datos
DB_HOST=localhost
DB_PORT=5432
DB_NAME=sports_betting
DB_USER=postgres
DB_PASSWORD=tu_password
```

## Notas Técnicas

### Generación de external_id

Para APIs que no proporcionan un ID único (como The Odds API):

```python
import hashlib

# Generar clave única
match_key = f"{home_team}_{away_team}_{fecha_utc.isoformat()}"

# Hash MD5 (7 caracteres hex = máximo 268,435,455 < int32 max)
external_id = int(hashlib.md5(match_key.encode()).hexdigest()[:7], 16)
```

### Verificación de Duplicados

```python
# Para API-Football (fecha exacta)
WHERE home_team = :home_team 
AND away_team = :away_team 
AND fecha = :fecha

# Para The Odds API (tolerancia de ±1 hora)
WHERE home_team = :home_team 
AND away_team = :away_team 
AND ABS(EXTRACT(EPOCH FROM (fecha - :fecha))) < 3600
```

## Próximos Pasos

1. ✅ Sistema implementado y funcional
2. ⏳ Configurar ejecución automática diaria (Task Scheduler)
3. ⏳ Agregar más ligas según necesidad
4. ⏳ Implementar limpieza de fixtures antiguos

---

**Fecha de implementación**: 2026-03-10
**Estado**: ✅ Funcional
**Fixtures sincronizados**: 64 partidos (próximos 30 días)
