# Geminis ⚽💰

Sistema automatizado de detección de value bets en apuestas de fútbol usando modelos predictivos basados en Expected Goals (xG).

> **Geminis** - Sistema inteligente de value betting que encuentra el equilibrio perfecto entre riesgo y valor en apuestas deportivas.

## 🚀 Quick Start

### Instalación

```bash
# 1. Clonar repositorio
git clone <repo-url>
cd geminis

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Configurar variables de entorno
cp .env.template .env
# Editar .env con tus API keys y credenciales de DB
```

### Uso Diario (CLI Unificado)

```bash
# 1. Actualizar resultados de ayer
py cli.py sync --update-results

# 2. Generar picks de hoy
py cli.py predict --high-confidence

# 3. Ver performance
py cli.py performance
```

## 📋 Comandos Disponibles

### `sync` - Sincronizar Datos

```bash
# Actualizar resultados de partidos
py cli.py sync --update-results

# Sincronizar calendarios de ligas
py cli.py sync --calendars

# Sincronizar ligas específicas (próximamente)
py cli.py sync --leagues "Champions League" "La Liga"
```

### `predict` - Generar Picks

```bash
# Generar picks con alta confianza (≥50 partidos históricos)
py cli.py predict --high-confidence

# Reemplazar picks existentes sin preguntar
py cli.py predict --force-replace

# Generar picks para fecha específica (próximamente)
py cli.py predict --date 2026-03-15
```

### `performance` - Ver Métricas

```bash
# Ver todas las métricas
py cli.py performance

# Filtros (próximamente)
py cli.py performance --last-30-days
py cli.py performance --by-league
py cli.py performance --by-edge
```

### `backtest` - Validar Modelo

```bash
# Backtest con configuración por defecto
py cli.py backtest

# Configuraciones predefinidas
py cli.py backtest --config conservative
py cli.py backtest --config aggressive
py cli.py backtest --config high-confidence

# Filtros personalizados
py cli.py backtest --edge-min 0.08 --odds-min 1.60 --odds-max 2.50
py cli.py backtest --leagues "Champions League" "La Liga"
```

## 🏗️ Arquitectura

El sistema sigue **Hexagonal Architecture (Ports & Adapters)**:

```
predi/
├── cli.py                    # 🎯 Punto de entrada único
│
├── src/
│   ├── presentation/         # CLI commands
│   ├── application/          # Use cases
│   ├── domain/               # Business logic
│   └── infrastructure/       # DB & API adapters
│
└── [legacy scripts]          # Siguen funcionando
```

### Capas

1. **Presentation:** Comandos CLI que el usuario ejecuta
2. **Application:** Casos de uso que orquestan la lógica
3. **Domain:** Lógica de negocio pura (xG, value detection)
4. **Infrastructure:** Adaptadores a DB y APIs externas

## 🎯 Features

### 1. Sincronización Automática
- Integración con API-Football y The Odds API
- Actualización automática de resultados
- Normalización de nombres de equipos y ligas

### 2. Modelo Predictivo xG
- Cálculo de Expected Goals por equipo
- Ajuste por forma reciente (últimos 5 partidos)
- Contexto de liga (ataque/defensa promedio)
- Simulación con distribución de Poisson

### 3. Detección de Value Bets
- Análisis de múltiples líneas de gol (0.5 a 6.5)
- Cálculo de edge sobre el mercado
- Selección inteligente: 1 pick por partido (mayor EV)
- Filtros de calidad (edge ≥5%, odds 1.50-3.50, prob ≥45%)

### 4. Sistema de Backtest
- Validación histórica con 500+ picks
- Métricas: ROI, Hit Rate, Sharpe Ratio, CLV, Drawdown
- Configuraciones predefinidas
- Análisis por liga y edge range

## 📊 Regla de Selección de Picks

Para cada partido, el sistema:

1. **Genera** todos los picks posibles (múltiples líneas de gol)
2. **Filtra** picks de calidad:
   - Edge ≥ 5%
   - EV > 0
   - Odds entre 1.50 y 3.50
   - Probabilidad ≥ 45%
3. **Selecciona** el pick con mayor valor esperado (EV)
4. **Desempate** (si EV similar): Mayor edge → Mayor probabilidad → Línea más estándar

Ver detalles en [REGLA_SELECCION_PICKS.md](REGLA_SELECCION_PICKS.md)

## 🔄 Migración desde Scripts Legacy

Los scripts antiguos siguen funcionando:

```bash
# Legacy (sigue funcionando)
py workflow_con_odds_automaticas.py --high-confidence
py auto_update_system.py
py view_performance.py

# Nuevo CLI (recomendado)
py cli.py predict --high-confidence
py cli.py sync --update-results
py cli.py performance
```

Ver guía completa en [MIGRACION_CLI.md](MIGRACION_CLI.md)

## 📚 Documentación

- [ARQUITECTURA_PATRONES.md](ARQUITECTURA_PATRONES.md) - Patrones de diseño
- [PLAN_REORGANIZACION.md](PLAN_REORGANIZACION.md) - Plan de refactorización
- [WORKFLOW_DIARIO.md](WORKFLOW_DIARIO.md) - Guía de uso diario
- [REGLA_SELECCION_PICKS.md](REGLA_SELECCION_PICKS.md) - Lógica de selección
- [BACKTEST_MODULE.md](BACKTEST_MODULE.md) - Sistema de backtest

## 🛠️ Tecnologías

- **Python 3.9+**
- **PostgreSQL 14+**
- **SQLAlchemy** (ORM asíncrono)
- **aiohttp** (cliente HTTP asíncrono)
- **API-Football** (datos de partidos y odds)
- **The Odds API** (odds alternativas)

## 📈 Roadmap

### Fase 1: CLI Básico ✅
- [x] Crear `cli.py` como punto de entrada
- [x] Comandos: sync, predict, performance, backtest
- [x] Estructura hexagonal de carpetas

### Fase 2: Limpieza y Organización ✅
- [x] Deprecar 140+ scripts antiguos
- [x] Mover a `scripts/deprecated/` con READMEs
- [x] Mantener solo 6 scripts esenciales en raíz
- [x] Reducción del 96% en archivos del directorio raíz

### Fase 3: Refactorización (Próximo)
- [ ] Mover lógica a casos de uso
- [ ] Implementar repositorios
- [ ] Separar servicios de dominio
- [ ] Deprecar scripts legacy finales

### Fase 4: Mejoras Futuras
- [ ] Kelly staking
- [ ] Ranking por expected yield
- [ ] Simulación Monte Carlo
- [ ] Optimización automática de filtros
- [ ] Frontend web
- [ ] App móvil

## 🤝 Contribuir

Este es un proyecto propietario. Para consultas sobre colaboración o licenciamiento, contacta al propietario del proyecto.

## 📝 Licencia

Copyright (c) 2026 Geminis Project. All rights reserved.

Este software es propietario y confidencial. Ver [LICENSE](LICENSE) para más detalles.

---

**Última actualización:** 2026-03-12  
**Versión:** 2.0 - CLI Unificado con Arquitectura Hexagonal
