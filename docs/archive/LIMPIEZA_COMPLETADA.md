# ✅ Limpieza de Scripts Completada

## 🎯 Resultado

### Antes
```
predi/
├── 150+ archivos .py en raíz
└── Difícil encontrar qué usar
```

### Después
```
predi/
├── cli.py                              # ⭐ CLI principal (NUEVO)
├── workflow_con_odds_automaticas.py    # Legacy (temporal)
├── auto_update_system.py               # Legacy (temporal)
├── view_performance.py                 # Legacy (temporal)
├── sync_leagues.py                     # Utilidad de setup
├── sync_calendars.py                   # Utilidad de setup
│
├── src/                                # Código organizado
│   ├── presentation/cli/               # 4 comandos CLI
│   ├── application/                    # Preparado para casos de uso
│   ├── domain/                         # Preparado para lógica de negocio
│   └── infrastructure/                 # Preparado para adaptadores
│
└── scripts/deprecated/                 # 140+ scripts movidos
    ├── check/                          # ~60 scripts de diagnóstico
    ├── fix/                            # ~20 scripts de corrección
    ├── test/                           # ~10 scripts de testing
    ├── sync/                           # ~10 scripts de sync
    ├── workflow/                       # ~5 workflows antiguos
    └── other/                          # ~35 scripts misceláneos
```

## 📊 Estadísticas

| Métrica | Antes | Después | Mejora |
|---------|-------|---------|--------|
| Scripts en raíz | 150+ | 6 | 96% reducción |
| Puntos de entrada | ~20 | 1 (`cli.py`) | 95% reducción |
| Documentación | Dispersa | Centralizada | ✅ |
| Estructura | Plana | Hexagonal | ✅ |

## 🎯 Scripts en Raíz (Solo Esenciales)

### 1. CLI Principal
- **`cli.py`** - Punto de entrada único del sistema ⭐

### 2. Scripts Legacy (Temporales)
- **`workflow_con_odds_automaticas.py`** - Generar picks (será deprecado en Fase 2)
- **`auto_update_system.py`** - Actualizar resultados (será deprecado en Fase 2)
- **`view_performance.py`** - Ver métricas (será deprecado en Fase 2)

### 3. Utilidades de Setup
- **`sync_leagues.py`** - Sincronizar ligas específicas (útil para setup inicial)
- **`sync_calendars.py`** - Sincronizar calendarios (útil para setup inicial)

## 📁 Scripts Deprecados (140+)

Todos movidos a `scripts/deprecated/` con READMEs explicativos:

### check/ (~60 scripts)
Scripts de diagnóstico y verificación:
- `check_*.py` - Verificar estado de datos
- `debug_*.py` - Debugging
- `find_*.py` - Buscar datos
- `verify_*.py` - Validar integridad

### fix/ (~20 scripts)
Scripts de corrección one-time:
- `fix_*.py` - Correcciones específicas
- `update_*.py` - Actualizaciones manuales
- `normalize_*.py` - Normalización
- `add_*.py` - Agregar datos/mappings

### test/ (~10 scripts)
Tests ad-hoc:
- `test_*.py` - Tests no-pytest
- `simple_*.py` - Tests simples
- `quick_*.py` - Tests rápidos

### sync/ (~10 scripts)
Variantes antiguas de sincronización:
- `sync_by_date.py`
- `sync_daily_smart.py`
- `sync_multi_source.py`
- Y más...

### workflow/ (~5 scripts)
Workflows antiguos:
- `workflow_completo.py`
- `workflow_completo_con_modelo.py`
- `workflow_for_date.py`

### other/ (~35 scripts)
Misceláneos:
- `main.py`, `run_today.py`
- `*.sql`, `*.json`, `*.html`, `*.bat`
- Otros scripts one-time

## 🎯 Uso Recomendado

### Workflow Diario (CLI Moderno)
```bash
py cli.py sync --update-results
py cli.py predict --high-confidence
py cli.py performance
```

### Workflow Diario (Legacy - Sigue funcionando)
```bash
py auto_update_system.py
py workflow_con_odds_automaticas.py --high-confidence
py view_performance.py
```

## ✨ Beneficios Logrados

1. **Claridad:** Solo 6 scripts en raíz vs 150+
2. **Organización:** Estructura hexagonal clara
3. **Mantenibilidad:** Fácil encontrar qué usar
4. **Escalabilidad:** Preparado para crecimiento (web, mobile)
5. **Profesionalismo:** Sigue patrones de diseño estándar
6. **Retrocompatibilidad:** Scripts legacy siguen funcionando

## 📋 Próximos Pasos (Opcional)

### Fase 2: Refactorización
- Mover lógica de scripts legacy a casos de uso
- Implementar repositorios
- Separar servicios de dominio

### Fase 3: Deprecación Final
- Eliminar scripts legacy del raíz
- Solo mantener `cli.py` como punto de entrada
- Mover utilidades de setup a `scripts/setup/`

## 🔍 Verificación

```bash
# Ver scripts en raíz
ls *.py

# Resultado esperado:
# cli.py
# workflow_con_odds_automaticas.py
# auto_update_system.py
# view_performance.py
# sync_leagues.py
# sync_calendars.py
```

## 📚 Documentación

Cada carpeta deprecated tiene su README explicando:
- Qué scripts contiene
- Por qué fueron deprecados
- Qué usar en su lugar

Ver `scripts/deprecated/README.md` para más detalles.

---

**Fecha:** 2026-03-12  
**Scripts movidos:** 140+  
**Scripts en raíz:** 6 (96% reducción)  
**Estado:** ✅ Completado
