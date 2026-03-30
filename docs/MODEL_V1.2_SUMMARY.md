# Modelo v1.2 - Resumen y Estado Actual

## Estado del Modelo

**Versión**: v1.2 (sin calibración)
**Fecha**: 2026-03-09
**Dataset**: 158 partidos (La Liga 2024-2025, jornadas 1-27)

## Arquitectura

### Pipeline Completo:
1. ✅ Recolección de datos (API-Football + Football-Data.org)
2. ✅ Cálculo de expected goals (ratings + Poisson)
3. ✅ Simulación de partidos (matriz 7x7)
4. ✅ Cálculo de probabilidades (O/U 2.5, 1X2, BTTS)

### Componentes Principales:

**Team Statistics Service**
- Calcula promedios de goles por equipo (home/away)
- Ventana: temporada completa + últimos 5 partidos
- Filtra por contexto (home vs away)

**Rating Calculator**
- Attack rating = avg_goals / league_avg
- Defense rating = avg_goals_against / league_avg
- Shrinkage: 0.7 * rating + 0.3 * 1.0
- Ponderación: 0.75 * season + 0.25 * recent

**Expected Goals Calculator**
- Home: league_avg_home * home_attack * away_defense * 1.10
- Away: league_avg_away * away_attack * home_defense
- Guardrails: Total [0.8, 5.0], Home [0.5, 3.5], Away [0.3, 3.0]

**Match Simulation Engine**
- Distribución de Poisson para cada equipo
- Matriz de probabilidades 7x7
- Agregación a mercados: O/U 2.5, 1X2, BTTS

## Métricas de Rendimiento

### Evaluación en 158 partidos:

| Métrica | Valor | Interpretación |
|---------|-------|----------------|
| **Bias** | -0.05 goles/partido | ✓ Casi cero (excelente) |
| **MAE** | 1.28 goles/partido | ✓ Razonable para modelo simple |
| **Accuracy O/U 2.5** | 60.8% | ⚠️ Prometedor pero muestra pequeña |
| **Ratio calibración** | 0.993 | ✓ Muy cercano a 1.0 |

### Distribución de Errores:
- Sobrestimaciones: 53.8%
- Subestimaciones: 45.6%
- Distribución balanceada

### Análisis por Buckets:

| Bucket Total Predicho | Partidos | Avg Pred | Avg Real | Ratio |
|----------------------|----------|----------|----------|-------|
| 0.0 - 2.0 | 37 | 1.54 | 2.08 | 1.353 |
| 2.0 - 2.5 | 36 | 2.25 | 2.58 | 1.146 |
| 2.5 - 3.0 | 30 | 2.73 | 2.47 | 0.903 |
| 3.0 - 3.5 | 31 | 3.24 | 2.90 | 0.897 |
| 3.5+ | 24 | 4.07 | 3.38 | 0.830 |

**Patrón identificado**: 
- Predicciones bajas → subestiman
- Predicciones altas → sobrestiman
- Bias global se compensa pero distribución no es lineal

## Decisiones de Calibración

### Calibración por Buckets - NO IMPLEMENTADA

**Evaluación con train/test split (126/32):**

| Métrica | Sin Calibración | Con Calibración | Resultado |
|---------|----------------|-----------------|-----------|
| MAE | 1.381 | 1.412 | ✗ Empeora +2.3% |
| Accuracy O/U | 62.5% | 50.0% | ✗ Cae -12.5 pp |
| Brier Score | 0.375 | 0.500 | ✗ Empeora +33% |

**Conclusión**: Calibración introduce overfitting con muestra pequeña (~25 partidos/bucket).

**Decisión**: Mantener modelo v1.2 sin calibración.

## Limitaciones Reconocidas

### 1. Muestra Pequeña
- 158 partidos es insuficiente para validación robusta
- Recomendado: 500-2000 partidos
- Accuracy 60.8% necesita confirmación con más datos

### 2. Sin Datos Históricos
- Solo temporada 2024-2025 de La Liga
- API-Football tier gratuito limita acceso a temporadas anteriores
- Imposible validar estabilidad temporal del modelo

### 3. Sin xG Real
- Usando goles como proxy para estadísticas
- No hay datos de xG real de proveedores especializados
- Limita precisión del modelo

### 4. Liga Única
- Solo validado en La Liga
- No sabemos si generaliza a otras ligas
- Diferentes estilos de juego pueden afectar rendimiento

## Fortalezas del Modelo

### 1. Bias Casi Cero
- No sesgo sistemático de sobre/subestimación
- Predicciones centradas en promedio correcto
- Muy positivo para modelo simple

### 2. MAE Razonable
- 1.28 goles/partido está en rango normal (1.2-1.4)
- Comparable con modelos simples de la literatura
- Base sólida para mejoras futuras

### 3. Arquitectura Limpia
- Componentes bien separados
- Fácil de mantener y extender
- Pipeline completo funcional

### 4. Accuracy Prometedor
- 60.8% en O/U 2.5 es superior a azar (50%)
- Si se mantiene en muestras grandes, puede ser explotable
- Margen de mejora identificado

## Próximos Pasos

### Paso 5: Comparar con Cuotas y Detectar Value

**Objetivo**: Identificar oportunidades donde el modelo encuentra valor vs mercado.

**Componentes a implementar**:
1. Odds Collector: Obtener cuotas de casas de apuestas
2. Implied Probability Calculator: Convertir cuotas a probabilidades
3. Value Detector: Comparar probabilidades del modelo vs mercado
4. Edge Calculator: Calcular ventaja esperada (EV)

**Criterio de value**:
```
value = model_probability > implied_probability + threshold
EV = (model_prob * odds) - 1
```

**Threshold inicial**: 5-10% (conservador)

### Validación Continua

**Estrategia**:
- Validar modelo con cada nueva jornada
- Acumular datos orgánicamente
- Monitorear métricas en producción
- Ajustar si accuracy cae consistentemente

**Métricas a trackear**:
- Accuracy O/U 2.5 por jornada
- MAE rolling (últimos 50 partidos)
- Bias rolling
- ROI si se implementa stake

## Conclusión

El modelo v1.2 muestra **señales prometedoras** pero requiere **validación con más datos**. 

La decisión correcta es:
1. ✅ Avanzar al paso 5 (comparar con cuotas)
2. ✅ Validar en producción con datos nuevos
3. ✅ Acumular más partidos antes de explotación real
4. ⚠️ Reconocer limitaciones de muestra pequeña

**No es un modelo listo para producción**, pero es una **base sólida para desarrollo iterativo**.
