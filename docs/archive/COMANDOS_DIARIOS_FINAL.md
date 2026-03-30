# Comandos Diarios - Sistema de Value Betting

## Workflow Diario Completo

### 1. Sincronizar Partidos del Día (1 vez por la mañana)

```bash
py sync_multi_source.py
```

Este script:
- Sincroniza partidos de TODAS las ligas configuradas
- Usa API-Football para Champions, La Liga, Premier, etc.
- Usa The Odds API para Copa Libertadores, Liga Argentina, Brasileirão
- Detecta automáticamente la mejor fuente para cada liga
- Guarda partidos en la base de datos

**Uso de API**: ~12 requests (1 por liga)

### 2. Ejecutar Workflow y Generar Picks (1 vez por la mañana)

```bash
py workflow_completo_con_modelo.py
```

Este script:
- Detecta automáticamente TODAS las ligas con partidos hoy
- Verifica cuotas existentes en DB
- Pide cuotas solo para partidos sin cuotas
- Calcula xG con modelo REAL usando datos históricos
- Genera value bets con edge >= 5%
- Guarda picks automáticamente en DB
- Clasifica picks por nivel de confianza (alta/media/baja)

**Uso de API**: 0 requests (trabaja con DB)

### 3. Actualizar Resultados y Profit/Loss (AUTOMÁTICO)

**Opción A: Ejecución Automática (Recomendado)**

Configurar una vez con Task Scheduler:
```bash
setup_auto_update.bat
```

Esto ejecuta `auto_update_system.py` cada 30 minutos automáticamente.

**Opción B: Ejecución Manual**

```bash
py auto_update_system.py
```

Este script hace TODO automáticamente:
1. Sincroniza resultados desde API-Football
2. Sincroniza resultados desde The Odds API
3. Actualiza status de partidos (NS -> FT)
4. Calcula profit/loss de picks
5. Actualiza CLV (Closing Line Value)
6. Muestra resumen completo

**Uso de API**: ~8 requests (solo cuando hay partidos)

Ver documentación completa en: `ACTUALIZACION_AUTOMATICA.md`

### 4. Ver Métricas y Performance

```bash
py view_performance.py
```

Este script muestra:
- Performance general (ROI, yield, hit rate)
- Performance por competición
- Performance por edge range
- Performance por goal line
- CLV promedio
- Últimos 10 picks

**Uso de API**: 0 requests (trabaja con DB)

## Resumen de Uso de API

**Workflow diario:**
- Sincronización de partidos: ~12 requests (1 vez/día)
- Actualización de resultados: ~8 requests (cada 30 min cuando hay partidos)

**Total estimado:** ~20 requests/día

**Límites disponibles:**
- API-Football: 100 requests/día ✅
- The Odds API: 500 requests/mes (~16/día) ✅

## Workflow Simplificado

```bash
# 🌅 Por la mañana (1 vez)
py sync_multi_source.py              # Sincronizar partidos
py workflow_completo_con_modelo.py   # Generar picks

# 🤖 Automático (cada 30 min)
# auto_update_system.py se ejecuta solo si configuraste Task Scheduler

# 📊 Cuando quieras
py view_performance.py               # Ver métricas
```

## Ventajas del Sistema Automático

✅ No necesitas actualizar resultados manualmente
✅ No necesitas calcular profit/loss manualmente
✅ Siempre tienes métricas actualizadas
✅ Puedes ver performance en tiempo real
✅ CLV se calcula automáticamente
✅ Historial completo guardado en DB

---

**Última actualización:** 2026-03-10
**Estado:** ✅ Sistema con actualización automática implementada
