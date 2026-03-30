# ✅ Checklist Diaria - Quick Reference

## 🌅 MAÑANA (9:00 - 11:00) - ~1 hora

### 1️⃣ Obtener Partidos (5 min)
```bash
py -c "from src.workflow.match_retriever import MatchRetriever; from src.database_manager import DatabaseManager; db = DatabaseManager(); retriever = MatchRetriever(db); matches = retriever.get_todays_matches(); [print(f'{m.home_team} vs {m.away_team} ({m.competition})') for m in matches]"
```
📝 Anota los partidos que aparecen

---

### 2️⃣ Buscar Cuotas Manualmente (30-45 min)

Ve a tu bookmaker (Betsson, Bet365, etc.) y busca:

**Por cada partido:**
- ✅ Goal line 2.5: Over ___ / Under ___
- ✅ Goal line 3.5: Over ___ / Under ___ (si disponible)
- ✅ Goal line 4.5: Over ___ / Under ___ (si disponible)

⚠️ **IMPORTANTE:** No todos los partidos tienen las mismas goal lines

**Plantilla rápida:**
```
Partido              | GL  | Over | Under
---------------------|-----|------|-------
Barcelona vs Madrid  | 2.5 | 1.85 | 2.05
Barcelona vs Madrid  | 3.5 | 2.75 | 1.45
Atletico vs Getafe   | 2.5 | 2.20 | 1.70
```

---

### 3️⃣ Ingresar Cuotas (15-30 min)

**Opción A - Manual interactivo:**
```bash
py -m src.workflow.manual_odds_input
```

**Opción B - Desde CSV:**
1. Crea `odds_input.csv`:
```csv
match_id,home_team,away_team,competition,goal_line,over_odds,under_odds
match_001,Barcelona,Real Madrid,La Liga,2.5,1.85,2.05
match_001,Barcelona,Real Madrid,La Liga,3.5,2.75,1.45
```

2. Carga el archivo:
```bash
py -c "from src.workflow.manual_odds_input import ManualOddsInput; from src.database_manager import DatabaseManager; db = DatabaseManager(); input_handler = ManualOddsInput(db); input_handler.load_from_csv('odds_input.csv')"
```

---

### 4️⃣ Ejecutar Análisis (1 min)
```bash
py -c "from src.workflow.workflow_orchestrator import WorkflowOrchestrator; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; db = DatabaseManager(); logger = WorkflowLogger(); config = {'edge_threshold': 0.05}; orchestrator = WorkflowOrchestrator(db, logger, config); summary = orchestrator.run_daily_workflow(); print(f'{summary.value_bets_identified} value bets encontrados')"
```

---

### 5️⃣ Ver Value Bets (5 min)
```bash
py -c "from src.database_manager import DatabaseManager; from datetime import date; db = DatabaseManager(); bets = db.get_value_bets_by_date(date.today()); [print(f'{b.match_id} GL{b.goal_line} {b.bet_type.upper()}: Edge {b.edge:.1%}, Cuota {b.market_odds}, Stake {b.stake}€') for b in bets]"
```

📝 Anota las apuestas que vas a colocar

---

### 6️⃣ Colocar Apuestas (10 min)

Ve a tu bookmaker y coloca las apuestas seleccionadas

---

## 🕐 TARDE (15 min antes de cada partido)

### 7️⃣ Actualizar Cuotas de Cierre (5 min/partido)

```bash
py -c "from src.workflow.manual_odds_input import ManualOddsInput; from src.database_manager import DatabaseManager; db = DatabaseManager(); input_handler = ManualOddsInput(db); input_handler.add_closing_odds(match_id='match_001', goal_line=2.5, over_odds=1.80, under_odds=2.10)"
```

Repite para cada goal line de cada partido

---

## 🌙 NOCHE (Después de los partidos) - ~10 min

### 8️⃣ Actualizar Resultados (5 min)

**Un partido:**
```bash
py -c "from src.workflow.result_tracker import ResultTracker; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; db = DatabaseManager(); logger = WorkflowLogger(); tracker = ResultTracker(db, logger); tracker.update_match_result(match_id='match_001', home_score=2, away_score=2)"
```

**Todos los partidos del día:**
```bash
py -c "from src.workflow.result_tracker import ResultTracker; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; from datetime import date; db = DatabaseManager(); logger = WorkflowLogger(); tracker = ResultTracker(db, logger); tracker.update_all_results_for_date(date.today())"
```

---

### 9️⃣ Ver Métricas del Día (2 min)

```bash
py -c "from src.workflow.metrics_calculator import MetricsCalculator; from src.database_manager import DatabaseManager; from datetime import date; db = DatabaseManager(); calc = MetricsCalculator(db); report = calc.generate_daily_report(date.today()); print(f'Apostado: {report.total_stake}€ | P/L: {report.total_profit}€ | ROI: {report.roi:.1f}%')"
```

---

## 📊 SEMANAL/MENSUAL

### 🔟 Métricas Acumuladas

```bash
# Últimos 7 días
py -c "from src.workflow.metrics_calculator import MetricsCalculator; from src.database_manager import DatabaseManager; from datetime import date, timedelta; db = DatabaseManager(); calc = MetricsCalculator(db); end = date.today(); start = end - timedelta(days=7); report = calc.generate_metrics_report(start, end); print(f'7 días: {report.total_bets} apuestas | {report.total_stake}€ | P/L: {report.total_profit}€ | ROI: {report.roi:.1f}% | CLV: {report.avg_clv:.1f}%')"

# Últimos 30 días
py -c "from src.workflow.metrics_calculator import MetricsCalculator; from src.database_manager import DatabaseManager; from datetime import date, timedelta; db = DatabaseManager(); calc = MetricsCalculator(db); end = date.today(); start = end - timedelta(days=30); report = calc.generate_metrics_report(start, end); print(f'30 días: {report.total_bets} apuestas | {report.total_stake}€ | P/L: {report.total_profit}€ | ROI: {report.roi:.1f}% | CLV: {report.avg_clv:.1f}%')"
```

---

## 📋 Checklist Imprimible

```
FECHA: __________

MAÑANA (9:00-11:00):
[ ] Obtener partidos del día: ___
[ ] Buscar cuotas manualmente
[ ] Ingresar cuotas al sistema
[ ] Ejecutar análisis
[ ] Ver value bets: ___
[ ] Colocar apuestas: ___

TARDE:
[ ] Actualizar cuotas de cierre

NOCHE:
[ ] Actualizar resultados
[ ] Ver métricas del día
    ROI: ___%
    P/L: ___€

NOTAS:
_______________________
_______________________
```

---

## 🎯 Tiempo Total Diario

- **Mañana:** 1-1.5 horas
- **Tarde:** 5 min por partido
- **Noche:** 10-15 min

**Total: ~1.5-2 horas/día**

---

## 💡 Tips Rápidos

✅ Usa siempre el mismo bookmaker  
✅ Anota TODAS las goal lines disponibles  
✅ Verifica match_ids antes de ingresar datos  
✅ Guarda backup de tus datos  
✅ No apuestes todas las value bets - usa criterio  
✅ Actualiza cuotas de cierre para CLV  
✅ Revisa métricas semanalmente  

---

## 🆘 Problemas Comunes

**No hay partidos:** Verifica que la DB tenga partidos cargados  
**Error al ingresar cuotas:** Verifica match_id y formato de cuotas  
**No hay value bets:** Normal si no hay edge >= 5%  
**Resultados no actualizan:** Verifica match_ids y que partidos hayan terminado  

---

**Ver guía completa:** `GUIA_USO_DIARIO.md`
