# Workflows Antiguos (Deprecados)

Variantes antiguas del workflow de generación de picks.

## 🔄 Evolución del Workflow

1. `workflow_completo.py` - Primera versión
2. `workflow_completo_con_modelo.py` - Con modelo xG
3. `workflow_con_odds_automaticas.py` - Con odds automáticas ✅ (se mantiene temporalmente)
4. `workflow_for_date.py` - Para fechas específicas

## 🎯 Alternativa Moderna

Usa el CLI unificado:

```bash
# Generar picks de hoy
py cli.py predict --high-confidence

# Con reemplazo automático
py cli.py predict --force-replace

# Para fecha específica (próximamente)
py cli.py predict --date 2026-03-15
```

## ✅ Script que SÍ se mantiene (temporal)

En la raíz del proyecto:
- `workflow_con_odds_automaticas.py` - Versión actual (será deprecado en Fase 2)

---

**Deprecado:** 2026-03-12
