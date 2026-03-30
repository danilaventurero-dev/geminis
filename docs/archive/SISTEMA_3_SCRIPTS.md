# Sistema de Value Betting - 3 Scripts Únicos

## 🎯 Filosofía del Sistema

El sistema está diseñado para ser simple y eficiente, usando solo **3 scripts principales** para el workflow diario.

---

## 📋 Los 3 Scripts Principales

### 1️⃣ `auto_update_system.py` - Actualizar Resultados

**Propósito**: Sincronizar resultados de partidos y actualizar picks

**Funcionalidad**:
- Sincroniza resultados desde API-Football (Champions, La Liga, Premier, Bundesliga, Serie A)
- Sincroniza resultados desde The Odds API (Libertadores, Liga Argentina, Brasileirão)
- Actualiza automáticamente profit/loss de picks
- **NUEVO**: Si las APIs no tienen resultados, pide ingreso manual automáticamente
- Calcula CLV (Closing Line Value)

**Cuándo ejecutar**: Después de que terminen los partidos del día anterior

**Comando**:
```bash
py auto_update_system.py
```

**Salida**:
- Partidos actualizados desde APIs
- Picks actualizados automáticamente
- Picks pendientes con ingreso manual (si es necesario)
- Resumen de actualizaciones

---

### 2️⃣ `workflow_completo_con_modelo.py` - Generar Picks

**Propósito**: Encontrar value bets para los partidos de hoy

**Funcionalidad**:
- Busca partidos de HOY en zona horaria de Chile
- Verifica cuotas existentes en DB
- Pide cuotas solo para partidos nuevos
- Calcula Expected Goals (xG) con modelo real
- Simula partidos con distribución de Poisson
- Detecta value bets (edge >= 5%)
- Guarda picks automáticamente en DB

**Cuándo ejecutar**: Por la mañana o cuando quieras generar picks

**Comando**:
```bash
py workflow_completo_con_modelo.py
```

**Salida**:
- Partidos encontrados para hoy
- Cuotas verificadas/solicitadas
- xG calculados
- Value bets detectados (clasificados por confianza)
- Total a apostar

---

### 3️⃣ `view_performance.py` - Ver Métricas

**Propósito**: Visualizar performance del sistema

**Funcionalidad**:
- Performance general (hit rate, ROI, profit)
- Performance por competición
- Performance por rango de edge
- Performance por goal line
- Últimos 10 picks

**Cuándo ejecutar**: Después de actualizar resultados, o cuando quieras ver métricas

**Comando**:
```bash
py view_performance.py
```

**Salida**:
- Métricas generales
- Desglose por liga
- Desglose por edge
- Desglose por goal line
- Historial reciente

---

## 🔄 Workflow Diario Completo

```bash
# PASO 1: Actualizar resultados de ayer
py auto_update_system.py
# → Sincroniza desde APIs
# → Si no hay info, pide ingreso manual
# → Actualiza profit/loss automáticamente

# PASO 2: Generar picks de hoy
py workflow_completo_con_modelo.py
# → Encuentra partidos de hoy
# → Pide cuotas si es necesario
# → Calcula xG y detecta value bets

# PASO 3: Ver performance
py view_performance.py
# → Muestra métricas actualizadas
```

---

## 🛠️ Scripts Adicionales (Diagnóstico)

Estos scripts son opcionales y se usan solo para diagnóstico o mantenimiento:

- `check_pending_picks.py` - Verificar picks pendientes
- `fix_pending_picks.py` - Arreglar picks con resultados en DB
- `normalize_argentina_league_names.py` - Normalizar nombres de ligas
- `workflow_for_date.py` - Ver partidos de fecha específica
- `sync_calendars.py` - Sincronizar calendarios (semanal)
- `view_upcoming_matches.py` - Ver próximos partidos

---

## ✨ Ventajas del Sistema de 3 Scripts

### 1. Simplicidad
- Solo 3 comandos para recordar
- Workflow claro y lineal
- Fácil de automatizar

### 2. Integración
- `auto_update_system.py` integra sincronización automática + ingreso manual
- No necesitas decidir cuándo usar cada script
- El sistema detecta automáticamente qué hacer

### 3. Eficiencia
- Cada script tiene un propósito claro
- No hay redundancia
- Flujo optimizado

### 4. Mantenibilidad
- Código organizado en 3 módulos principales
- Fácil de entender y modificar
- Scripts de diagnóstico separados

---

## 📊 Performance Actual

**General**:
- 8 picks totales
- 37.5% hit rate
- -7,350 CLP profit
- -18.38% ROI

**Por Liga**:
- **Champions League**: 75% hit rate, +12,650 CLP, ROI 63.25% ⭐
- Liga Argentina: 0% hit rate, -15,000 CLP, ROI -100%
- Copa Libertadores: 0% hit rate, -5,000 CLP, ROI -100%

**Mejor Rango de Edge**:
- Edge 5-8%: 100% hit rate, +13,050 CLP, ROI 130.50% ⭐

---

## 🎓 Lecciones Aprendidas

1. **Zona horaria**: Siempre convertir a UTC antes de comparar fechas en queries
2. **DB es la fuente de verdad**: Si el partido tiene resultado en DB, usarlo
3. **Normalización**: Mantener nombres de ligas consistentes
4. **Integración**: Combinar funcionalidades relacionadas en un solo script
5. **Simplicidad**: Menos scripts = más fácil de usar

---

**Fecha**: 2026-03-11  
**Versión**: 3.0 (Sistema de 3 Scripts)  
**Status**: ✅ Producción
