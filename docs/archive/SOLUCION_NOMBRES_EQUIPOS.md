# Solución: Normalización de Nombres de Equipos

**Fecha:** 2026-03-13  
**Problema:** El modelo xG no podía calcular Expected Goals para algunos partidos a pesar de tener datos históricos

---

## 🔍 Problema Identificado

### Síntoma
```
Borussia Mönchengladbach vs FC St. Pauli:
  ⚠️  No se pudo calcular xG (datos insuficientes)

Torino vs Parma:
  ⚠️  No se pudo calcular xG (datos insuficientes)
```

### Causa Raíz
**Nombres de equipos inconsistentes en la base de datos:**

| Equipo | Nombre en Workflow (API-Football) | Nombre en DB (Histórico) |
|--------|-----------------------------------|--------------------------|
| FC St. Pauli | `FC St. Pauli` | `FC St. Pauli 1910` |
| Torino | `Torino` | `Torino FC` |
| Parma | `Parma` | `Parma Calcio 1913` |

El modelo xG busca partidos históricos por nombre exacto:
- Workflow busca: `"Torino"`
- DB tiene: `"Torino FC"` (37 partidos) + `"Torino"` (4 partidos)
- Resultado: Solo encuentra 4 partidos → Datos insuficientes

---

## ✅ Solución Implementada

### Script: `normalize_team_names.py`

Normaliza todos los nombres de equipos al formato canónico de API-Football:

```python
name_mappings = {
    'FC St. Pauli 1910': 'FC St. Pauli',
    'Torino FC': 'Torino',
    'Parma Calcio 1913': 'Parma'
}
```

### Resultados
```
✓ FC St. Pauli: 33 registros actualizados
✓ Torino: 37 registros actualizados
✓ Parma: 37 registros actualizados
Total: 107 registros normalizados
```

---

## 🎯 Impacto

### Antes de la Normalización
```
Torino:
  - "Torino": 4 partidos
  - "Torino FC": 37 partidos
  Total accesible: 4 partidos ❌ (insuficiente)
```

### Después de la Normalización
```
Torino:
  - "Torino": 41 partidos (28 finalizados)
  Total accesible: 41 partidos ✅ (suficiente)
```

---

## 🔧 Cómo Prevenir Este Problema

### 1. Usar Nombres Canónicos de API-Football

API-Football es la fuente de verdad. Siempre usar los nombres exactos que devuelve la API:

```python
# ✅ CORRECTO
home_team = fixture['teams']['home']['name']  # "Torino"
away_team = fixture['teams']['away']['name']  # "Parma"
```

```python
# ❌ INCORRECTO
home_team = "Torino FC"  # Nombre modificado manualmente
```

### 2. Validar Consistencia en Sincronización

En `sync_calendars.py`, siempre usar el nombre exacto de la API sin modificaciones:

```python
# Insertar partido con nombre exacto de API
insert_query = text("""
    INSERT INTO matches (home_team, away_team, ...)
    VALUES (:home_team, :away_team, ...)
""")

await session.execute(insert_query, {
    'home_team': fixture['teams']['home']['name'],  # Sin modificar
    'away_team': fixture['teams']['away']['name']   # Sin modificar
})
```

### 3. Usar Team Mapping (Futuro)

Para casos donde diferentes fuentes usan nombres diferentes, implementar `team_mapping`:

```sql
CREATE TABLE team_mapping (
    team_name VARCHAR(255),           -- Nombre variante
    canonical_team_name VARCHAR(255), -- Nombre canónico (API-Football)
    PRIMARY KEY (team_name)
);

-- Ejemplo
INSERT INTO team_mapping VALUES 
    ('Torino FC', 'Torino'),
    ('FC Torino', 'Torino'),
    ('Torino 1906', 'Torino');
```

---

## 📊 Verificación

### Script: `check_team_history.py`

Verifica cuántos partidos históricos tiene cada equipo:

```bash
py check_team_history.py
```

**Output esperado:**
```
Torino:
  Total partidos: 41
  Partidos finalizados: 28
  ✓ Suficientes datos para calcular xG
```

---

## 🚀 Próximos Pasos

### 1. Monitoreo Continuo

Ejecutar periódicamente para detectar nuevas inconsistencias:

```bash
# Buscar nombres duplicados
SELECT home_team, COUNT(DISTINCT home_team) 
FROM matches 
WHERE home_team ILIKE '%torino%' 
GROUP BY LOWER(home_team)
HAVING COUNT(DISTINCT home_team) > 1;
```

### 2. Validación en Sincronización

Agregar validación en `sync_calendars.py` para detectar nombres inconsistentes:

```python
# Verificar si ya existe una variante del nombre
existing_names = await session.execute(text("""
    SELECT DISTINCT home_team 
    FROM matches 
    WHERE LOWER(home_team) LIKE LOWER(:pattern)
"""), {'pattern': f'%{base_name}%'})

if existing_names.rowcount > 1:
    logger.warning(f"Múltiples variantes detectadas para {base_name}")
```

### 3. Implementar Team Mapping Completo

Crear servicio de normalización de nombres:

```python
class TeamNameNormalizer:
    async def normalize(self, team_name: str) -> str:
        """Normaliza nombre de equipo al formato canónico."""
        # 1. Buscar en team_mapping
        canonical = await self.get_canonical_name(team_name)
        if canonical:
            return canonical
        
        # 2. Si no existe, usar nombre original
        return team_name
```

---

## 📚 Referencias

- **Script de normalización**: `normalize_team_names.py`
- **Script de verificación**: `check_team_history.py`
- **Reglas de sincronización**: `.kiro/steering/data-sync-rules.md`
- **Principio aplicado**: "API-Football es la fuente única de verdad"

---

## ⚠️ Lecciones Aprendidas

1. **Nunca modificar nombres de API-Football**: Usar siempre los nombres exactos que devuelve la API
2. **Validar consistencia temprano**: Detectar duplicados en sincronización, no en producción
3. **Documentar nombres canónicos**: Mantener lista de nombres oficiales por liga
4. **Usar IDs cuando sea posible**: Los IDs son más confiables que nombres (ver `ExternalIdMapper`)

---

**Última actualización:** 2026-03-13  
**Implementado por:** Kiro AI  
**Estado:** ✅ Completado y verificado
