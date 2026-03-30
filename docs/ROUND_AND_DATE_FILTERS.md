# Round and Date Filters - Enhancement Documentation

## Overview

Se han agregado dos mejoras importantes al sistema para permitir un control más granular sobre qué partidos simular:

1. **Campo `round` (jornada)** - Almacena el número de jornada/matchday de cada partido
2. **Filtros por fecha** - Permite filtrar partidos por rango de fechas

## Cambios en la Base de Datos

### Nueva Columna: `round`

```sql
ALTER TABLE matches 
ADD COLUMN round INTEGER NULL;

CREATE INDEX idx_matches_round ON matches(round);
```

**Descripción**: Almacena el número de jornada (1, 2, 3, etc.) extraído de la API.

**Valores de ejemplo de la API**:
- "Regular Season - 1" → `round = 1`
- "Round 15" → `round = 15`
- "Matchday 10" → `round = 10`

### Migración

Para agregar la columna a una base de datos existente:

```bash
python scripts/add_round_column.py
```

## Cambios en el Código

### 1. Modelos Actualizados

**`src/models.py`** - Match dataclass:
```python
@dataclass
class Match:
    # ... otros campos
    round: Optional[int]  # Nuevo campo
    # ... resto de campos
```

**`src/db_models.py`** - MatchORM:
```python
class MatchORM(Base):
    # ... otros campos
    round = Column(Integer, nullable=True)
    # ... resto de campos
```

### 2. DataMapper Actualizado

**`src/data_mapper.py`** - Nuevo método:
```python
def _parse_round_number(self, round_str: str) -> Optional[int]:
    """
    Extrae el número de jornada de strings como:
    - "Regular Season - 1"
    - "Round 15"
    - "Matchday 10"
    """
    match = re.search(r'(\d+)', round_str)
    if match:
        return int(match.group(1))
    return None
```

El método `map_match()` ahora extrae y almacena el round:
```python
league_round = league_data.get('round')
round_number = self._parse_round_number(league_round) if league_round else None
```

### 3. DatabaseManager Actualizado

El método `save_match()` ahora incluye el campo `round` en las operaciones de INSERT/UPDATE.

## Nuevos Comandos CLI

### 1. list-matches (actualizado)

Lista partidos con filtros mejorados:

```bash
# Ver todos los partidos de una liga
python main.py list-matches --league-id <uuid>

# Filtrar por jornada específica
python main.py list-matches --league-id <uuid> --round 15

# Filtrar por rango de fechas
python main.py list-matches --league-id <uuid> --from-date 2024-03-15 --to-date 2024-03-17

# Combinar filtros
python main.py list-matches --league-id <uuid> --status NS --round 20 --limit 10
```

**Opciones disponibles**:
- `--league-id` (requerido) - UUID de la liga
- `--status` - Filtrar por estado (NS, FT, LIVE, etc.)
- `--round` - Filtrar por número de jornada
- `--from-date` - Fecha inicial (YYYY-MM-DD)
- `--to-date` - Fecha final (YYYY-MM-DD)
- `--limit` - Máximo de partidos a mostrar (default: 20)

**Salida de ejemplo**:
```
=== Matches for La Liga (Spain) ===
Status: NS
Round: 15
Showing 10 matches

[R15] 2024-03-15 20:00 | NS   | Real Madrid vs Barcelona
      Match ID: 7c9e6679-7425-40de-944b-e07fc1f90ae7
      Odds: Over 2.15 / Under 1.75

[R15] 2024-03-15 18:00 | NS   | Atletico Madrid vs Sevilla
      Match ID: 8d0e7780-8536-51ef-a55c-f18gd2g01bf8
      Odds: Over 1.95 / Under 1.85
```

### 2. batch-simulate (actualizado)

Simula partidos con filtros mejorados:

```bash
# Simular todos los partidos NS de una liga
python main.py batch-simulate --league-id <uuid> --status NS

# Simular solo la jornada 15
python main.py batch-simulate --league-id <uuid> --status NS --round 15

# Simular partidos de un fin de semana específico
python main.py batch-simulate --league-id <uuid> --status NS --from-date 2024-03-15 --to-date 2024-03-17

# Combinar todos los filtros
python main.py batch-simulate --league-id <uuid> --status NS --round 20 --from-date 2024-03-20
```

**Opciones disponibles**:
- `--league-id` (requerido) - UUID de la liga
- `--status` - Filtrar por estado (default: NS)
- `--round` - Filtrar por número de jornada
- `--from-date` - Fecha inicial (YYYY-MM-DD)
- `--to-date` - Fecha final (YYYY-MM-DD)
- `--reference-date` - Fecha de referencia para cálculo de xG (YYYY-MM-DD HH:MM:SS)

**Salida de ejemplo**:
```
=== Batch Match Simulation ===

League: 550e8400-e29b-41d4-a716-446655440000
Status: NS
Round: 15
Matches: 10
Reference Date: 2024-03-14 10:00:00

Step 1: Calculating expected goals...
Step 2: Simulating matches...

Results:
--------------------------------------------------------------------------------
✓ [R15] Real Madrid vs Barcelona
  xG: 1.78 - 1.21
  1X2: 45.2% / 26.5% / 28.3%
  O/U 2.5: 58.7% / 41.3%
  BTTS: 52.3%

✓ [R15] Atletico Madrid vs Sevilla
  xG: 1.45 - 1.10
  1X2: 42.1% / 28.9% / 29.0%
  O/U 2.5: 48.2% / 51.8%
  BTTS: 45.6%

--------------------------------------------------------------------------------

✓ Successfully simulated 10/10 matches
```

## Casos de Uso

### Caso 1: Simular Solo la Próxima Jornada

```bash
# 1. Ver qué jornadas hay disponibles
python main.py list-matches --league-id <uuid> --status NS --limit 50

# 2. Identificar la próxima jornada (ej: jornada 15)

# 3. Simular solo esa jornada
python main.py batch-simulate --league-id <uuid> --status NS --round 15
```

### Caso 2: Simular Partidos de un Fin de Semana

```bash
# Simular todos los partidos del 15-17 de marzo
python main.py batch-simulate --league-id <uuid> --status NS \
  --from-date 2024-03-15 --to-date 2024-03-17
```

### Caso 3: Análisis de Jornadas Pasadas

```bash
# Ver resultados de la jornada 10
python main.py list-matches --league-id <uuid> --status FT --round 10

# Recalcular xG y simulaciones para backtesting
python main.py batch-simulate --league-id <uuid> --status FT --round 10
```

### Caso 4: Simular Todas las Jornadas Futuras

```bash
# Sin filtro de round, simula todas las jornadas con status NS
python main.py batch-simulate --league-id <uuid> --status NS
```

## Flujo de Trabajo Recomendado

### Workflow Semanal

```bash
# Lunes: Sincronizar datos de la próxima jornada
python main.py sync-matches --league-id 140 --season 2024

# Martes: Ver qué jornada viene
python main.py list-matches --league-id <uuid> --status NS --limit 20

# Miércoles: Simular la próxima jornada
python main.py batch-simulate --league-id <uuid> --status NS --round 15

# Jueves: Revisar simulaciones y comparar con odds
# (Esto será parte del Step 4)

# Viernes: Actualizar odds antes del fin de semana
python main.py sync-odds

# Domingo: Después de los partidos, sincronizar resultados
python main.py sync-matches --league-id 140 --season 2024
```

## Notas Técnicas

### Extracción del Round desde la API

La API-Football devuelve el round en diferentes formatos según la liga:

**Ligas europeas**:
```json
{
  "league": {
    "round": "Regular Season - 15"
  }
}
```

**Copas**:
```json
{
  "league": {
    "round": "Round of 16"
  }
}
```

**Playoffs**:
```json
{
  "league": {
    "round": "Semi-finals"
  }
}
```

El método `_parse_round_number()` extrae el primer número encontrado en el string. Para casos especiales (Semi-finals, Finals, etc.), el campo será `NULL`.

### Índices de Base de Datos

Se creó un índice en la columna `round` para optimizar las consultas:

```sql
CREATE INDEX idx_matches_round ON matches(round);
```

Esto hace que las consultas filtradas por jornada sean muy rápidas, incluso con millones de partidos.

### Compatibilidad con Datos Existentes

- Los partidos existentes tendrán `round = NULL` hasta que se vuelvan a sincronizar
- El sistema funciona correctamente con valores NULL
- No es necesario re-sincronizar todos los datos, solo los que necesites filtrar por jornada

## Próximos Pasos

Con estas mejoras implementadas, ahora puedes:

1. ✅ Filtrar partidos por jornada específica
2. ✅ Filtrar partidos por rango de fechas
3. ✅ Combinar múltiples filtros
4. ✅ Simular solo los partidos que te interesan

**Siguiente paso**: Step 4 - Probability Calculator
- Comparar probabilidades calculadas con odds del mercado
- Detectar value bets por jornada
- Analizar tendencias por jornada
