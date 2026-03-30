# Consolidación de Team IDs

## Problema Resuelto

El sistema tenía equipos con múltiples `team_id` (UUIDs) debido a variaciones en los nombres:
- "Hellas Verona" (0 partidos) vs "Hellas Verona FC" (28 partidos)
- "Liverpool" (9 partidos) vs "Liverpool FC" (38 partidos)
- "Sassuolo" (0 partidos) vs "US Sassuolo Calcio" (28 partidos)

Esto causaba que el workflow no encontrara datos históricos al calcular xG.

## Solución Implementada

Se consolidaron los `team_id` duplicados para que todos los partidos del mismo equipo usen el mismo UUID, independientemente de la variación del nombre.

### Resultados

- **65 equipos consolidados**
- **521 partidos actualizados**
- **121 mappings eliminados**
- De 19 equipos con <20 partidos bajamos a solo 2 (equipos realmente nuevos)

## Scripts Disponibles

### 1. Consolidación Automática (Recomendado)

```bash
# Modo interactivo (pide confirmación)
py auto_consolidate_teams.py

# Modo automático (sin confirmación)
py auto_consolidate_teams.py --auto
```

**Cuándo ejecutar:**
- Después de sincronizar nuevos partidos
- Antes del workflow diario
- Cuando aparezcan errores de "datos insuficientes"

### 2. Validación Diaria

```bash
# Validar partidos de hoy
py daily_validation.py

# Validar partidos de mañana
py daily_validation.py --tomorrow
```

**Qué valida:**
- Mappings de partidos a API-Football
- Mappings de equipos
- Datos históricos suficientes (≥20 partidos)
- Posibles duplicados de team_ids

### 3. Diagnóstico Manual

```bash
# Ver equipos con pocos partidos
py show_teams_with_few_matches.py

# Buscar variaciones de nombres
py find_team_name_variations.py

# Consolidación manual (primera vez)
py consolidate_duplicate_team_ids.py
```

## Workflow Recomendado

### Diario (Antes de Generar Picks)

```bash
# 1. Validar sistema
py daily_validation.py

# 2. Si hay advertencias, consolidar duplicados
py auto_consolidate_teams.py --auto

# 3. Ejecutar workflow
py workflow_con_odds_automaticas.py --high-confidence
```

### Semanal (Mantenimiento)

```bash
# Verificar estado general
py show_teams_with_few_matches.py

# Consolidar si es necesario
py auto_consolidate_teams.py
```

## Cómo Funciona

### 1. Detección de Duplicados

El sistema busca equipos con:
- Mismo `team_name_normalized` pero diferentes `team_id`
- Nombres similares (ej: "Liverpool" y "Liverpool FC")
- Uno con <20 partidos y otro con ≥20 partidos

### 2. Consolidación

Para cada par de duplicados:
1. Actualiza `matches.home_team_id` y `matches.away_team_id` al UUID con más datos
2. Elimina los mappings del UUID con menos datos
3. Los nombres en `matches` NO se modifican (solo los IDs)

### 3. Resultado

Todos los partidos del mismo equipo ahora apuntan al mismo UUID, permitiendo que el workflow encuentre todos los datos históricos.

## Prevención de Duplicados Futuros

### En sync_calendars.py

Asegurarse de usar los nombres EXACTOS de API-Football:

```python
# ✅ CORRECTO
home_team = fixture['teams']['home']['name']  # Usar tal cual
away_team = fixture['teams']['away']['name']

# ❌ INCORRECTO
home_team = fixture['teams']['home']['name'] + " FC"  # No modificar
```

### Validación Automática

Agregar al workflow diario:

```python
# Al inicio del workflow
from daily_validation import validate_system

if not await validate_system():
    print("⚠️  Sistema requiere consolidación")
    await auto_consolidate_teams()
```

## Casos Especiales

### Equipos Nuevos

Equipos como "Pisa" o "REMO" con 0 partidos son normales si:
- Son recién ascendidos
- Son de ligas con poca cobertura histórica
- Son equipos de divisiones inferiores

El workflow correctamente no generará picks para estos equipos.

### Nombres Muy Diferentes

Si dos equipos tienen nombres muy diferentes pero son el mismo:
- Agregar manualmente al script `consolidate_remaining_teams.py`
- O crear un mapping manual en `team_external_mappings`

## Troubleshooting

### "No se pudo calcular xG (datos insuficientes)"

1. Verificar si el equipo tiene duplicados:
   ```bash
   py find_team_name_variations.py
   ```

2. Consolidar si es necesario:
   ```bash
   py auto_consolidate_teams.py
   ```

3. Si persiste, verificar que el equipo realmente tenga datos históricos en la DB

### Muchos Equipos con <20 Partidos

Ejecutar consolidación automática:
```bash
py auto_consolidate_teams.py --auto
```

Si después de consolidar siguen habiendo muchos equipos con pocos datos, puede ser que:
- La sincronización histórica no se completó
- Son equipos realmente nuevos en las ligas

## Mantenimiento

### Mensual

- Revisar logs del workflow para detectar patrones de "datos insuficientes"
- Ejecutar consolidación manual si es necesario
- Actualizar lista de equipos especiales si aparecen nuevos casos

### Después de Agregar Nuevas Ligas

- Ejecutar consolidación automática
- Validar que los equipos de la nueva liga tengan datos suficientes
- Ajustar umbrales si es necesario (actualmente 20 partidos)

## Referencias

- **Reglas de Sincronización**: `.kiro/steering/data-sync-rules.md`
- **Arquitectura**: `.kiro/steering/structure.md`
- **Team Statistics Service**: `src/team_statistics_service.py`
