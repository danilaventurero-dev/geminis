# Scripts de Corrección (Deprecados)

Scripts one-time para corregir datos, normalizar nombres, agregar mappings, etc.

## 🔧 Tipos de Scripts

- `fix_*.py` - Correcciones específicas
- `update_*.py` - Actualizaciones manuales
- `normalize_*.py` - Normalización de datos
- `add_*.py` - Agregar datos/mappings
- `setup_*.py` - Setup inicial de tablas
- `clean_*.py` - Limpieza de datos

## ⚠️ Importante

Estos scripts fueron ejecutados **una sola vez** para:
- Normalizar nombres de equipos/ligas
- Agregar mappings faltantes
- Corregir datos históricos
- Setup inicial de tablas

**No deben ejecutarse nuevamente** a menos que sepas exactamente qué hacen.

## 🎯 Alternativa Moderna

El sistema ahora normaliza automáticamente:
- Nombres de equipos (mayúsculas sin acentos)
- Nombres de ligas (mapping automático)
- Datos de partidos (sincronización automática)

---

**Deprecado:** 2026-03-12
