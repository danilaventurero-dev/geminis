# Workflow Diario Optimizado - Sistema con Odds Automáticas

## 🎯 Objetivo
Usar el sistema de odds automáticas desde API-Football para generar picks sin ingreso manual.

## 📅 Comandos Diarios

### 🌅 Por la Mañana (Una vez al día)

**1. Actualizar resultados de ayer:**
```bash
py auto_update_system.py
```

**Qué hace:**
- Sincroniza resultados desde APIs (API-Football y The Odds API)
- Actualiza status de partidos (NS → FT)
- Calcula profit/loss de picks automáticamente
- Actualiza CLV
- Si las APIs no tienen resultados, pide ingreso manual

**2. Generar picks con odds automáticas:**
```bash
py workflow_con_odds_automaticas.py --high-confidence
```

**Qué hace:**
- Busca partidos de hoy en ligas con alta confianza (≥50 partidos históricos)
- **Obtiene cuotas automáticamente desde API-Football** (múltiples líneas de gol)
- Guarda todas las odds en DB
- Calcula xG con el modelo real
- Detecta value bets en todas las líneas (edge >= 5%)
- **Selecciona automáticamente el MEJOR pick por partido** (basado en valor esperado)
- Guarda picks en DB
- **Total: ~2-3 requests de API por liga**

### ⏰ Durante el Día (Opcional)

**3. Ver performance:**
```bash
py view_performance.py
```

**Qué hace:**
- Muestra métricas (ROI, yield, hit rate)
- Performance por liga, edge range, goal line
- Últimos 10 picks con formato mejorado
- **0 requests a la API**

## 📊 Uso de API por Día

| Acción | Requests | Cuándo |
|--------|----------|--------|
| Actualizar resultados | 1-2 | Mañana (1 vez) |
| Generar picks con odds automáticas | 2-3 por liga | Mañana (1 vez) |
| Ver performance | 0 | Cuando quieras |
| **TOTAL DIARIO** | **~5-10** | |

**Nota:** Con 2-3 ligas activas por día, usarás ~5-10 requests, dejando 90-95 requests disponibles.

## 🎯 Ventajas del Sistema

1. **Odds automáticas:** Sin ingreso manual de cuotas
2. **Múltiples líneas:** Analiza 7-8 líneas de gol por partido automáticamente
3. **Selección inteligente:** Solo 1 pick por partido (el de mayor valor esperado)
4. **Formato claro:** "📊 Goal Line 2.5 OVER @ 2.2 (Bet365)"
5. **Valor esperado:** Muestra EV de cada pick para mejor toma de decisiones
6. **Alta confianza:** Filtra ligas con ≥50 partidos históricos

## 🔄 Frecuencia Recomendada

### Actualización de Resultados
- **Diaria:** 1 vez por la mañana
- **Uso:** 1-2 requests
- **Resultado:** Picks actualizados con resultados

### Generación de Picks con Odds Automáticas
- **Diaria:** 1 vez por la mañana
- **Uso:** 2-3 requests por liga activa
- **Resultado:** Picks con odds automáticas y selección inteligente

### Ver Performance
- **Frecuencia:** Cuando quieras
- **Uso:** 0 requests
- **Resultado:** Métricas actualizadas

## 📈 Proyección de Uso Mensual

- **Uso diario:** 5-10 requests (2-3 ligas activas)
- **Uso mensual:** 150-300 requests
- **Límite mensual:** ~3,000 requests (100/día × 30 días)
- **Margen de seguridad:** 90-95% de requests disponibles

## ⚠️ Notas Importantes

1. **El workflow obtiene odds automáticamente** desde API-Football
2. **Selecciona solo 1 pick por partido** (el de mayor valor esperado)
3. **Analiza múltiples líneas de gol** (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5)
4. **Usa modo --high-confidence** para ligas con ≥50 partidos históricos
5. **Los resultados se actualizan automáticamente** con `auto_update_system.py`

## 🚀 Workflow Completo del Día

```bash
# Mañana (9:00 AM)
py auto_update_system.py                              # 1-2 requests
py workflow_con_odds_automaticas.py --high-confidence # 2-3 requests por liga

# Durante el día (cuando quieras)
py view_performance.py                                # 0 requests
```

## 💡 Tips para Optimizar

1. **Usa --high-confidence:** Solo ligas con datos suficientes (≥50 partidos)
2. **Ejecuta una vez al día:** Las odds se guardan en DB
3. **Confía en la selección automática:** El sistema elige el mejor pick por partido usando EV
4. **Revisa el formato de picks:** Línea de gol claramente visible en cada pick

## 🎯 Resultado Final

Con este sistema:
- ✅ Odds automáticas desde API-Football (sin ingreso manual)
- ✅ Análisis de múltiples líneas de gol por partido
- ✅ Selección inteligente del mejor pick por partido (basado en EV)
- ✅ Formato claro con línea de gol visible
- ✅ Usas 5-10 requests por día (90-95% de margen)
- ✅ Sistema completamente automatizado

---

**Última actualización:** 2026-03-12
**Uso estimado:** 5-10 requests/día (2-3 ligas activas)
**Margen de seguridad:** 90-95%
**Nuevo:** Sistema de odds automáticas y selección inteligente de picks
