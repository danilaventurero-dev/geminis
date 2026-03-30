# Análisis de Scripts para Deprecación

## 📊 Categorización de Scripts

### ✅ MANTENER (Core del sistema - ya tienen CLI)

| Script | Función | Nuevo CLI | Estado |
|--------|---------|-----------|--------|
| `workflow_con_odds_automaticas.py` | Generar picks | `py cli.py predict` | ✅ Migrado |
| `auto_update_system.py` | Actualizar resultados | `py cli.py sync --update-results` | ✅ Migrado |
| `view_performance.py` | Ver métricas | `py cli.py performance` | ✅ Migrado |
| `generate_historical_picks.py` | Backtest | `py cli.py backtest` | ✅ Migrado |

### 🔧 MANTENER (Utilidades necesarias)

| Script | Función | Razón |
|--------|---------|-------|
| `sync_leagues.py` | Sincronizar ligas específicas | Útil para setup inicial |
| `sync_calendars.py` | Sincronizar calendarios | Útil para setup inicial |

### 🗑️ DEPRECAR (Diagnóstico temporal)

**Categoría: Check/Debug (60+ scripts)**
- `check_*.py` - Scripts de diagnóstico temporal
- `debug_*.py` - Scripts de debugging
- `find_*.py` - Scripts de búsqueda temporal
- `verify_*.py` - Scripts de verificación

**Categoría: Fix temporal (20+ scripts)**
- `fix_*.py` - Fixes one-time
- `update_*.py` - Updates manuales
- `normalize_*.py` - Normalización one-time
- `add_*.py` - Agregar datos one-time

**Categoría: Test temporal (10+ scripts)**
- `test_*.py` - Tests ad-hoc (no pytest)
- `simple_*.py` - Tests simples
- `quick_*.py` - Tests rápidos

**Categoría: Sync duplicados (10+ scripts)**
- `sync_*.py` - Múltiples variantes de sync
- Excepto: `sync_leagues.py`, `sync_calendars.py`

**Categoría: Workflow duplicados (5+ scripts)**
- `workflow_*.py` - Variantes antiguas
- Excepto: `workflow_con_odds_automaticas.py`

### 📚 MANTENER (Documentación)

Todos los `.md` se mantienen (son documentación)

## 📋 Plan de Acción

### Paso 1: Crear carpeta deprecated
```bash
mkdir scripts/deprecated
mkdir scripts/deprecated/check
mkdir scripts/deprecated/fix
mkdir scripts/deprecated/test
mkdir scripts/deprecated/sync
mkdir scripts/deprecated/workflow
```

### Paso 2: Mover scripts por categoría
- `check_*.py` → `scripts/deprecated/check/`
- `debug_*.py` → `scripts/deprecated/check/`
- `find_*.py` → `scripts/deprecated/check/`
- `verify_*.py` → `scripts/deprecated/check/`
- `fix_*.py` → `scripts/deprecated/fix/`
- `update_*.py` → `scripts/deprecated/fix/`
- `normalize_*.py` → `scripts/deprecated/fix/`
- `add_*.py` → `scripts/deprecated/fix/`
- `test_*.py` → `scripts/deprecated/test/`
- `simple_*.py` → `scripts/deprecated/test/`
- `quick_*.py` → `scripts/deprecated/test/`
- Sync duplicados → `scripts/deprecated/sync/`
- Workflow duplicados → `scripts/deprecated/workflow/`

### Paso 3: Mantener en raíz (solo esenciales)
- `cli.py` - CLI principal
- `workflow_con_odds_automaticas.py` - Legacy (temporal)
- `auto_update_system.py` - Legacy (temporal)
- `view_performance.py` - Legacy (temporal)
- `sync_leagues.py` - Utilidad de setup
- `sync_calendars.py` - Utilidad de setup
- Todos los `.md` - Documentación

## 🎯 Resultado Esperado

### Antes
```
predi/
├── 150+ archivos .py en raíz
└── Difícil encontrar qué usar
```

### Después
```
predi/
├── cli.py                              # ⭐ CLI principal
├── workflow_con_odds_automaticas.py    # Legacy (temporal)
├── auto_update_system.py               # Legacy (temporal)
├── view_performance.py                 # Legacy (temporal)
├── sync_leagues.py                     # Utilidad
├── sync_calendars.py                   # Utilidad
├── *.md                                # Documentación
│
├── src/                                # Código organizado
└── scripts/deprecated/                 # Scripts antiguos
    ├── check/                          # 60+ scripts
    ├── fix/                            # 20+ scripts
    ├── test/                           # 10+ scripts
    ├── sync/                           # 10+ scripts
    └── workflow/                       # 5+ scripts
```

## ⚠️ Consideraciones

1. **No eliminar, solo mover:** Los scripts pueden ser útiles como referencia
2. **Crear README en deprecated:** Explicar qué hay en cada carpeta
3. **Mantener git history:** Los scripts siguen en el historial
4. **Documentar alternativas:** En cada carpeta, indicar qué usar ahora

## 📝 Próximo Paso

¿Quieres que proceda a:
1. Crear la estructura de carpetas deprecated
2. Mover los scripts por categoría
3. Crear READMEs explicativos en cada carpeta
4. Actualizar documentación principal

?
