# Sistema Completo de Value Betting - Resumen Ejecutivo

## 🎯 Estado Actual del Sistema

### ✅ Funcionalidades Implementadas

1. **Odds Automáticas desde API-Football**
   - Extracción automática de cuotas de totales (Over/Under)
   - Múltiples líneas de gol por partido (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5)
   - Bookmakers preferidos: Bet365, 1xBet, Betfair, William Hill, Pinnacle, Unibet
   - Sin ingreso manual necesario

2. **Selección Inteligente de Picks**
   - Solo 1 pick por partido (el de mayor valor esperado)
   - Cálculo de EV: (Prob_Ganar × Ganancia) - (Prob_Perder × Pérdida)
   - Balancea automáticamente edge, cuota y probabilidad

3. **Modelo xG Real**
   - Cálculo de Expected Goals basado en datos históricos
   - Simulación con distribución de Poisson
   - Detección de value bets (edge >= 5%)

4. **Normalización de Nombres**
   - Todos los nombres en mayúsculas sin acentos
   - Matching consistente entre APIs
   - Mapeo de equipos y ligas

5. **Sincronización con API-Football**
   - 12 ligas con alta confianza (≥50 partidos históricos)
   - 4,195 partidos en DB (3,530 finalizados, 597 futuros)
   - Actualización automática de resultados

## 📊 Formato de Picks

Cada pick muestra claramente:
```
📊 Goal Line 2.5 OVER @ 2.2 (Bet365)
🎯 Edge: 8.5% | 💰 Stake: 5,000 CLP | 📈 EV: +2,313 CLP
```

## 🚀 Workflow Diario (2 Scripts)

### Mañana (Una vez al día)

```bash
# 1. Actualizar resultados de ayer
py auto_update_system.py

# 2. Generar picks de hoy con odds automáticas
py workflow_con_odds_automaticas.py --high-confidence
```

### Durante el día (cuando quieras)

```bash
# Ver performance
py view_performance.py
```

## 🔧 Componentes Clave

### 1. `workflow_con_odds_automaticas.py`
- Obtiene fixtures del día de ligas con alta confianza
- Consulta odds automáticamente desde API-Football por liga
- Extrae cuotas de totales usando `OddsExtractor`
- Guarda odds en tabla `odds_data`
- Calcula xG con modelo real
- Detecta value bets (edge ≥ 5%)
- Selecciona el mejor pick por partido usando `PickSelector`
- Guarda picks en `value_picks`

### 2. `src/pick_selector.py`
- Calcula valor esperado (EV) de cada apuesta
- Selecciona el mejor pick por partido
- Soporta múltiples criterios: EV, edge, odds, probabilidad

### 3. `src/odds_extractor.py`
- Extrae cuotas de totales desde API-Football
- Soporta múltiples bookmakers
- Identifica mercado "Goals Over/Under" (ID 5)
- Agrupa Over/Under por línea de gol

### 4. `view_performance.py`
- Muestra métricas generales (hit rate, ROI, profit)
- Performance por competición
- Performance por rango de edge
- Performance por goal line
- Últimos 10 picks con formato mejorado

## 📈 Ligas con Alta Confianza

| Liga | Partidos Históricos | Temporada |
|------|---------------------|-----------|
| Champions League | 268 | 2025-2026 |
| Europa League | 258 | 2025-2026 |
| Conference League | 396 | 2025-2026 |
| La Liga | 380 | 2025-2026 |
| Ligue 1 | 306 | 2025-2026 |
| Brasileirão | 380 | 2025-2026 |
| Liga Argentina | 510 | 2025-2026 |
| Primera División Chile | 252 | 2025-2026 |
| Copa Libertadores | 155 | 2025-2026 |
| Copa Sudamericana | 157 | 2025-2026 |

**Total:** 12 ligas con ≥50 partidos finalizados

## 💡 Ventajas del Sistema

1. **Automatización completa:** Sin ingreso manual de cuotas
2. **Análisis exhaustivo:** Múltiples líneas de gol por partido
3. **Selección inteligente:** Solo el mejor pick por partido (basado en EV)
4. **Formato claro:** Línea de gol visible en cada pick
5. **Alta confianza:** Solo ligas con datos suficientes
6. **Eficiencia de API:** 5-10 requests/día (90-95% de margen)

## 📊 Uso de API

| Acción | Requests | Frecuencia |
|--------|----------|------------|
| Actualizar resultados | 1-2 | 1 vez/día |
| Generar picks con odds | 2-3 por liga | 1 vez/día |
| Ver performance | 0 | Ilimitado |
| **TOTAL DIARIO** | **~5-10** | |

**Margen:** 90-95 requests disponibles de 100/día

## 🎯 Criterios de Selección

### Valor Esperado (EV)
```
EV = (Prob_Ganar × Ganancia) - (Prob_Perder × Pérdida)
```

El sistema selecciona automáticamente el pick con mayor EV por partido, balanceando:
- Edge (diferencia entre probabilidad del modelo y del mercado)
- Cuota (potencial de ganancia)
- Probabilidad (confianza del modelo)

### Ejemplo de Selección

Para un partido con múltiples value bets:
- GL1.5 UNDER @ 3.5 (Edge 6%, EV +1,200 CLP)
- GL2.5 UNDER @ 2.2 (Edge 8%, EV +2,313 CLP) ← **SELECCIONADO**
- GL3.5 UNDER @ 1.8 (Edge 10%, EV +1,800 CLP)

El sistema elige GL2.5 porque tiene el mayor valor esperado, aunque GL3.5 tiene mayor edge.

## 📁 Estructura de Base de Datos

### Tablas Principales

1. **matches:** Partidos sincronizados con columnas normalizadas
2. **odds_data:** Cuotas obtenidas automáticamente
3. **value_picks:** Picks generados con toda la información
4. **team_mapping:** Mapeo de nombres de equipos
5. **league_mapping:** Mapeo de nombres de ligas
6. **leagues:** Información de ligas sincronizadas

### Vistas de Performance

1. **picks_performance:** Métricas generales
2. **picks_performance_by_competition:** Por liga
3. **picks_performance_by_edge_range:** Por rango de edge
4. **picks_performance_by_goal_line:** Por línea de gol

## 🔍 Comandos Útiles

### Sincronización
```bash
# Sincronizar liga específica
py sync_leagues.py --league "Champions League" --season 2025

# Listar ligas pre-configuradas
py sync_leagues.py --list

# Descubrir todas las ligas disponibles
py sync_leagues.py --discover
```

### Diagnóstico
```bash
# Ver próximos partidos
py view_upcoming_matches.py

# Verificar estadísticas de ligas
py check_all_leagues_stats.py

# Ver picks pendientes
py check_pending_picks.py
```

## 🎓 Conceptos Clave

### Edge
Diferencia entre la probabilidad del modelo y la del mercado:
```
Edge = Prob_Modelo - Prob_Mercado
```

### Valor Esperado (EV)
Ganancia/pérdida esperada a largo plazo:
```
EV = (Prob_Ganar × Ganancia) - (Prob_Perder × Pérdida)
```

### CLV (Closing Line Value)
Diferencia entre odds de apertura y cierre:
```
CLV = (Closing_Odds - Opening_Odds) / Opening_Odds
```

### ROI (Return on Investment)
Retorno sobre inversión:
```
ROI = (Profit / Total_Apostado) × 100
```

## 🚨 Troubleshooting

### "No hay partidos para hoy"
```bash
py view_upcoming_matches.py  # Verificar partidos sincronizados
py sync_leagues.py --league "Champions League" --season 2025  # Sincronizar
```

### "No se encontraron odds"
- Verificar que la liga esté sincronizada en API-Football
- Verificar que el partido tenga odds disponibles en la API
- Ejecutar nuevamente más tarde (las odds pueden aparecer más cerca del partido)

### "Picks pendientes sin actualizar"
```bash
py auto_update_system.py  # Actualizar automáticamente
```

## 📝 Notas Importantes

1. **Zona horaria:** Sistema usa Chile (UTC-3/UTC-4), DB en UTC
2. **Stake fijo:** 5,000 CLP por pick
3. **Threshold de edge:** 5% mínimo para value bets
4. **Alta confianza:** ≥50 partidos históricos finalizados
5. **API-Football key:** Configurada en `.env`

---

**Última actualización:** 2026-03-12  
**Versión:** 2.0 (Sistema con odds automáticas y selección inteligente)  
**Estado:** Producción
