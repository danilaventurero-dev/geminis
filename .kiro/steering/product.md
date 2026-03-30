# Product Overview

Sistema de Value Betting para apuestas deportivas de fútbol.

## Purpose

Sistema automatizado que identifica oportunidades de valor (value bets) en apuestas de fútbol usando modelos predictivos basados en Expected Goals (xG) y análisis estadístico.

**Usuarios:** Apostadores deportivos que buscan ventaja matemática sobre las casas de apuestas.

## Key Features

1. **Sincronización Automática de Datos**
   - Integración con API-Football y The Odds API
   - Actualización automática de resultados
   - Sincronización de calendarios de ligas

2. **Modelo Predictivo xG**
   - Cálculo de Expected Goals por equipo
   - Simulación de partidos con distribución de Poisson
   - Ajuste por forma reciente y contexto de liga

3. **Detección de Value Bets**
   - Análisis de múltiples líneas de gol (0.5 a 6.5)
   - Cálculo de edge sobre el mercado
   - Selección inteligente del mejor pick por partido

4. **Sistema de Backtest**
   - Validación histórica del modelo
   - Métricas de performance (ROI, Sharpe, CLV)
   - Configuraciones predefinidas (conservative, aggressive)

5. **CLI Unificado**
   - Punto de entrada único (`cli.py`)
   - Comandos: sync, predict, performance, backtest
   - Ayuda integrada y configuración flexible

## Target Users

- **Apostadores profesionales:** Buscan ventaja matemática sostenible
- **Analistas deportivos:** Validan modelos predictivos
- **Desarrolladores:** Contribuyen al sistema open-source

## Workflow Diario

```bash
# 1. Actualizar resultados de ayer
py cli.py sync --update-results

# 2. Generar picks de hoy
py cli.py predict --high-confidence

# 3. Ver performance
py cli.py performance
```

## Technical Approach

- **Arquitectura Hexagonal:** Separación clara de responsabilidades
- **Modelo xG:** Basado en estadísticas históricas y forma reciente
- **Gestión de Riesgo:** Stake fijo de 5,000 CLP, filtros de calidad
- **Validación:** Backtest con 500+ picks históricos
