# Regla de Selección de Picks

## 🎯 Objetivo

Seleccionar el mejor pick por partido que maximice el valor esperado mientras mantiene un nivel razonable de precisión y riesgo.

## 📋 Regla Operativa v1

### Paso 1: Generar Todos los Picks Posibles

El sistema analiza todas las líneas de gol disponibles (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5) y detecta value bets con edge >= 5%.

### Paso 2: Filtrar Picks de Calidad

Solo se consideran picks que cumplan TODOS estos criterios:

| Filtro | Valor | Razón |
|--------|-------|-------|
| **Edge mínimo** | >= 5% | Ventaja significativa sobre el mercado |
| **EV** | > 0 | Valor esperado positivo (rentable a largo plazo) |
| **Odds mínimas** | >= 1.50 | Evita cuotas muy bajas con poco valor |
| **Odds máximas** | <= 3.50 | Evita cuotas muy altas con alta varianza |
| **Probabilidad mínima** | >= 45% | Confianza razonable del modelo |

### Paso 3: Seleccionar el Pick con Mayor EV

De los picks que pasaron los filtros, se elige el que tenga mayor valor esperado (EV).

```python
best_pick = max(valid_picks, key=lambda p: p['expected_value'])
```

### Paso 4: Desempate (si dos picks están muy cerca)

Si dos picks tienen EV similar (diferencia < 5%), se aplican criterios de desempate en orden:

1. **Mayor edge:** Más ventaja sobre el mercado
2. **Mayor probabilidad:** Más confianza del modelo
3. **Línea más estándar:** Preferencia por líneas comunes

#### Líneas Estándar (en orden de preferencia):
1. GL 2.5 (más común)
2. GL 1.5
3. GL 3.5
4. GL 0.5
5. GL 4.5

## 📊 Ejemplo Práctico

### Partido: Celje vs AEK Athens

**Picks detectados (antes de filtros):**

| Línea | Tipo | Odds | Edge | Prob | EV | ¿Válido? |
|-------|------|------|------|------|----|----|
| GL1.5 | OVER | 1.20 | 10.3% | 85% | +314 | ❌ Odds < 1.50 |
| GL2.5 | OVER | 1.70 | 16.5% | 65% | +1,102 | ✅ |
| GL3.5 | OVER | 2.62 | 15.5% | 48% | +1,681 | ✅ |
| GL4.5 | OVER | 5.00 | 12.7% | 35% | +2,915 | ❌ Odds > 3.50 |
| GL5.5 | OVER | 11.00 | 8.6% | 15% | +4,504 | ❌ Odds > 3.50 y Prob < 45% |

**Picks válidos después de filtros:**
- GL2.5 OVER: EV +1,102 CLP
- GL3.5 OVER: EV +1,681 CLP ← **SELECCIONADO** (mayor EV)

**Resultado:** Se selecciona GL3.5 OVER porque tiene el mayor EV entre los picks válidos.

## 🎯 Ventajas de Esta Regla

1. **Simple:** Fácil de entender y explicar
2. **Defendible:** Criterios claros y objetivos
3. **Testeable:** Fácil de medir y ajustar
4. **Equilibrada:** Balance entre valor y riesgo
5. **Conservadora:** Evita picks extremos (odds muy altas/bajas)

## 📈 Impacto Esperado

### Antes (sin filtros):
- Picks con odds de 11.00, 15.00, 26.00
- Alta varianza
- Probabilidades muy bajas (15-20%)

### Después (con filtros):
- Picks con odds entre 1.50 y 3.50
- Varianza controlada
- Probabilidades razonables (45%+)

## 🔧 Parámetros Configurables

Los filtros están definidos como constantes en `PickSelector`:

```python
MIN_EDGE = 0.05  # 5% mínimo
MIN_EV = 0  # EV positivo
MIN_ODDS = 1.50
MAX_ODDS = 3.50
MIN_PROBABILITY = 0.45  # 45% mínimo
```

Estos valores pueden ajustarse según la experiencia y resultados.

## 📊 Monitoreo

Para evaluar si la regla funciona bien, monitorear:

1. **Hit rate:** ¿Mejora con los filtros?
2. **ROI:** ¿Se mantiene positivo?
3. **Varianza:** ¿Disminuye la volatilidad?
4. **Distribución de odds:** ¿Están en el rango esperado?

## 🔄 Iteración Futura

Si los resultados no son satisfactorios, ajustar:

1. **Rangos de odds:** Ampliar o reducir
2. **Probabilidad mínima:** Aumentar para más conservador
3. **Edge mínimo:** Aumentar para más selectivo
4. **Pesos en desempate:** Cambiar prioridades

---

**Versión:** 1.0  
**Fecha:** 2026-03-12  
**Estado:** Implementado en `src/pick_selector.py`
