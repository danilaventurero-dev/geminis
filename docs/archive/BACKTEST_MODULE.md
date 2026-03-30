# Módulo de Backtest

## 🎯 Objetivo

Cuarto pilar del sistema: validación histórica del modelo con métricas y visualizaciones.

## 📁 Estructura

```
src/backtest/
├── __init__.py          # Exports del módulo
├── config.py            # Configuración de parámetros
├── engine.py            # Motor de backtest
├── metrics.py           # Cálculo de métricas
└── visualizer.py        # Visualizaciones (pendiente)
```

## ✅ Implementado

### 1. Configuración (`config.py`)
- Parámetros configurables:
  - Edge mínimo/máximo
  - Odds mínimas/máximas
  - Probabilidad mínima
  - Goal lines permitidas
  - Ligas permitidas
  - Tipo de stake (fixed/kelly)
  - Bankroll inicial
  - Período de backtest

### 2. Motor (`engine.py`)
- Carga de picks históricos con filtros
- Simulación de apuestas
- Cálculo de Kelly stake
- Gestión de bankroll

### 3. Métricas (`metrics.py`)
- Hit rate, ROI, Yield
- CLV promedio
- Sharpe ratio
- Max drawdown
- Métricas por liga
- Distribución de edges
- Validación del modelo

## 🚧 Pendiente

### 4. Visualizador (`visualizer.py`)
- Histograma de distribución de edges
- Bar chart de ROI por liga
- Curva de bankroll
- Heatmap de performance

### 5. Script Principal (`run_backtest.py`)
- CLI para ejecutar backtests
- Exportación de resultados
- Comparación de configuraciones

## 📊 Uso Futuro

```python
from src.backtest import BacktestEngine, BacktestConfig

# Configurar backtest
config = BacktestConfig(
    edge_min=0.05,
    odds_min=1.50,
    odds_max=3.50,
    prob_min=0.45
)

# Ejecutar
engine = BacktestEngine(db, config)
metrics = await engine.run()

# Ver resultados
print(metrics.summary())
```

---

**Estado:** Estructura base implementada  
**Próximo paso:** Implementar visualizador y script principal
