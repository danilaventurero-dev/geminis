# Scripts de Sincronización (Deprecados)

Variantes antiguas de sincronización que fueron reemplazadas por el CLI unificado.

## 🔄 Scripts Deprecados

Múltiples variantes de sincronización que hacían cosas similares:
- `sync_by_date.py`
- `sync_daily_smart.py`
- `sync_multi_source.py`
- `sync_previous_season.py`
- `sync_uefa_competitions.py`
- Y más...

## 🎯 Alternativa Moderna

Usa el CLI unificado:

```bash
# Actualizar resultados
py cli.py sync --update-results

# Sincronizar calendarios
py cli.py sync --calendars
```

## ✅ Scripts que SÍ se mantienen

En la raíz del proyecto:
- `sync_leagues.py` - Sincronizar ligas específicas (útil para setup)
- `sync_calendars.py` - Sincronizar calendarios (útil para setup)

---

**Deprecado:** 2026-03-12
