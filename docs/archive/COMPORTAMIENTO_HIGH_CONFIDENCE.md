# Comportamiento de --high-confidence

## 🎯 Problema Identificado

**Escenario:**
1. Ejecutas con `--high-confidence` → Genera picks de ligas con ≥50 partidos
2. Ejecutas SIN `--high-confidence` → Encuentra los picks anteriores y se detiene

**¿Por qué pasa esto?**

Cuando ejecutas SIN `--high-confidence`, el sistema:
1. Busca TODAS las ligas con partidos de hoy
2. Encuentra que algunos de esos partidos YA tienen picks (de la ejecución anterior)
3. Te pregunta si quieres reemplazarlos
4. Si dices "no", se detiene y NO procesa las otras ligas

## ✅ Solución Implementada

Ahora el sistema muestra claramente QUÉ picks existen y de QUÉ ligas:

```bash
⚠️  Ya existen picks para 5 partidos:

   UEFA Champions League:
      - Real Madrid vs Barcelona
      - Bayern vs PSG

   UEFA Europa League:
      - Arsenal vs Sevilla
      - ...

¿Deseas reemplazar los picks existentes? (s/n): n

❌ Operación cancelada. Los picks existentes se mantienen.

💡 Consejos:
   - Usa --force-replace para reemplazar automáticamente
   - Usa --high-confidence para procesar solo ligas con ≥50 partidos históricos
   - Los picks existentes son de: UEFA Champions League, UEFA Europa League
```

## 📋 Casos de Uso

### Caso 1: Generar picks solo de ligas confiables (RECOMENDADO)

```bash
py cli.py predict --high-confidence
```

**Resultado:**
- Procesa solo ligas con ≥50 partidos históricos
- Genera picks de alta calidad
- Evita ligas con pocos datos

### Caso 2: Generar picks de TODAS las ligas

```bash
py cli.py predict
```

**Resultado:**
- Procesa TODAS las ligas con partidos de hoy
- Incluye ligas con pocos datos históricos
- Puede generar picks de menor calidad

### Caso 3: Ya generaste con --high-confidence, ahora quieres OTRAS ligas

**Problema:** Si ejecutas sin `--high-confidence`, encuentra los picks existentes y se detiene.

**Solución 1: Usar --force-replace (reemplaza TODO)**
```bash
py cli.py predict --force-replace
```
⚠️ Esto REEMPLAZA los picks de alta confianza con picks de TODAS las ligas (no recomendado)

**Solución 2: Generar picks de ligas específicas (FUTURO)**
```bash
# Próximamente
py cli.py predict --leagues "Ligue 1" "Brasileirão"
```

**Solución 3: Mantener solo picks de alta confianza (RECOMENDADO)**
```bash
# No hagas nada, mantén los picks de alta confianza
# Las otras ligas probablemente no tienen suficientes datos
```

## 🎯 Recomendación

### Workflow Diario Recomendado

```bash
# 1. Actualizar resultados de ayer
py cli.py sync --update-results

# 2. Generar picks SOLO de ligas confiables
py cli.py predict --high-confidence

# 3. Ver performance
py cli.py performance
```

### ¿Por qué solo --high-confidence?

1. **Calidad:** Ligas con ≥50 partidos tienen datos suficientes para xG confiable
2. **Precisión:** El modelo funciona mejor con más datos históricos
3. **ROI:** Picks de ligas confiables tienen mejor performance

### ¿Cuándo usar sin --high-confidence?

Solo si:
- Quieres experimentar con ligas nuevas
- Estás testeando el modelo
- Sabes que una liga específica tiene buenos datos (aunque <50 partidos)

## 🔍 Entender el Comportamiento

### Con --high-confidence

```
Ligas disponibles hoy:
- Champions League (80 partidos históricos) ✅
- Europa League (70 partidos históricos) ✅
- Ligue 1 (60 partidos históricos) ✅
- Liga Chilena (30 partidos históricos) ❌
- Liga Colombiana (20 partidos históricos) ❌

Procesa: Champions, Europa, Ligue 1
Ignora: Liga Chilena, Liga Colombiana
```

### Sin --high-confidence

```
Ligas disponibles hoy:
- Champions League (80 partidos históricos) ✅
- Europa League (70 partidos históricos) ✅
- Ligue 1 (60 partidos históricos) ✅
- Liga Chilena (30 partidos históricos) ✅
- Liga Colombiana (20 partidos históricos) ✅

Procesa: TODAS las ligas
```

## ⚠️ Advertencia

Si ejecutas en este orden:

```bash
# 1. Primera ejecución (solo ligas confiables)
py cli.py predict --high-confidence
# Genera 10 picks de Champions, Europa, Ligue 1

# 2. Segunda ejecución (todas las ligas)
py cli.py predict
# Encuentra los 10 picks existentes
# Te pregunta si reemplazar
# Si dices "sí", REEMPLAZA los 10 picks buenos con picks de TODAS las ligas
```

**Resultado:** Terminas con picks de ligas con pocos datos (menor calidad)

## 💡 Solución Futura (Fase 3)

En la Fase 3 de refactorización, implementaremos:

```bash
# Generar picks de ligas específicas
py cli.py predict --leagues "Ligue 1" "Brasileirão"

# Agregar picks sin reemplazar existentes
py cli.py predict --leagues "Liga Chilena" --append

# Generar picks de ligas NO procesadas
py cli.py predict --exclude-existing
```

## 📊 Resumen

| Comando | Ligas Procesadas | Recomendado |
|---------|------------------|-------------|
| `predict --high-confidence` | Solo ≥50 partidos | ✅ SÍ |
| `predict` | Todas las ligas | ⚠️ Solo para testing |
| `predict --force-replace` | Todas (reemplaza) | ❌ NO (pierde picks buenos) |

## 🎯 Regla de Oro

**Usa siempre `--high-confidence` para el workflow diario.**

Solo ejecuta sin `--high-confidence` si:
1. Estás testeando
2. Sabes lo que estás haciendo
3. Quieres experimentar con ligas nuevas

---

**Fecha:** 2026-03-12  
**Mejora:** Mensajes más claros sobre picks existentes y ligas procesadas
