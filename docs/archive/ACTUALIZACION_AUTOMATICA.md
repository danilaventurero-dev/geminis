# Sistema de Actualización Automática

## ¿Cómo funciona?

El sistema tiene 3 pasos automáticos:

1. **Sincronizar resultados desde APIs**
   - API-Football: Champions, La Liga, Premier, Bundesliga, Serie A
   - The Odds API: Copa Libertadores, Liga Argentina, Brasileirão

2. **Actualizar status de partidos en DB**
   - Cambia status de 'NS' (Not Started) a 'FT' (Full Time)
   - Guarda los goles de cada equipo

3. **Calcular profit/loss de picks**
   - Detecta picks cuyo partido terminó (status = 'FT')
   - Calcula si ganó, perdió o fue void
   - Actualiza profit/loss y CLV automáticamente

## Opciones de Ejecución

### Opción 1: Ejecución Manual (Recomendado para empezar)

Ejecutar cuando quieras actualizar resultados:

```bash
py auto_update_system.py
```

**Cuándo ejecutar:**
- Después de que terminen los partidos del día
- Por la mañana para actualizar partidos de la noche anterior
- Antes de ver las métricas con `py view_performance.py`

### Opción 2: Ejecución Automática con Task Scheduler (Windows)

**Configuración automática:**

1. Ejecutar como Administrador:
   ```
   setup_auto_update.bat
   ```

2. Esto creará una tarea que se ejecuta cada 30 minutos

**Comandos útiles:**

```bash
# Ver si la tarea está activa
schtasks /query /tn "ValueBetting_AutoUpdate"

# Ejecutar manualmente
schtasks /run /tn "ValueBetting_AutoUpdate"

# Eliminar la tarea
schtasks /delete /tn "ValueBetting_AutoUpdate" /f
```

**Modificar frecuencia:**

Para cambiar la frecuencia (ej: cada hora):
```bash
schtasks /create /tn "ValueBetting_AutoUpdate" /tr "py C:\ruta\completa\auto_update_system.py" /sc hourly /f
```

### Opción 3: Ejecución Automática con Cron (Linux/Mac)

Editar crontab:
```bash
crontab -e
```

Agregar línea (ejecutar cada 30 minutos):
```
*/30 * * * * cd /ruta/al/proyecto && python3 auto_update_system.py >> logs/auto_update.log 2>&1
```

## Uso de API Requests

El sistema usa requests de API solo cuando hay partidos:

- **API-Football**: ~1 request por liga con partidos (máx 5 requests/día)
- **The Odds API**: ~1 request por liga con partidos (máx 3 requests/día)

**Total estimado**: 8 requests/día cuando hay partidos

Con límites de:
- API-Football: 100 requests/día ✅
- The Odds API: 500 requests/mes (~16/día) ✅

## Workflow Diario Completo

```bash
# 1. Sincronizar partidos del día (1 vez por la mañana)
py sync_multi_source.py

# 2. Ejecutar workflow y generar picks (1 vez por la mañana)
py workflow_completo_con_modelo.py

# 3. Actualizar resultados (automático cada 30 min o manual después de partidos)
py auto_update_system.py

# 4. Ver métricas (cuando quieras)
py view_performance.py
```

## Logs y Monitoreo

El script muestra:
- ✓ Partidos actualizados por liga
- ✓ Picks actualizados con resultado
- ✓ Resumen de profit/loss
- ⏳ Picks pendientes de actualizar

**Ejemplo de output:**

```
================================================================================
SISTEMA DE ACTUALIZACIÓN AUTOMÁTICA - 2026-03-10 23:30:00
================================================================================

================================================================================
PASO 1: SINCRONIZANDO RESULTADOS DESDE API-FOOTBALL
================================================================================

UEFA Champions League...
  ✓ 4 partidos encontrados
    ✓ Real Madrid 2-1 Manchester City (FT)
    ✓ Bayern Munich 3-0 PSG (FT)
    ✓ Liverpool 1-2 Barcelona (FT)
    ✓ Galatasaray 1-0 Liverpool (FT)

✓ API-Football: 4 partidos finalizados actualizados

================================================================================
PASO 3: ACTUALIZANDO PROFIT/LOSS DE PICKS
================================================================================

✓ 4 picks listos para actualizar

Pick #1: Real Madrid vs Manchester City
  Resultado: 2-1 (Total: 3 goles)
  Apuesta: GL2.5 OVER @ 2.15
  Stake: 5,000 CLP
  ✅ Resultado: WON
  💰 Profit/Loss: +5,750 CLP
  ✓ Actualizado

...

================================================================================
RESUMEN DE PICKS ACTUALIZADOS
================================================================================
Total: 4 picks
✅ Ganados: 3
❌ Perdidos: 1
💰 Profit total: +10,250 CLP
================================================================================
```

## Solución de Problemas

### "No hay picks listos para actualizar"

Esto significa que:
- Los partidos aún no terminaron (status != 'FT')
- Los resultados no se sincronizaron desde la API

**Solución**: Esperar a que terminen los partidos y ejecutar de nuevo

### "Sin datos" en API-Football

Esto puede pasar si:
- No hay partidos hoy en esa liga
- La API no tiene datos para la fecha (ej: fechas futuras simuladas)

**Solución**: En producción real esto no pasa. Para testing, simular resultados manualmente.

### Error de conexión a API

**Solución**: Verificar:
- API keys en `.env`
- Conexión a internet
- Límites de requests no excedidos

## Recomendaciones

1. **Primeras semanas**: Ejecutar manualmente para familiarizarte
2. **Después**: Configurar Task Scheduler para automatizar
3. **Monitorear**: Revisar logs ocasionalmente
4. **Backup**: El sistema guarda todo en DB, no se pierde nada

## Ventajas del Sistema Automático

✅ No necesitas actualizar resultados manualmente
✅ No necesitas calcular profit/loss manualmente
✅ Siempre tienes métricas actualizadas
✅ Puedes ver performance en tiempo real
✅ CLV se calcula automáticamente
✅ Historial completo guardado en DB
