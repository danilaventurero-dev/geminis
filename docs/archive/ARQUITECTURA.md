# Arquitectura del Sistema

## 🎯 Visión General

Sistema de value betting con 4 módulos principales:
1. **Sincronización** - Obtener datos de APIs
2. **Predicción** - Generar picks con modelo xG
3. **Performance** - Analizar resultados
4. **Backtest** - Validar modelo histórico

## 📁 Estructura Propuesta

```
predi/
├── src/                          # Código fuente (módulos)
│   ├── sync/                     # Módulo de sincronización
│   ├── prediction/               # Módulo de predicción
│   ├── performance/              # Módulo de performance
│   ├── backtest/                 # Módulo de backtest
│   └── core/                     # Utilidades compartidas
│
├── cli/                          # Scripts CLI (interfaz)
│   ├── sync.py
│   ├── predict.py
│   ├── performance.py
│   └── backtest.py
│
├── docs/                         # Documentación
└── tests/                        # Tests
```

## 🔧 Módulos

### 1. src/sync/ - Sincronización
- Obtener datos de API-Football
- Obtener datos de The Odds API
- Actualizar resultados
- Normalizar nombres

### 2. src/prediction/ - Predicción
- Calcular xG
- Obtener odds
- Detectar value bets
- Seleccionar picks

### 3. src/performance/ - Performance
- Calcular métricas
- Generar reportes
- Visualizaciones

### 4. src/backtest/ - Backtest
- Configuración
- Motor de simulación
- Métricas históricas
- Visualizaciones

## 🎯 CLI Simplificado

```bash
# Sincronización
py cli/sync.py --league champions --season 2025

# Predicción (workflow diario)
py cli/predict.py --high-confidence

# Performance
py cli/performance.py

# Backtest
py cli/backtest.py --league champions
```

## 📋 Plan de Reorganización

1. Crear estructura de carpetas
2. Mover código a módulos
3. Crear CLIs limpios
4. Deprecar scripts antiguos
5. Actualizar documentación
