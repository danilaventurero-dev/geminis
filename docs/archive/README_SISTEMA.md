# Sistema de Value Betting - Guía Rápida

## ✅ Estado: OPERATIVO

El sistema está completamente funcional y listo para usar.

## 🎯 Uso Diario

### 1. Ejecutar Workflow (Una vez al día)
```bash
py workflow_completo_con_modelo.py
```
- Busca partidos del día
- Calcula xG con modelo real
- Detecta value bets (edge >= 5%)
- Guarda picks automáticamente

### 2. Ver Picks del Día
```bash
py view_picks.py
```
- Muestra todos los picks guardados
- Incluye xG, cuotas, edge, stake

### 3. Ver Performance
```bash
py view_performance.py
```
- Métricas generales (ROI, yield, CLV, hit rate)
- Performance por competición
- Performance por rango de edge
- Performance por goal line

### 4. Actualizar Closing Odds (Antes de partidos)
```bash
py update_closing_odds.py
```
- Ejecutar 5-10 min antes del inicio
- Calcula CLV (Closing Line Value)

### 5. Actualizar Resultados (Después de partidos)
```bash
py update_results.py
```
- Lee resultados de la DB
- Calcula profit/loss automáticamente

## 📊 Picks de Hoy (2026-03-10)

**4 value bets identificados - Total stake: 116.16€**

| Partido | Apuesta | Cuota | Edge | Stake |
|---------|---------|-------|------|-------|
| Galatasaray vs Liverpool | GL2.5 UNDER | 2.43 | 6.9% | 13.80€ |
| Atalanta vs Bayern | GL3.5 OVER | 2.18 | 5.6% | 11.18€ |
| Newcastle vs Barcelona | GL3.5 OVER | 2.05 | 16.5% | 32.97€ |
| Atlético vs Tottenham | GL2.5 OVER | 1.92 | 29.1% | 58.21€ |

## 🔍 Modo Observación (Recomendado)

**Objetivo:** Validar el sistema durante 20-30 apuestas

**Estrategia:**
- Stakes conservadores (50% del sugerido)
- Tracking completo de todas las métricas
- Análisis después de cada jornada

**Métricas clave a monitorear:**
- **CLV (Closing Line Value):** Debe ser > 0% (indica modelo sharp)
- **ROI:** Objetivo > 5% después de 20+ picks
- **Hit Rate:** ~50-55% es bueno para value betting
- **Performance por edge:** Edges altos deben = mejor ROI

## 📁 Archivos Principales

### Scripts de Uso Diario
- `workflow_completo_con_modelo.py` - Workflow principal ⭐
- `view_picks.py` - Ver picks guardados
- `view_performance.py` - Ver métricas
- `update_closing_odds.py` - Actualizar closing odds
- `update_results.py` - Actualizar resultados

### Documentación
- `SISTEMA_COMPLETO.md` - Documentación completa del sistema
- `VALIDACION_FINAL.md` - Validación del sistema (90% tests passing)

### Configuración
- `.env` - Credenciales de DB y APIs

## 🎲 Cómo Funciona el Sistema

1. **Obtiene partidos** del día de la base de datos
2. **Calcula xG** usando modelo real con datos históricos
3. **Simula partidos** con distribución de Poisson
4. **Compara** probabilidades del modelo vs mercado
5. **Detecta value** cuando edge >= 5%
6. **Calcula stakes** con Kelly criterion simplificado
7. **Guarda todo** en base de datos para tracking

## 📈 Base de Datos

**Tabla: `value_picks`**
- Almacena: match info, xG, cuotas, probabilidades, edge, stake, resultado, P/L, CLV
- Vistas: performance general, por competición, por edge, por goal line

## ⚠️ Importante

- **CLV positivo** = Modelo es sharp (buena señal)
- **CLV negativo** = Revisar modelo (mala señal)
- **Una goal line por partido** (limitación del bookmaker)
- **Closing odds manual** (por ahora)

## 🚀 Próximos Pasos

1. Ejecutar workflow diario
2. Actualizar closing odds antes de partidos
3. Actualizar resultados después de partidos
4. Revisar métricas semanalmente
5. Después de 20-30 picks: Analizar y decidir si aumentar stakes

## 📞 Soporte

Si algo falla:
1. Verificar logs en consola
2. Revisar `.env` para credenciales
3. Ejecutar `py check_db.py` para verificar DB

---

**Creado:** 2026-03-10  
**Estado:** ✅ Operativo
