# Workflow Diario - Sistema de Value Betting

## 📋 Paso a Paso Diario (3 Scripts Únicos)

### 🌅 PASO 1: Actualizar Resultados del Día Anterior
```bash
py auto_update_system.py
```

**El sistema automáticamente:**
- ✓ Sincroniza resultados desde APIs (API-Football y The Odds API)
- ✓ Actualiza status de partidos (NS → FT)
- ✓ Calcula profit/loss de picks automáticamente
- ✓ Actualiza CLV
- ✓ **Si las APIs no tienen resultados, te pide ingreso manual**

**Tú solo debes:**
- Dejar que el sistema sincronice automáticamente
- Si hay picks pendientes sin info en APIs, ingresar los resultados manualmente cuando te lo pida

---

### 🎯 PASO 2: Generar Picks para Hoy (CON ODDS AUTOMÁTICAS)
```bash
py workflow_con_odds_automaticas.py --high-confidence
```

**El sistema automáticamente:**
- ✓ Busca partidos de HOY en Chile de ligas con alta confianza (≥50 partidos históricos)
- ✓ **Obtiene cuotas automáticamente desde API-Football** (múltiples líneas de gol)
- ✓ Guarda todas las odds en DB
- ✓ Calcula xG con el modelo real
- ✓ Detecta value bets en todas las líneas (edge >= 5%)
- ✓ **Selecciona automáticamente el MEJOR pick por partido** (basado en valor esperado)
- ✓ Guarda picks en DB

**Tú solo debes:**
- Ejecutar el script
- Revisar los picks generados (1 por partido)

**💡 Ventajas:**
- Sin ingreso manual de cuotas
- Analiza múltiples líneas de gol automáticamente (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5)
- Selección inteligente del mejor pick por partido usando EV
- Muestra claramente la línea de gol en cada pick

**🎯 Parámetros:**
- `--high-confidence`: Solo ligas con ≥50 partidos históricos (recomendado)
- Sin parámetros: Todas las ligas sincronizadas

---

### 📊 PASO 3: Ver Performance
```bash
py view_performance.py
```

**Muestra:**
- Hit rate y ROI general
- Profit total
- Performance por liga
- Performance por edge range
- Últimos 10 picks

---

## 🔄 Resumen Ultra-Rápido

**Cada día, ejecuta en orden:**

```bash
# 1. Actualizar resultados de ayer (con ingreso manual integrado)
py auto_update_system.py

# 2. Generar picks de hoy (CON ODDS AUTOMÁTICAS)
py workflow_con_odds_automaticas.py --high-confidence

# 3. Ver performance
py view_performance.py
```

**¡Solo 3 scripts!** 🚀

**🆕 Nuevo:** El workflow ahora obtiene cuotas automáticamente desde API-Football y selecciona el mejor pick por partido.


---

## 📊 Comandos Útiles Adicionales (Diagnóstico)

### Ver partidos de una fecha específica
```bash
py workflow_for_date.py 2026-03-12
```

### Ver próximos partidos sincronizados
```bash
py view_upcoming_matches.py
```

### Sincronizar calendarios (una vez por semana)
```bash
py sync_calendars.py
```

### Verificar picks pendientes (diagnóstico)
```bash
py check_pending_picks.py
```

### Arreglar picks con resultados en DB (diagnóstico)
```bash
py fix_pending_picks.py
```

### Normalizar nombres de ligas (si es necesario)
```bash
py normalize_argentina_league_names.py
```

---

## 💡 Tips Importantes

### 1. Sistema de 3 Scripts
El workflow diario usa solo 3 scripts principales:
- `auto_update_system.py` - Actualiza resultados (con ingreso manual integrado)
- `workflow_con_odds_automaticas.py` - Genera picks con odds automáticas desde API-Football
- `view_performance.py` - Muestra métricas

### 2. Ingreso Manual Integrado
`auto_update_system.py` ahora detecta automáticamente picks pendientes sin resultados en APIs y te pide ingresarlos manualmente. No necesitas ejecutar un script separado.

### 3. Zona Horaria
- El sistema usa zona horaria de Chile automáticamente
- Las fechas en DB están en UTC (correcto)
- El sistema convierte automáticamente para mostrar

### 4. Cuotas (AUTOMÁTICAS)
- **Se obtienen automáticamente desde API-Football**
- Se guardan en DB con múltiples líneas de gol (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5)
- Bookmakers preferidos: Bet365, 1xBet, Betfair, William Hill, Pinnacle, Unibet
- Sin ingreso manual necesario

### 5. Picks (SELECCIÓN INTELIGENTE)
- Se guardan automáticamente en `value_picks`
- **Solo 1 pick por partido** (el de mayor valor esperado)
- Stake fijo de 5,000 CLP por pick
- Formato claro: "📊 Goal Line 2.5 OVER @ 2.2 (Bet365)"
- Muestra EV (valor esperado) de cada pick

### 6. Resultados
- Primero intenta desde APIs automáticamente
- Si no hay info, pide ingreso manual en el mismo script
- Calcula profit/loss automáticamente

### 7. Normalización
- Nombres de ligas normalizados automáticamente
- "Argentina Primera Division" = "Liga Argentina"
- "Liga Profesional Argentina" = "Liga Argentina"

---

## 🔍 Troubleshooting

### "No hay partidos para hoy"
- Verifica que haya partidos sincronizados: `py view_upcoming_matches.py`
- Sincroniza calendarios: `py sync_calendars.py`

### "Me pide cuotas que ya ingresé"
- Hay duplicados, ejecuta: `py find_and_copy_missing_odds.py`

### "Partidos con status 'NS' que ya terminaron"
- Ejecuta: `py update_past_matches_status.py`
- Luego: `py auto_update_system.py`

---

**Última actualización**: 2026-03-10  
**Zona horaria**: Chile (UTC-3 en verano, UTC-4 en invierno)

## 🔍 Troubleshooting

### "No hay partidos para hoy"
- Verifica que haya partidos sincronizados: `py view_upcoming_matches.py`
- Sincroniza calendarios: `py sync_calendars.py`

### "Me pide cuotas que ya ingresé"
- Hay duplicados, ejecuta: `py find_and_copy_missing_odds.py`

### "Picks pendientes que ya terminaron"
1. Ejecuta: `py check_pending_picks.py` (diagnosticar)
2. Ejecuta: `py fix_pending_picks.py` (arreglar automáticamente)
3. Si persiste: `py update_results_manual.py` (ingreso manual)

### "Ligas con nombres diferentes"
- Ejecuta: `py normalize_argentina_league_names.py`
- Normaliza todos los nombres de ligas argentinas

---

**Última actualización**: 2026-03-12  
**Zona horaria**: Chile (UTC-3 en verano, UTC-4 en invierno)  
**Versión**: 2.0 - Sistema con odds automáticas y selección inteligente de picks  
**Nuevo**: Obtención automática de cuotas desde API-Football y selección del mejor pick por partido usando valor esperado (EV)
