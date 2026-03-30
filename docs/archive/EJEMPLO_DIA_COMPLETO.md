# 📖 Ejemplo de Día Completo - Paso a Paso

**Fecha:** Martes 10 de Marzo, 2026  
**Partidos del día:** 4 partidos de ejemplo

---

## 🌅 9:00 AM - Obtener Partidos del Día

**Ejecuto:**
```bash
py -c "from src.workflow.match_retriever import MatchRetriever; from src.database_manager import DatabaseManager; db = DatabaseManager(); retriever = MatchRetriever(db); matches = retriever.get_todays_matches(); [print(f'{m.home_team} vs {m.away_team} ({m.competition})') for m in matches]"
```

**Resultado:**
```
Barcelona vs Real Madrid (La Liga)
Atletico Madrid vs Getafe (La Liga)
Bayern Munich vs Borussia Dortmund (Bundesliga)
Manchester City vs Liverpool (Champions League)
```

**Acción:** Anoto estos 4 partidos en mi lista

---

## 🔍 9:15 AM - Buscar Cuotas en Betsson

Voy a Betsson.com y busco cada partido:

### Partido 1: Barcelona vs Real Madrid
- **Goal line 2.5:** Over 1.85 / Under 2.05
- **Goal line 3.5:** Over 2.75 / Under 1.45
- ✅ 2 goal lines disponibles (partido ofensivo)

### Partido 2: Atletico Madrid vs Getafe
- **Goal line 2.5:** Over 2.20 / Under 1.70
- ✅ Solo 1 goal line (equipos defensivos)

### Partido 3: Bayern Munich vs Borussia Dortmund
- **Goal line 2.5:** Over 1.65 / Under 2.30
- **Goal line 3.5:** Over 2.40 / Under 1.60
- **Goal line 4.5:** Over 4.00 / Under 1.25
- ✅ 3 goal lines disponibles (partido muy ofensivo)

### Partido 4: Manchester City vs Liverpool
- **Goal line 2.5:** Over 1.90 / Under 1.95
- **Goal line 3.5:** Over 2.90 / Under 1.42
- ✅ 2 goal lines disponibles

**Total:** 4 partidos, 8 goal lines

---

## 💾 10:00 AM - Ingresar Cuotas al Sistema

Creo archivo `odds_input.csv`:

```csv
match_id,home_team,away_team,competition,goal_line,over_odds,under_odds
match_001,Barcelona,Real Madrid,La Liga,2.5,1.85,2.05
match_001,Barcelona,Real Madrid,La Liga,3.5,2.75,1.45
match_002,Atletico Madrid,Getafe,La Liga,2.5,2.20,1.70
match_003,Bayern Munich,Borussia Dortmund,Bundesliga,2.5,1.65,2.30
match_003,Bayern Munich,Borussia Dortmund,Bundesliga,3.5,2.40,1.60
match_003,Bayern Munich,Borussia Dortmund,Bundesliga,4.5,4.00,1.25
match_004,Manchester City,Liverpool,Champions League,2.5,1.90,1.95
match_004,Manchester City,Liverpool,Champions League,3.5,2.90,1.42
```

**Cargo el archivo:**
```bash
py -c "from src.workflow.manual_odds_input import ManualOddsInput; from src.database_manager import DatabaseManager; db = DatabaseManager(); input_handler = ManualOddsInput(db); input_handler.load_from_csv('odds_input.csv')"
```

**Resultado:**
```
✓ 8 goal lines cargados para 4 partidos
```

---

## 🤖 10:30 AM - Ejecutar Análisis

**Ejecuto:**
```bash
py -c "from src.workflow.workflow_orchestrator import WorkflowOrchestrator; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; db = DatabaseManager(); logger = WorkflowLogger(); config = {'edge_threshold': 0.05}; orchestrator = WorkflowOrchestrator(db, logger, config); summary = orchestrator.run_daily_workflow()"
```

**Resultado:**
```
Procesando partidos del día...

✓ Barcelona vs Real Madrid
  - Goal line 2.5: Margin removed, prediction generated
  - Goal line 3.5: Margin removed, prediction generated

✓ Atletico Madrid vs Getafe
  - Goal line 2.5: Margin removed, prediction generated

✓ Bayern Munich vs Borussia Dortmund
  - Goal line 2.5: Margin removed, prediction generated
  - Goal line 3.5: Margin removed, prediction generated
  - Goal line 4.5: Margin removed, prediction generated

✓ Manchester City vs Liverpool
  - Goal line 2.5: Margin removed, prediction generated
  - Goal line 3.5: Margin removed, prediction generated

Workflow completado:
- Partidos procesados: 4
- Goal lines procesados: 8
- Predicciones generadas: 8
- Value bets identificados: 5
```

---

## 📊 10:35 AM - Ver Value Bets

**Ejecuto:**
```bash
py -c "from src.database_manager import DatabaseManager; from datetime import date; db = DatabaseManager(); bets = db.get_value_bets_by_date(date.today()); [print(f'{b.match_id} - GL{b.goal_line} {b.bet_type.upper()}: Edge {b.edge:.1%}, Cuota {b.market_odds}, Stake {b.stake}€') for b in bets]"
```

**Resultado:**
```
Value Bets encontrados: 5

match_001 - GL2.5 OVER: Edge 6.5%, Cuota 1.85, Stake 10.5€
match_001 - GL3.5 OVER: Edge 5.2%, Cuota 2.75, Stake 8.2€
match_003 - GL2.5 OVER: Edge 7.1%, Cuota 1.65, Stake 12.3€
match_003 - GL3.5 OVER: Edge 5.8%, Cuota 2.40, Stake 9.5€
match_004 - GL2.5 OVER: Edge 5.3%, Cuota 1.90, Stake 8.8€
```

**Análisis:**
- Barcelona vs Real Madrid: 2 value bets (ambos OVER)
- Bayern vs Dortmund: 2 value bets (ambos OVER)
- Man City vs Liverpool: 1 value bet (OVER 2.5)
- Atletico vs Getafe: Sin value bets

**Total a apostar:** 49.3€

---

## 💰 10:45 AM - Colocar Apuestas

Voy a Betsson y coloco las apuestas:

1. ✅ Barcelona vs Real Madrid - Over 2.5 @ 1.85 - 10.5€
2. ✅ Barcelona vs Real Madrid - Over 3.5 @ 2.75 - 8.2€
3. ✅ Bayern vs Dortmund - Over 2.5 @ 1.65 - 12.3€
4. ✅ Bayern vs Dortmund - Over 3.5 @ 2.40 - 9.5€
5. ✅ Man City vs Liverpool - Over 2.5 @ 1.90 - 8.8€

**Total apostado:** 49.3€

---

## 🕐 TARDE - Actualizar Cuotas de Cierre

### 19:45 (15 min antes del Barcelona vs Real Madrid)

Reviso cuotas finales en Betsson:
- Goal line 2.5: Over 1.80 / Under 2.10
- Goal line 3.5: Over 2.70 / Under 1.48

**Actualizo:**
```bash
py -c "from src.workflow.manual_odds_input import ManualOddsInput; from src.database_manager import DatabaseManager; db = DatabaseManager(); input_handler = ManualOddsInput(db); input_handler.add_closing_odds(match_id='match_001', goal_line=2.5, over_odds=1.80, under_odds=2.10); input_handler.add_closing_odds(match_id='match_001', goal_line=3.5, over_odds=2.70, under_odds=1.48)"
```

**CLV calculado:**
- GL 2.5: Aposté @ 1.85, cerró @ 1.80 → CLV = -2.7% (negativo, pero normal)
- GL 3.5: Aposté @ 2.75, cerró @ 2.70 → CLV = -1.8%

Repito para los otros 3 partidos...

---

## 🏁 NOCHE - Actualizar Resultados

### 23:00 - Todos los partidos terminaron

**Resultados finales:**
- Barcelona 2-2 Real Madrid = 4 goles
- Atletico Madrid 1-0 Getafe = 1 gol
- Bayern Munich 3-2 Borussia Dortmund = 5 goles
- Manchester City 2-1 Liverpool = 3 goles

**Actualizo todos los resultados:**
```bash
py -c "from src.workflow.result_tracker import ResultTracker; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; from datetime import date; db = DatabaseManager(); logger = WorkflowLogger(); tracker = ResultTracker(db, logger); tracker.update_all_results_for_date(date.today())"
```

**Resultado:**
```
Actualizando resultados...

✓ Barcelona vs Real Madrid: 2-2 (4 goles)
  - Goal line 2.5 OVER: WON ✓
  - Goal line 3.5 OVER: WON ✓

✓ Atletico Madrid vs Getafe: 1-0 (1 gol)
  - Goal line 2.5 UNDER: WON (no apostado)

✓ Bayern Munich vs Borussia Dortmund: 3-2 (5 goles)
  - Goal line 2.5 OVER: WON ✓
  - Goal line 3.5 OVER: WON ✓
  - Goal line 4.5 OVER: WON (no apostado)

✓ Manchester City vs Liverpool: 2-1 (3 goles)
  - Goal line 2.5 OVER: WON ✓
  - Goal line 3.5 UNDER: WON (no apostado)

Resultados actualizados: 4 partidos, 8 goal lines
```

---

## 📈 23:05 - Ver Métricas del Día

**Ejecuto:**
```bash
py -c "from src.workflow.metrics_calculator import MetricsCalculator; from src.database_manager import DatabaseManager; from datetime import date; db = DatabaseManager(); calc = MetricsCalculator(db); report = calc.generate_daily_report(date.today()); print(f'Métricas del día:'); print(f'Total apostado: {report.total_stake}€'); print(f'Ganancia/Pérdida: {report.total_profit}€'); print(f'ROI: {report.roi:.2f}%'); print(f'Apuestas ganadoras: {report.won_bets}/{report.total_bets}')"
```

**Resultado:**
```
Métricas del día:
Total apostado: 49.30€
Ganancia/Pérdida: +11.85€
ROI: 24.04%
Apuestas ganadoras: 5/5
```

**Desglose de ganancias:**
1. Barcelona GL2.5 @ 1.85: +8.93€
2. Barcelona GL3.5 @ 2.75: +14.35€
3. Bayern GL2.5 @ 1.65: +7.99€
4. Bayern GL3.5 @ 2.40: +13.30€
5. Man City GL2.5 @ 1.90: +7.92€

**Total ganado:** 52.49€  
**Total apostado:** 49.30€  
**Ganancia neta:** +11.85€

---

## 📊 Análisis del Día

### ✅ Lo que funcionó bien:

1. **Identificación de value bets:** 5/8 goal lines tenían value
2. **Selección de partidos:** Todos los OVER ganaron
3. **Manejo de goal lines:** Procesamos correctamente 1-3 lines por partido
4. **ROI del día:** 24% (excelente)

### 📝 Observaciones:

1. **Atletico vs Getafe:** No tenía value bets, y efectivamente fue bajo scoring (1 gol)
2. **Bayern vs Dortmund:** Tenía 3 goal lines, apostamos 2, ambos ganaron
3. **CLV:** Ligeramente negativo (-2%), pero normal en un día
4. **Tasa de acierto:** 100% (5/5) - excepcional, no siempre será así

### 🎯 Para mañana:

- Continuar con el mismo proceso
- Monitorear CLV a largo plazo
- Ajustar stakes si es necesario

---

## 📋 Resumen del Día

| Métrica | Valor |
|---------|-------|
| Partidos analizados | 4 |
| Goal lines procesados | 8 |
| Value bets identificados | 5 |
| Apuestas colocadas | 5 |
| Total apostado | 49.30€ |
| Apuestas ganadoras | 5/5 (100%) |
| Ganancia neta | +11.85€ |
| ROI | 24.04% |
| Tiempo invertido | ~1.5 horas |

---

## 💡 Lecciones del Día

1. ✅ **Goal lines dinámicos funcionan:** Cada partido tuvo diferente número de lines
2. ✅ **Sistema identifica value correctamente:** 5/5 apuestas ganaron
3. ✅ **Proceso es eficiente:** 1.5 horas para todo el workflow
4. ✅ **Manual input es viable:** Mientras no haya scraping automático

---

**Este es un ejemplo de un día exitoso. No todos los días serán así, pero el proceso es el mismo.**

**Siguiente paso:** Repetir mañana con nuevos partidos 🚀
