# Plan de Reorganización del Sistema

## 🎯 Objetivo

Transformar el directorio lleno de scripts en una arquitectura modular clara.

## 📊 Estado Actual

**Problema:** ~50+ scripts en el directorio raíz
**Impacto:** Difícil de entender, mantener y escalar

## 🏗️ Estructura Nueva

```
predi/
├── src/
│   ├── sync/
│   │   ├── __init__.py
│   │   ├── league_sync.py
│   │   ├── odds_sync.py
│   │   └── results_updater.py
│   │
│   ├── prediction/
│   │   ├── __init__.py
│   │   ├── xg_engine.py
│   │   ├── odds_fetcher.py
│   │   ├── value_detector.py
│   │   └── pick_selector.py
│   │
│   ├── performance/
│   │   ├── __init__.py
│   │   ├── metrics.py
│   │   └── reporter.py
│   │
│   ├── backtest/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── engine.py
│   │   └── metrics.py
│   │
│   └── core/
│       ├── __init__.py
│       ├── database_manager.py
│       ├── api_client.py
│       └── config_models.py
│
├── cli/
│   ├── sync.py
│   ├── predict.py
│   ├── performance.py
│   └── backtest.py
│
└── scripts/  (deprecated, mover a cli/)
```

## 📝 Mapeo de Scripts a Módulos

### Sincronización → src/sync/
- sync_leagues.py → league_sync.py
- auto_update_system.py → results_updater.py
- sync_calendars.py → (integrar en league_sync.py)

### Predicción → src/prediction/
- workflow_con_odds_automaticas.py → CLI
- src/expected_goals_engine.py → xg_engine.py
- src/odds_extractor.py → odds_fetcher.py
- src/pick_selector.py → pick_selector.py

### Performance → src/performance/
- view_performance.py → CLI

### Backtest → src/backtest/
- generate_historical_picks.py → CLI
- src/backtest/* → Ya está modular

## 🔄 Fases de Migración

### Fase 1: Crear Estructura (1 hora)
- Crear carpetas cli/
- Mover módulos existentes a subcarpetas

### Fase 2: CLIs Principales (2 horas)
- cli/sync.py
- cli/predict.py
- cli/performance.py
- cli/backtest.py

### Fase 3: Deprecar Scripts (1 hora)
- Mover scripts antiguos a scripts/deprecated/
- Actualizar documentación

### Fase 4: Testing (1 hora)
- Probar cada CLI
- Verificar que todo funciona

## ✅ Criterios de Éxito

1. Solo 4 CLIs en cli/
2. Código organizado en src/
3. Documentación actualizada
4. Todo funciona igual que antes

## 📅 Próximos Pasos

¿Quieres que empiece con la Fase 1 (crear estructura)?
