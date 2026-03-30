# Migración al Nuevo Sistema CLI

## 🎯 Objetivo

Simplificar el uso del sistema con un CLI unificado que sigue patrones de diseño estándar.

## 📋 Cambios Principales

### Antes (Scripts Individuales)
```bash
py workflow_con_odds_automaticas.py --high-confidence
py auto_update_system.py
py view_performance.py
```

### Ahora (CLI Unificado)
```bash
py cli.py predict --high-confidence
py cli.py sync --update-results
py cli.py performance
```

## 🏗️ Nueva Arquitectura

```
predi/
├── cli.py                        # ✨ NUEVO: Punto de entrada único
│
├── src/
│   ├── presentation/             # ✨ NUEVO: Capa de presentación
│   │   └── cli/
│   │       ├── predict_command.py
│   │       ├── sync_command.py
│   │       ├── performance_command.py
│   │       └── backtest_command.py
│   │
│   ├── application/              # ✨ NUEVO: Casos de uso (futuro)
│   │   ├── sync/
│   │   ├── prediction/
│   │   └── performance/
│   │
│   ├── domain/                   # ✨ NUEVO: Lógica de negocio (futuro)
│   │   ├── models/
│   │   ├── services/
│   │   └── repositories/
│   │
│   └── infrastructure/           # ✨ NUEVO: Adaptadores (futuro)
│       ├── database/
│       └── api/
│
└── [scripts antiguos]            # Siguen funcionando
```

## 📝 Comandos Equivalentes

### Generar Picks
```bash
# Antes
py workflow_con_odds_automaticas.py --high-confidence --force-replace

# Ahora
py cli.py predict --high-confidence --force-replace
```

### Actualizar Resultados
```bash
# Antes
py auto_update_system.py

# Ahora
py cli.py sync --update-results
```

### Ver Performance
```bash
# Antes
py view_performance.py

# Ahora
py cli.py performance
```

### Backtest
```bash
# Antes
py generate_historical_picks.py
# (luego ejecutar backtest manualmente)

# Ahora
py cli.py backtest --config conservative
```

## 🚀 Nuevas Funcionalidades

### 1. Ayuda Integrada
```bash
py cli.py --help
py cli.py predict --help
py cli.py sync --help
```

### 2. Configuraciones Predefinidas de Backtest
```bash
py cli.py backtest --config conservative
py cli.py backtest --config aggressive
py cli.py backtest --config high-confidence
```

### 3. Filtros Personalizados
```bash
py cli.py backtest --edge-min 0.08 --odds-min 1.60 --odds-max 2.50
```

## ⚠️ Compatibilidad

Los scripts antiguos SIGUEN FUNCIONANDO:
- `workflow_con_odds_automaticas.py`
- `auto_update_system.py`
- `view_performance.py`

Puedes usar ambos sistemas durante la transición.

## 📅 Plan de Migración

### Fase 1: CLI Básico (COMPLETADO ✅)
- ✅ Crear `cli.py` como punto de entrada
- ✅ Crear comandos CLI que llaman a scripts existentes
- ✅ Estructura de carpetas hexagonal

### Fase 2: Refactorización (Próximo)
- Mover lógica de scripts a casos de uso
- Implementar repositorios
- Separar lógica de negocio

### Fase 3: Deprecación (Futuro)
- Mover scripts antiguos a `scripts/deprecated/`
- Actualizar documentación
- Eliminar código duplicado

## 🎯 Ventajas del Nuevo Sistema

1. **Un solo punto de entrada:** `cli.py` para todo
2. **Ayuda integrada:** `--help` en cada comando
3. **Patrones estándar:** Command Pattern, Hexagonal Architecture
4. **Más mantenible:** Código organizado por capas
5. **Más testeable:** Separación de responsabilidades
6. **Más escalable:** Fácil agregar nuevos comandos

## 📖 Uso Diario Recomendado

```bash
# Workflow diario con nuevo CLI
py cli.py sync --update-results
py cli.py predict --high-confidence
py cli.py performance
```

## 🔄 Migración Gradual

Puedes migrar gradualmente:

1. **Semana 1:** Probar nuevo CLI en paralelo
2. **Semana 2:** Usar nuevo CLI como principal
3. **Semana 3:** Deprecar scripts antiguos

---

**Fecha:** 2026-03-12  
**Estado:** Fase 1 completada  
**Próximo paso:** Refactorizar lógica a casos de uso
