# Scripts de Diagnóstico (Deprecados)

Scripts de verificación y diagnóstico que fueron útiles durante el desarrollo.

## 🔍 Tipos de Scripts

- `check_*.py` - Verificar estado de datos en DB
- `debug_*.py` - Debugging de problemas específicos
- `find_*.py` - Buscar datos específicos
- `verify_*.py` - Validar integridad de datos
- `show_*.py` - Mostrar información
- `list_*.py` - Listar elementos
- `analyze_*.py` - Análisis de datos

## 🎯 Alternativa Moderna

En lugar de estos scripts, usa:

```bash
# Ver estado general
py cli.py performance

# Para diagnóstico específico, consulta directamente la DB:
psql -h localhost -U postgres -d sports_betting
```

## 📝 Ejemplos de Uso Histórico

```bash
# Verificar partidos de hoy (DEPRECADO)
py check_todays_picks.py

# Alternativa moderna
py cli.py performance
```

---

**Deprecado:** 2026-03-12
