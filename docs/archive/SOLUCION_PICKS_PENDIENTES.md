# Solución: Picks Pendientes en Vista de Performance

## Problema Identificado

La vista de performance mostraba picks pendientes de partidos que ya habían terminado.

## Causa Raíz

Había 2 picks pendientes:

1. **Independiente vs Union Santa Fe** (2026-03-10 22:45 Chile)
   - Partido con status 'FT' y resultado 4-4 en DB
   - Pick sin resultado calculado

2. **Sarmiento vs Racing Club** (2026-03-11 01:00 Chile)
   - Partido con status 'NS' (no había comenzado según DB)
   - Partido ya había terminado (0-1)

## Solución Implementada

### 1. Script de Diagnóstico
Creado `check_pending_picks.py` para identificar picks pendientes y su estado real.

### 2. Script de Corrección Automática
Creado `fix_pending_picks.py` que:
- Busca picks pendientes con resultados disponibles en DB
- Calcula automáticamente el resultado del pick
- Actualiza profit/loss y CLV

### 3. Corrección de `update_results_manual.py`
**Problema**: Comparaba fechas incorrectamente
```python
# ANTES (incorrecto)
WHERE vp.match_date::date <= :yesterday  # Compara UTC como fecha local

# DESPUÉS (correcto)
WHERE vp.match_date < :now_utc  # Compara UTC con UTC
```

**Explicación**:
- Las fechas en DB están en UTC (correcto)
- Debemos convertir la hora actual de Chile a UTC antes de comparar
- Un partido a las 01:00 AM Chile es de "ayer" en UTC

### 4. Actualización Manual del Partido Faltante
Creado `update_sarmiento_match.py` para actualizar el partido específico que tenía status 'NS'.

## Scripts Creados

1. `check_pending_picks.py` - Diagnosticar picks pendientes
2. `fix_pending_picks.py` - Arreglar picks con resultados en DB
3. `check_matches_structure.py` - Ver estructura de tabla matches
4. `update_sarmiento_match.py` - Actualizar partido específico

## Resultado Final

✅ Todos los picks actualizados correctamente
✅ Performance actualizada:
- 9 picks totales (4 ganados, 5 perdidos)
- Hit rate: 44.44%
- Profit: -5,050 CLP
- ROI: -11.22%

### Performance por Competición:
- **Champions League**: 75% hit rate, +12,650 CLP, ROI 63.25% ⭐
- **Argentina Primera Division**: 33.33% hit rate, -7,700 CLP, ROI -51.33%
- **Liga Argentina**: 0% hit rate, -5,000 CLP, ROI -100%
- **Copa Libertadores**: 0% hit rate, -5,000 CLP, ROI -100%

## Workflow Actualizado

El workflow diario ahora funciona correctamente:

```bash
# NOCHE (después de los partidos)
# 1. Actualizar desde APIs
py auto_update_system.py

# 2. Arreglar picks con resultados en DB (automático)
py fix_pending_picks.py

# 3. Actualizar picks pendientes manualmente (si las APIs no tienen info)
py update_results_manual.py

# 4. Ver performance
py view_performance.py
```

## Lecciones Aprendidas

1. **Zona horaria**: Siempre convertir a UTC antes de comparar fechas en queries
2. **DB es la fuente de verdad**: Si el partido tiene resultado en DB, usarlo
3. **Validación**: Verificar picks pendientes antes de confiar en la vista de performance
4. **Automatización**: Crear scripts para arreglar problemas comunes automáticamente

## Nota sobre Duplicados

Se detectó un pick duplicado de "Sarmiento vs Racing Club" (aparece con 2 nombres diferentes):
- "Sarmiento Junin vs Racing Club"
- "Sarmiento de Junin vs Racing Club"

Esto puede ser un problema de normalización de nombres. Considerar revisar el mapeo de equipos.

---

**Fecha**: 2026-03-11  
**Status**: ✅ Resuelto
