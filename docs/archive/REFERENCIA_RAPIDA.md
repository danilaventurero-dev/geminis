# Referencia Rápida - Sistema de Value Betting

## 🚀 Comandos Diarios (Solo 2)

```bash
# 1. Actualizar resultados de ayer
py auto_update_system.py

# 2. Generar picks de hoy (CON ODDS AUTOMÁTICAS)
py workflow_con_odds_automaticas.py --high-confidence
```

## 📊 Ver Resultados

```bash
# Ver performance completa
py view_performance.py
```

## 🎯 Lo Que Hace el Sistema Automáticamente

### `workflow_con_odds_automaticas.py --high-confidence`

1. ✅ Busca partidos de hoy en ligas con ≥50 partidos históricos
2. ✅ Obtiene cuotas automáticamente desde API-Football
3. ✅ Analiza 7-8 líneas de gol por partido (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5)
4. ✅ Calcula xG con el modelo real
5. ✅ Detecta value bets (edge ≥ 5%)
6. ✅ Selecciona el MEJOR pick por partido (basado en valor esperado)
7. ✅ Guarda picks en DB

**Resultado:** 1 pick por partido con el mayor valor esperado

## 📋 Formato de Picks

```
⭐ Panathinaikos vs Real Betis
   xG: Home 1.45, Away 1.32
   📊 Goal Line 2.5 UNDER @ 2.2 (Bet365)
   Prob Modelo: 58.3% | Prob Mercado: 45.5%
   🎯 Edge: 12.8% | 💰 Stake: 5,000 CLP | 📈 EV: +2,313 CLP
```

## 🎓 Conceptos Clave

### Edge
Diferencia entre probabilidad del modelo y del mercado
- **Edge ≥ 15%:** Alta confianza ⭐
- **Edge 8-15%:** Confianza media ✅
- **Edge 5-8%:** Confianza baja ⚠️

### Valor Esperado (EV)
Ganancia/pérdida esperada a largo plazo
- **EV positivo:** Apuesta rentable a largo plazo
- **EV mayor = Mejor pick**

### Goal Line (GL)
Línea de gol para apuesta Over/Under
- **GL 2.5 OVER:** Más de 2.5 goles en el partido
- **GL 2.5 UNDER:** Menos de 2.5 goles en el partido

## 🔧 Parámetros del Workflow

### `--high-confidence` (RECOMENDADO)
Solo ligas con ≥50 partidos históricos finalizados
```bash
py workflow_con_odds_automaticas.py --high-confidence
```

### Sin parámetros
Todas las ligas sincronizadas
```bash
py workflow_con_odds_automaticas.py
```

## 📊 Ligas con Alta Confianza

- Champions League
- Europa League
- Conference League
- La Liga
- Ligue 1
- Brasileirão
- Liga Argentina
- Primera División Chile
- Copa Libertadores
- Copa Sudamericana

**Total:** 12 ligas

## 💡 Tips

1. **Ejecuta por la mañana:** Antes de que empiecen los partidos
2. **Usa --high-confidence:** Solo ligas con datos suficientes
3. **Confía en el sistema:** Selecciona automáticamente el mejor pick
4. **Revisa el EV:** Mayor EV = Mejor valor a largo plazo
5. **Stake fijo:** 5,000 CLP por pick

## 🚨 Troubleshooting Rápido

### "No hay partidos para hoy"
```bash
py view_upcoming_matches.py  # Ver partidos sincronizados
```

### "No se encontraron odds"
- Las odds pueden no estar disponibles aún
- Ejecuta nuevamente más cerca del partido

### "Picks pendientes sin actualizar"
```bash
py auto_update_system.py  # Actualiza automáticamente
```

## 📈 Uso de API

- **Actualizar resultados:** 1-2 requests
- **Generar picks:** 2-3 requests por liga
- **Total diario:** ~5-10 requests
- **Límite:** 100 requests/día
- **Margen:** 90-95 requests disponibles

## 🎯 Selección de Picks

El sistema selecciona automáticamente el mejor pick por partido usando:

```
EV = (Prob_Ganar × Ganancia) - (Prob_Perder × Pérdida)
```

Esto balancea:
- **Edge:** Ventaja sobre el mercado
- **Cuota:** Potencial de ganancia
- **Probabilidad:** Confianza del modelo

## 📁 Archivos de Documentación

- **WORKFLOW_DIARIO.md:** Guía completa paso a paso
- **WORKFLOW_DIARIO_OPTIMIZADO.md:** Optimización de uso de API
- **SISTEMA_COMPLETO.md:** Resumen ejecutivo del sistema
- **REFERENCIA_RAPIDA.md:** Este archivo (referencia rápida)

---

**Última actualización:** 2026-03-12  
**Versión:** 2.0 - Sistema con odds automáticas
