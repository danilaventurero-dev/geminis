# Scripts Deprecados

Esta carpeta contiene scripts antiguos que fueron útiles durante el desarrollo pero ya no son necesarios para el uso diario del sistema.

## 📁 Estructura

- **check/** - Scripts de diagnóstico y verificación (60+ archivos)
- **fix/** - Scripts de corrección one-time (20+ archivos)
- **test/** - Tests ad-hoc y pruebas rápidas (10+ archivos)
- **sync/** - Variantes antiguas de sincronización (10+ archivos)
- **workflow/** - Workflows antiguos reemplazados por CLI (5+ archivos)
- **other/** - Otros scripts misceláneos

## ⚠️ Importante

Estos scripts **NO se eliminaron** por las siguientes razones:

1. **Referencia histórica:** Pueden ser útiles para entender decisiones pasadas
2. **Debugging:** Si surge un problema, pueden ayudar a diagnosticar
3. **Aprendizaje:** Muestran la evolución del sistema
4. **Git history:** Mantienen el historial completo del proyecto

## 🎯 ¿Qué usar ahora?

En lugar de estos scripts, usa el **CLI unificado**:

```bash
# Generar picks
py cli.py predict --high-confidence

# Actualizar resultados
py cli.py sync --update-results

# Ver performance
py cli.py performance

# Ejecutar backtest
py cli.py backtest --config conservative
```

## 📚 Documentación

Ver [README.md](../../README.md) en la raíz del proyecto para la guía completa.

---

**Fecha de deprecación:** 2026-03-12  
**Razón:** Reorganización arquitectónica con CLI unificado
