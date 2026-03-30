# Changelog - Sistema de Value Betting

## [2.0.0] - 2026-03-12

### 🎉 Nuevas Funcionalidades

#### Odds Automáticas desde API-Football
- ✅ Extracción automática de cuotas de totales (Over/Under)
- ✅ Múltiples líneas de gol por partido (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5)
- ✅ Bookmakers preferidos: Bet365, 1xBet, Betfair, William Hill, Pinnacle, Unibet
- ✅ Sin ingreso manual necesario

**Módulos creados:**
- `src/odds_extractor.py` - Extractor de cuotas desde API-Football
- `src/odds_fetcher.py` - Obtención de odds de múltiples fixtures

#### Selección Inteligente de Picks
- ✅ Solo 1 pick por partido (el de mayor valor esperado)
- ✅ Cálculo de EV: (Prob_Ganar × Ganancia) - (Prob_Perder × Pérdida)
- ✅ Balancea automáticamente edge, cuota y probabilidad

**Módulos creados:**
- `src/pick_selector.py` - Selector de mejor pick por partido

#### Workflow Automatizado
- ✅ `workflow_con_odds_automaticas.py` - Workflow completo con odds automáticas
- ✅ Parámetro `--high-confidence` para filtrar ligas con ≥50 partidos históricos
- ✅ Integración completa con `OddsExtractor` y `PickSelector`

### 🔧 Mejoras

#### Formato de Picks Mejorado
- ✅ Línea de gol claramente visible: "📊 Goal Line 2.5 OVER @ 2.2 (Bet365)"
- ✅ Muestra valor esperado (EV) de cada pick
- ✅ Símbolos de estado: ✓ (ganado), ✗ (perdido), ○ (void), ⏳ (pendiente)

#### Actualización de `view_performance.py`
- ✅ Formato mejorado con línea de gol visible
- ✅ Muestra EV en picks
- ✅ Mejor visualización de resultados

### 📚 Documentación

#### Nuevos Documentos
- ✅ `SISTEMA_COMPLETO.md` - Resumen ejecutivo del sistema
- ✅ `REFERENCIA_RAPIDA.md` - Guía de referencia rápida
- ✅ `CHANGELOG.md` - Este archivo

#### Documentos Actualizados
- ✅ `WORKFLOW_DIARIO.md` - Actualizado con nuevo workflow
- ✅ `WORKFLOW_DIARIO_OPTIMIZADO.md` - Actualizado con odds automáticas

### 🎯 Impacto

**Antes (v1.0):**
- Ingreso manual de cuotas (1 línea por partido)
- Múltiples picks por partido (sin selección)
- Formato de picks sin línea de gol clara

**Después (v2.0):**
- Odds automáticas (7-8 líneas por partido)
- Solo 1 pick por partido (selección inteligente)
- Formato claro con línea de gol y EV

**Ejemplo de mejora:**

```
ANTES:
✓ Panathinaikos vs Real Betis - GL1.5 UNDER guardado
✓ Panathinaikos vs Real Betis - GL2.5 UNDER guardado
✓ Panathinaikos vs Real Betis - GL3.5 UNDER guardado
✓ Panathinaikos vs Real Betis - GL4.5 UNDER guardado

DESPUÉS:
⭐ Panathinaikos vs Real Betis
   xG: Home 1.45, Away 1.32
   📊 Goal Line 2.5 UNDER @ 2.2 (Bet365)
   Prob Modelo: 58.3% | Prob Mercado: 45.5%
   🎯 Edge: 12.8% | 💰 Stake: 5,000 CLP | 📈 EV: +2,313 CLP
```

---

## [1.0.0] - 2026-03-10

### Funcionalidades Iniciales

#### Sistema de Normalización de Nombres
- ✅ Módulo `src/name_normalizer.py`
- ✅ Columnas normalizadas en tablas
- ✅ Matching consistente entre APIs

#### Sincronización con API-Football
- ✅ Script `sync_leagues.py`
- ✅ 12 ligas sincronizadas con alta confianza
- ✅ 4,195 partidos en DB

#### Modelo xG Real
- ✅ Cálculo de Expected Goals
- ✅ Simulación con Poisson
- ✅ Detección de value bets (edge ≥ 5%)

#### Workflow Manual
- ✅ `workflow_completo_con_modelo.py`
- ✅ Ingreso manual de cuotas
- ✅ Generación de picks

#### Sistema de Performance
- ✅ `view_performance.py`
- ✅ Vistas de performance en DB
- ✅ Métricas por liga, edge, goal line

---

## Comparación de Versiones

| Característica | v1.0 | v2.0 |
|----------------|------|------|
| Ingreso de cuotas | Manual | Automático |
| Líneas por partido | 1 | 7-8 |
| Picks por partido | Múltiples | 1 (mejor) |
| Criterio de selección | Manual | Valor Esperado |
| Formato de picks | Básico | Mejorado con EV |
| Uso de API | ~2-3/día | ~5-10/día |
| Documentación | Básica | Completa |

---

## Próximas Mejoras (Roadmap)

### v2.1 (Planificado)
- [ ] Actualización automática de closing odds desde API
- [ ] Cálculo automático de CLV
- [ ] Alertas de picks con alto EV

### v2.2 (Planificado)
- [ ] Dashboard web para visualización
- [ ] Gráficos de performance
- [ ] Exportación de reportes

### v3.0 (Futuro)
- [ ] Machine learning para ajuste de modelo
- [ ] Múltiples estrategias de selección
- [ ] Gestión de bankroll dinámica

---

**Última actualización:** 2026-03-12  
**Versión actual:** 2.0.0  
**Estado:** Producción
