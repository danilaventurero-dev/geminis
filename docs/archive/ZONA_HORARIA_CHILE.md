# Sistema de Zona Horaria - Chile

## ✅ Implementado

El sistema ahora trabaja correctamente con la zona horaria de Chile para determinar "partidos de hoy".

## Problema Anterior

El sistema usaba `date.today()` que devuelve la fecha en UTC. Esto causaba problemas:

- A las 21:00 en Chile (00:00 UTC del día siguiente), el sistema pensaba que era "mañana"
- Se incluían partidos de madrugada que en Chile son del día siguiente
- No se alineaba con la experiencia del usuario en Chile

## Solución Implementada

### 1. Módulo de Utilidades (`src/timezone_utils.py`)

Funciones principales:

```python
# Obtener fecha actual en Chile
today_chile = get_chile_today()

# Obtener fecha y hora actual en Chile
now_chile = get_chile_now()

# Convertir rango de día en Chile a UTC para queries
utc_start, utc_end = get_chile_day_range_utc(today_chile)

# Formatear hora UTC como hora de Chile
hora_chile = format_chile_time(utc_datetime)

# Obtener offset actual
offset = get_current_chile_offset()  # "UTC-3" o "UTC-4"
```

### 2. Zona Horaria de Chile

Chile usa dos offsets dependiendo de la época del año:

- **UTC-3**: Horario de verano (octubre - marzo)
- **UTC-4**: Horario estándar (abril - septiembre)

El sistema usa `pytz` con `America/Santiago` que maneja automáticamente estos cambios.

### 3. Cómo Funciona

#### Ejemplo: 10 de marzo de 2026

**En Chile (UTC-3):**
- Día: 2026-03-10 00:00 a 23:59

**En UTC:**
- Inicio: 2026-03-10 03:00:00
- Fin: 2026-03-11 02:59:59

El sistema convierte "hoy en Chile" a un rango UTC y busca partidos en ese rango.

## Cambios en el Código

### MatchRetriever

```python
# Antes (UTC)
today = date.today()  # Fecha UTC

# Ahora (Chile)
today_chile = get_chile_today()  # Fecha en Chile
utc_start, utc_end = get_chile_day_range_utc(today_chile)
# Query: WHERE fecha >= utc_start AND fecha <= utc_end
```

### Workflow

```python
# Mostrar fecha en Chile
today_chile = get_chile_today()
chile_offset = get_current_chile_offset()
print(f"WORKFLOW - {today_chile} ({chile_offset})")

# Mostrar horas en Chile
hora_chile = format_chile_time(match.kickoff_time)
print(f"Hora Chile: {hora_chile}")
```

## Resultados

### Test de Comparación

```
Hoy en Chile: 2026-03-10
Offset actual: UTC-3

Rango UTC para el día 2026-03-10 en Chile:
  Inicio: 2026-03-10 03:00:00
  Fin: 2026-03-11 02:59:59

Partidos encontrados: 9 partidos
Método antiguo (UTC): 12 partidos

Diferencia: 3 partidos (que son de mañana en Chile)
```

### Ejemplo de Partidos

```
Liga Argentina:
  19:44 | Tigre vs Velez Sarsfield
  19:47 | Independiente vs Union Santa Fe

Copa Libertadores:
  21:30 | Botafogo vs Barcelona SC

Brasileirão:
  21:30 | Mirassol vs Santos
```

Todas las horas mostradas están en zona horaria de Chile.

## Base de Datos

### Almacenamiento

Las fechas en la DB siguen en UTC (TIMESTAMP WITHOUT TIME ZONE):

```sql
CREATE TABLE matches (
    ...
    fecha TIMESTAMP NOT NULL,  -- UTC sin zona horaria
    ...
);
```

### Queries

El sistema convierte automáticamente:

```python
# Usuario piensa en Chile
today_chile = get_chile_today()  # 2026-03-10

# Sistema convierte a UTC para query
utc_start, utc_end = get_chile_day_range_utc(today_chile)

# Query en UTC
SELECT * FROM matches 
WHERE fecha >= '2026-03-10 03:00:00'  -- 00:00 Chile
AND fecha <= '2026-03-11 02:59:59'    -- 23:59 Chile
```

## Ventajas

1. **Experiencia de usuario correcta**: "Hoy" significa hoy en Chile
2. **Horas legibles**: Todas las horas se muestran en zona horaria local
3. **DB sigue en UTC**: Mantiene la normalización
4. **Conversión automática**: El sistema maneja todo transparentemente
5. **Horario de verano**: pytz maneja automáticamente los cambios

## Uso

### En Scripts

```python
from src.timezone_utils import get_chile_today, format_chile_time

# Obtener partidos de hoy (en Chile)
today_chile = get_chile_today()
matches = await retriever.get_matches_for_date(today_chile)

# Mostrar hora en Chile
for match in matches:
    hora = format_chile_time(match.kickoff_time)
    print(f"{match.home_team} vs {match.away_team} - {hora}")
```

### Testing

```bash
# Test del sistema de zona horaria
py test_timezone_workflow.py

# Ver utilidades
py src/timezone_utils.py
```

## Archivos Modificados

1. **Nuevos:**
   - `src/timezone_utils.py` - Utilidades de zona horaria
   - `test_timezone_workflow.py` - Test del sistema
   - `ZONA_HORARIA_CHILE.md` - Esta documentación

2. **Modificados:**
   - `src/workflow/match_retriever.py` - Usa zona horaria de Chile
   - `workflow_completo_con_modelo.py` - Muestra horas en Chile
   - `requirements.txt` - Agregado pytz

## Dependencias

```txt
pytz>=2023.3
```

Instalación:
```bash
py -m pip install pytz
```

## Notas Técnicas

### Horario de Verano en Chile

Chile cambia de horario dos veces al año:

- **Primer sábado de abril**: UTC-3 → UTC-4 (atrasar 1 hora)
- **Primer sábado de septiembre**: UTC-4 → UTC-3 (adelantar 1 hora)

pytz maneja estos cambios automáticamente usando la base de datos IANA.

### Conversión Segura

```python
# Siempre usar pytz para conversiones
from src.timezone_utils import utc_to_chile, chile_to_utc

# UTC → Chile
utc_dt = datetime(2026, 3, 10, 22, 0, 0)
chile_dt = utc_to_chile(utc_dt)  # 2026-03-10 19:00 -03

# Chile → UTC
chile_dt = datetime(2026, 3, 10, 19, 0, 0)
utc_dt = chile_to_utc(chile_dt)  # 2026-03-10 22:00
```

## Próximos Pasos

1. ✅ Sistema implementado y testeado
2. ⏳ Actualizar otros scripts que usen fechas (view_performance.py, etc.)
3. ⏳ Agregar zona horaria a la UI si se implementa

---

**Fecha de implementación**: 2026-03-10  
**Estado**: ✅ Funcional  
**Zona horaria**: America/Santiago (UTC-3 en verano, UTC-4 en invierno)
