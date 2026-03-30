# 📋 Guía de Uso Diario - Automated Daily Workflow

**Sistema:** Automated Daily Workflow (Manual Odds Input)  
**Versión:** 1.0  
**Última actualización:** 2026-03-10

---

## 🎯 Resumen del Flujo Diario

Este sistema te ayuda a identificar value bets diariamente siguiendo estos pasos:

1. **Mañana:** Obtener partidos del día y buscar cuotas manualmente
2. **Mañana:** Ingresar cuotas al sistema
3. **Mañana:** Ejecutar análisis y obtener value bets
4. **Tarde/Noche:** Actualizar con resultados finales
5. **Periódicamente:** Revisar métricas de rendimiento

---

## 📅 Workflow Diario Completo

### 🌅 PASO 1: Obtener Partidos del Día (9:00 AM)

**Objetivo:** Identificar qué partidos analizar hoy

**Comandos:**
```bash
# Activar entorno virtual (si usas uno)
# source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate     # Windows

# Obtener partidos de hoy
py -c "from src.workflow.match_retriever import MatchRetriever; from src.database_manager import DatabaseManager; db = DatabaseManager(); retriever = MatchRetriever(db); matches = retriever.get_todays_matches(); print(f'Partidos hoy: {len(matches)}'); [print(f'{m.home_team} vs {m.away_team} ({m.competition})') for m in matches]"
```

**Salida esperada:**
```
Partidos hoy: 12
Barcelona vs Real Madrid (La Liga)
Bayern Munich vs Borussia Dortmund (Bundesliga)
Manchester City vs Liverpool (Premier League)
...
```

**Acción manual:**
- Anota los partidos que aparecen
- Prepara una lista para buscar cuotas

---

### 🔍 PASO 2: Buscar Cuotas Manualmente (9:15 AM - 10:00 AM)

**Objetivo:** Obtener cuotas de over/under para cada partido

**Dónde buscar cuotas:**
- Betsson.com
- Bet365.com
- Otro bookmaker de tu preferencia

**Qué buscar por cada partido:**

1. **Identifica goal lines disponibles**
   - Partidos defensivos: Usualmente solo 2.5
   - Partidos estándar: 2.5 y 3.5
   - Partidos ofensivos: 2.5, 3.5, 4.5 o más

2. **Anota las cuotas para cada goal line**
   ```
   Ejemplo: Barcelona vs Real Madrid
   
   Goal line 2.5:
   - Over 2.5: 1.85
   - Under 2.5: 2.05
   
   Goal line 3.5:
   - Over 3.5: 2.75
   - Under 3.5: 1.45
   ```

**Plantilla para anotar (usa Excel o papel):**
```
Partido | Goal Line | Over | Under
--------|-----------|------|-------
Barcelona vs Real Madrid | 2.5 | 1.85 | 2.05
Barcelona vs Real Madrid | 3.5 | 2.75 | 1.45
Atletico vs Getafe | 2.5 | 2.20 | 1.70
Bayern vs Dortmund | 2.5 | 1.65 | 2.30
Bayern vs Dortmund | 3.5 | 2.40 | 1.60
Bayern vs Dortmund | 4.5 | 4.00 | 1.25
...
```

**⚠️ IMPORTANTE:**
- Anota TODAS las goal lines disponibles para cada partido
- No asumas que todos los partidos tienen las mismas goal lines
- Algunos partidos pueden tener solo 2.5, otros 2.5 y 3.5, otros 2.5, 3.5 y 4.5

---

### 💾 PASO 3: Ingresar Cuotas al Sistema (10:00 AM - 10:30 AM)

**Objetivo:** Cargar las cuotas manualmente al sistema

**Opción A: Usando el script de manual input**

```bash
# Ejecutar el script de input manual
py -m src.workflow.manual_odds_input
```

**El script te pedirá:**
```
=== Manual Odds Input ===

Match ID: match_001
Home Team: Barcelona
Away Team: Real Madrid
Competition: La Liga

¿Cuántos goal lines tiene este partido? 2

Goal Line 1: 2.5
Over odds: 1.85
Under odds: 2.05

Goal Line 2: 3.5
Over odds: 2.75
Under odds: 1.45

✓ Cuotas guardadas para Barcelona vs Real Madrid

¿Ingresar otro partido? (s/n): s
```

**Opción B: Crear archivo CSV y cargarlo**

Crea un archivo `odds_input.csv`:
```csv
match_id,home_team,away_team,competition,goal_line,over_odds,under_odds
match_001,Barcelona,Real Madrid,La Liga,2.5,1.85,2.05
match_001,Barcelona,Real Madrid,La Liga,3.5,2.75,1.45
match_002,Atletico Madrid,Getafe,La Liga,2.5,2.20,1.70
match_003,Bayern Munich,Borussia Dortmund,Bundesliga,2.5,1.65,2.30
match_003,Bayern Munich,Borussia Dortmund,Bundesliga,3.5,2.40,1.60
match_003,Bayern Munich,Borussia Dortmund,Bundesliga,4.5,4.00,1.25
```

Luego carga el archivo:
```bash
py -c "import csv; from src.workflow.manual_odds_input import ManualOddsInput; from src.database_manager import DatabaseManager; db = DatabaseManager(); input_handler = ManualOddsInput(db); input_handler.load_from_csv('odds_input.csv')"
```

---

### 🤖 PASO 4: Ejecutar Análisis y Obtener Value Bets (10:30 AM)

**Objetivo:** Procesar todas las cuotas y obtener value bets

**Comando:**
```bash
# Ejecutar workflow completo
py -c "from src.workflow.workflow_orchestrator import WorkflowOrchestrator; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; from datetime import date; db = DatabaseManager(); logger = WorkflowLogger(); config = {'edge_threshold': 0.05}; orchestrator = WorkflowOrchestrator(db, logger, config); summary = orchestrator.run_daily_workflow(); print(f'Workflow completado: {summary.matches_processed} partidos, {summary.value_bets_identified} value bets')"
```

**Salida esperada:**
```
Procesando partidos del día...
✓ Barcelona vs Real Madrid: 2 goal lines procesados
✓ Atletico Madrid vs Getafe: 1 goal line procesado
✓ Bayern Munich vs Borussia Dortmund: 3 goal lines procesados
...

Workflow completado: 12 partidos, 8 value bets
```

---

### 📊 PASO 5: Revisar Value Bets Identificados (10:35 AM)

**Objetivo:** Ver qué apuestas tienen value positivo

**Comando:**
```bash
# Ver value bets del día
py -c "from src.database_manager import DatabaseManager; from datetime import date; db = DatabaseManager(); bets = db.get_value_bets_by_date(date.today()); print(f'Value Bets encontrados: {len(bets)}'); [print(f'{b.match_id} - Goal line {b.goal_line} {b.bet_type.upper()}: Edge {b.edge:.2%}, Cuota {b.market_odds}, Stake {b.stake}€') for b in bets]"
```

**Salida esperada:**
```
Value Bets encontrados: 8

match_001 - Goal line 2.5 OVER: Edge 6.50%, Cuota 1.85, Stake 10.5€
match_001 - Goal line 3.5 OVER: Edge 5.20%, Cuota 2.75, Stake 8.2€
match_003 - Goal line 2.5 OVER: Edge 7.10%, Cuota 1.65, Stake 12.3€
match_003 - Goal line 3.5 OVER: Edge 5.80%, Cuota 2.40, Stake 9.5€
...
```

**Acción manual:**
- Revisa cada value bet
- Decide cuáles apostar según tu criterio
- Coloca las apuestas en tu bookmaker

---

### 📝 PASO 6: Registrar Apuestas Realizadas (Opcional)

**Objetivo:** Marcar qué apuestas realmente colocaste

Si no apostaste todas las value bets sugeridas, puedes marcarlas:

```bash
# Marcar apuesta como colocada
py -c "from src.database_manager import DatabaseManager; db = DatabaseManager(); db.mark_bet_as_placed(bet_id=123, actual_stake=10.0)"
```

---

### 🕐 PASO 7: Actualizar Cuotas de Cierre (15 min antes del partido)

**Objetivo:** Registrar cuotas de cierre para calcular CLV

**Comando por partido:**
```bash
# Actualizar cuotas de cierre
py -c "from src.workflow.manual_odds_input import ManualOddsInput; from src.database_manager import DatabaseManager; db = DatabaseManager(); input_handler = ManualOddsInput(db); input_handler.add_closing_odds(match_id='match_001', goal_line=2.5, over_odds=1.80, under_odds=2.10)"
```

**Acción manual:**
- 15 minutos antes de cada partido, revisa las cuotas finales
- Ingresa las cuotas de cierre para calcular CLV después

---

### 🏁 PASO 8: Actualizar Resultados (Después de los partidos)

**Objetivo:** Registrar resultados finales y calcular ganancias/pérdidas

**Opción A: Resultado individual**
```bash
# Actualizar resultado de un partido
py -c "from src.workflow.result_tracker import ResultTracker; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; db = DatabaseManager(); logger = WorkflowLogger(); tracker = ResultTracker(db, logger); tracker.update_match_result(match_id='match_001', home_score=2, away_score=2)"
```

**Opción B: Actualizar todos los resultados del día**
```bash
# Actualizar todos los resultados
py -c "from src.workflow.result_tracker import ResultTracker; from src.database_manager import DatabaseManager; from src.workflow.workflow_logger import WorkflowLogger; from datetime import date; db = DatabaseManager(); logger = WorkflowLogger(); tracker = ResultTracker(db, logger); tracker.update_all_results_for_date(date.today())"
```

**Salida esperada:**
```
Actualizando resultados...
✓ Barcelona vs Real Madrid: 2-2 (4 goles)
  - Goal line 2.5 OVER: WON
  - Goal line 3.5 OVER: WON
✓ Atletico vs Getafe: 1-0 (1 gol)
  - Goal line 2.5 UNDER: WON
✓ Bayern vs Dortmund: 3-2 (5 goles)
  - Goal line 2.5 OVER: WON
  - Goal line 3.5 OVER: WON
  - Goal line 4.5 OVER: WON

Resultados actualizados: 12 partidos, 24 apuestas
```

---

### 📈 PASO 9: Revisar Métricas del Día (Noche)

**Objetivo:** Ver rendimiento del día

**Comando:**
```bash
# Ver métricas del día
py -c "from src.workflow.metrics_calculator import MetricsCalculator; from src.database_manager import DatabaseManager; from datetime import date; db = DatabaseManager(); calc = MetricsCalculator(db); report = calc.generate_daily_report(date.today()); print(f'Métricas del día:'); print(f'Total apostado: {report.total_stake}€'); print(f'Ganancia/Pérdida: {report.total_profit}€'); print(f'ROI: {report.roi:.2f}%'); print(f'Yield: {report.yield_:.2f}%')"
```

**Salida esperada:**
```
Métricas del día:
Total apostado: 85.50€
Ganancia/Pérdida: +12.30€
ROI: 14.39%
Yield: 1.54€
```

---

### 📊 PASO 10: Revisar Métricas Acumuladas (Semanal/Mensual)

**Objetivo:** Ver rendimiento histórico

**Comando:**
```bash
# Ver métricas del mes
py -c "from src.workflow.metrics_calculator import MetricsCalculator; from src.database_manager import DatabaseManager; from datetime import date, timedelta; db = DatabaseManager(); calc = MetricsCalculator(db); end_date = date.today(); start_date = end_date - timedelta(days=30); report = calc.generate_metrics_report(start_date, end_date); print(f'Métricas últimos 30 días:'); print(f'Total apuestas: {report.total_bets}'); print(f'Total apostado: {report.total_stake}€'); print(f'Ganancia/Pérdida: {report.total_profit}€'); print(f'ROI: {report.roi:.2f}%'); print(f'Yield: {report.yield_:.2f}%'); print(f'CLV promedio: {report.avg_clv:.2f}%')"
```

**Salida esperada:**
```
Métricas últimos 30 días:
Total apuestas: 245
Total apostado: 2,450.00€
Ganancia/Pérdida: +368.50€
ROI: 15.04%
Yield: 1.50€
CLV promedio: 2.30%
```

---

## 🔄 Resumen del Flujo Diario

### Mañana (9:00 - 11:00)
1. ✅ Obtener partidos del día (5 min)
2. ✅ Buscar cuotas manualmente (30-45 min)
3. ✅ Ingresar cuotas al sistema (15-30 min)
4. ✅ Ejecutar análisis (1 min)
5. ✅ Revisar value bets (5 min)
6. ✅ Colocar apuestas (10 min)

**Tiempo total: ~1-1.5 horas**

### Tarde (Antes de cada partido)
7. ✅ Actualizar cuotas de cierre (5 min por partido)

### Noche (Después de los partidos)
8. ✅ Actualizar resultados (5 min)
9. ✅ Revisar métricas del día (2 min)

**Tiempo total: ~10-15 min**

---

## 📝 Plantilla de Checklist Diaria

Imprime o guarda esta checklist:

```
FECHA: __________

MAÑANA:
[ ] 9:00 - Obtener partidos del día
[ ] 9:15 - Buscar cuotas en bookmaker
      Partidos procesados: ___/___
[ ] 10:00 - Ingresar cuotas al sistema
[ ] 10:30 - Ejecutar análisis
[ ] 10:35 - Revisar value bets encontrados: ___
[ ] 10:45 - Colocar apuestas seleccionadas: ___

TARDE:
[ ] Actualizar cuotas de cierre (15 min antes)
      Partidos actualizados: ___/___

NOCHE:
[ ] Actualizar resultados finales
      Resultados ingresados: ___/___
[ ] Revisar métricas del día
      ROI del día: ___%
      Ganancia/Pérdida: ___€

NOTAS:
_________________________________
_________________________________
_________________________________
```

---

## 💡 Tips y Mejores Prácticas

### Para Buscar Cuotas Manualmente

1. **Usa siempre el mismo bookmaker** para consistencia
2. **Anota TODAS las goal lines disponibles** - no asumas
3. **Verifica que las cuotas sean de apertura** (no pre-live)
4. **Organiza tus datos** - usa Excel o Google Sheets

### Para Ingresar Cuotas

1. **Verifica los match_ids** - deben coincidir con la base de datos
2. **Ingresa goal lines en orden** (2.5, 3.5, 4.5)
3. **Revisa que no haya errores de tipeo** en las cuotas
4. **Guarda un backup** de tus datos de entrada

### Para Colocar Apuestas

1. **No apuestes todas las value bets** - usa tu criterio
2. **Respeta el bankroll management** - no excedas stakes sugeridos
3. **Registra las apuestas colocadas** para tracking preciso
4. **Actualiza cuotas de cierre** para calcular CLV

### Para Análisis

1. **Revisa métricas semanalmente** - identifica patrones
2. **Ajusta edge threshold** si es necesario (default: 5%)
3. **Compara CLV** - si es positivo, vas bien
4. **Documenta decisiones** - aprende de resultados

---

## 🆘 Solución de Problemas

### "No se encuentran partidos para hoy"
- Verifica que la base de datos tenga partidos cargados
- Ejecuta el sync de partidos primero

### "Error al ingresar cuotas"
- Verifica que el match_id exista en la base de datos
- Revisa que las cuotas sean números válidos (> 1.01)

### "No se identifican value bets"
- Normal si el modelo no encuentra edge >= 5%
- Puedes ajustar el threshold en la configuración
- Verifica que las predicciones se estén generando

### "Resultados no se actualizan"
- Verifica que los match_ids sean correctos
- Asegúrate de que los partidos hayan finalizado
- Revisa los logs para errores

---

## 📞 Comandos Útiles Rápidos

```bash
# Ver partidos de hoy
py -m src.workflow.match_retriever

# Ingresar cuotas manualmente
py -m src.workflow.manual_odds_input

# Ejecutar workflow completo
py -m src.workflow.workflow_orchestrator

# Ver value bets del día
py -m src.workflow.value_detector --date today

# Actualizar resultados
py -m src.workflow.result_tracker --date today

# Ver métricas
py -m src.workflow.metrics_calculator --period today
```

---

## 📚 Archivos de Referencia

- `VALIDACION_FINAL.md` - Validación completa del sistema
- `CHECKPOINT_VALIDATION_REPORT.md` - Reporte técnico
- `.kiro/specs/automated-daily-workflow/` - Especificaciones completas

---

**¡Listo para empezar! 🚀**

Sigue esta guía diariamente y el sistema te ayudará a identificar value bets de forma sistemática.
