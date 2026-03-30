# Scripts de Testing (Deprecados)

Tests ad-hoc y pruebas rápidas que fueron útiles durante el desarrollo.

## 🧪 Tipos de Scripts

- `test_*.py` - Tests ad-hoc (no pytest)
- `simple_*.py` - Tests simples
- `quick_*.py` - Tests rápidos
- `simulate_*.py` - Simulaciones

## 🎯 Alternativa Moderna

En lugar de estos scripts, usa:

```bash
# Tests unitarios con pytest
pytest

# Tests con coverage
pytest --cov=src

# Tests específicos
pytest tests/test_xg_calculator.py
```

## 📝 Nota

Los tests formales están en la carpeta `tests/` en la raíz del proyecto.

---

**Deprecado:** 2026-03-12
