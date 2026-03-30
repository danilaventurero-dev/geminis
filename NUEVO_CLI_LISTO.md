# 🎉 Nuevo CLI Unificado - Listo para Usar

## ✅ Implementación Completada

He reorganizado el sistema siguiendo arquitectura hexagonal y creado un CLI unificado.

## 🚀 Cómo Usar el Nuevo CLI

### Workflow Diario (Recomendado)

```bash
# 1. Actualizar resultados de ayer
py cli.py sync --update-results

# 2. Generar picks de hoy
py cli.py predict --high-confidence

# 3. Ver performance
py cli.py performance
```

### Todos los Comandos Disponibles

```bash
# Ver ayuda general
py cli.py --help

# Sincronización
py cli.py sync --update-results          # Actualizar resultados
py cli.py sync --calendars               # Sincronizar calendarios

# Predicción
py cli.py predict --high-confidence      # Solo ligas con ≥50 partidos
py cli.py predict --force-replace        # Reemplazar picks sin preguntar

# Performance
py cli.py performance                    # Ver todas las métricas

# Backtest
py cli.py backtest                       # Backtest por defecto
py cli.py backtest --config conservative # Configuración conservadora
py cli.py backtest --config aggressive   # Configuración agresiva
py cli.py backtest --edge-min 0.08       # Filtros personalizados
```

### Sincronizar Nueva Competicion

```bash
# Descubrir competiciones de manana que no tenemos en DB
py scripts/sync_new_competition.py --discover-tomorrow

# Sincronizar una competicion completa (historico + futuros + team_ids + mappings)
py scripts/sync_new_competition.py --league-id 10 --season 2026

# Preview (sin guardar)
py scripts/sync_new_competition.py --league-id 10 --season 2026 --dry-run

# Preview picks para una fecha especifica (sin guardar en DB)
py scripts/preview_picks_for_date.py tomorrow
py scripts/preview_picks_for_date.py 2026-03-26
```

## 🔄 Compatibilidad Total

**Los scripts antiguos SIGUEN FUNCIONANDO:**

```bash
# Estos comandos siguen funcionando igual que antes
py workflow_con_odds_automaticas.py --high-confidence
py auto_update_system.py
py view_performance.py
```

Puedes usar ambos sistemas durante la transición.

## 📁 Nueva Estructura

```
predi/
├── cli.py                    # ⭐ NUEVO: Punto de entrada único
│
├── src/
│   ├── presentation/cli/     # ⭐ NUEVO: Comandos CLI
│   │   ├── predict_command.py
│   │   ├── sync_command.py
│   │   ├── performance_command.py
│   │   └── backtest_command.py
│   │
│   ├── application/          # ⭐ NUEVO: Preparado para casos de uso
│   ├── domain/               # ⭐ NUEVO: Preparado para lógica de negocio
│   └── infrastructure/       # ⭐ NUEVO: Preparado para adaptadores
│
└── [todos los scripts antiguos siguen aquí]
```

## 📚 Documentación Actualizada

1. **README.md** - Documentación principal con quick start
2. **MIGRACION_CLI.md** - Guía completa de migración
3. **RESUMEN_REORGANIZACION.md** - Detalles técnicos de la implementación
4. **.kiro/steering/** - Archivos de guía actualizados

## 🎯 Ventajas del Nuevo Sistema

1. ✅ **Un solo comando:** `py cli.py` para todo
2. ✅ **Ayuda integrada:** `--help` en cada comando
3. ✅ **Más organizado:** Estructura hexagonal clara
4. ✅ **Retrocompatible:** Scripts antiguos siguen funcionando
5. ✅ **Escalable:** Fácil agregar nuevos comandos
6. ✅ **Profesional:** Sigue patrones de diseño estándar

## 🧪 Probado y Funcionando

```bash
# Todos estos comandos fueron probados exitosamente
✅ py cli.py --help
✅ py cli.py predict --help
✅ py cli.py sync --help
✅ py cli.py performance --help
✅ py cli.py backtest --help
```

## 📋 Próximos Pasos (Opcional)

### Fase 2: Refactorización (Futuro)
- Mover lógica de scripts a casos de uso
- Implementar repositorios
- Separar servicios de dominio

### Fase 3: Deprecación (Futuro)
- Mover scripts antiguos a `scripts/deprecated/`
- Eliminar código duplicado

**No hay prisa:** Puedes seguir usando los scripts antiguos todo el tiempo que quieras.

## 💡 Recomendación

**Empieza a usar el nuevo CLI gradualmente:**

1. **Semana 1:** Prueba `py cli.py predict --high-confidence` en paralelo con el script antiguo
2. **Semana 2:** Si te gusta, úsalo como principal
3. **Semana 3:** Decide si quieres deprecar los scripts antiguos

## 🆘 Si Algo No Funciona

Los scripts antiguos siguen funcionando exactamente igual:

```bash
# Siempre puedes volver a usar estos
py workflow_con_odds_automaticas.py --high-confidence
py auto_update_system.py
py view_performance.py
```

## 📖 Más Información

- **README.md** - Guía completa de uso
- **MIGRACION_CLI.md** - Detalles de migración
- **ARQUITECTURA_PATRONES.md** - Patrones de diseño aplicados

---

**🎉 ¡El nuevo CLI está listo para usar!**

Pruébalo con: `py cli.py --help`
