# Situación: Cuotas Champions League - 10 Marzo 2026

## 🎯 Objetivo

Obtener cuotas Over/Under 2.5 para los 4 partidos de Champions League de mañana (martes 10 marzo):

1. **17:45 UTC** - Galatasaray vs Liverpool
2. **20:00 UTC** - Atlético Madrid vs Tottenham
3. **20:00 UTC** - Newcastle vs Barcelona
4. **20:00 UTC** - Atalanta vs Bayern München

---

## 📊 Estado Actual

### ✅ Lo que TENEMOS:
- ✅ Partidos sincronizados en la base de datos (176 partidos Champions)
- ✅ Estadísticas de ligas domésticas (La Liga, Premier, Bundesliga, Serie A)
- ✅ Sistema de detección de value bets funcionando (ROI +18% en La Liga)
- ✅ Predicciones para 3 de 4 partidos (falta Galatasaray - no tenemos liga turca)

### ❌ Lo que NO TENEMOS:
- ❌ Cuotas Over/Under 2.5 en The Odds API (aún no publicadas)
- ❌ Cuotas Over/Under 2.5 en API-Football (aún no publicadas)
- ❌ Acceso a Betsson por scraping (error DNS: "getaddrinfo failed")

### ⚠️ Confirmación del Usuario:
- **El usuario verificó que Betsson YA tiene las cuotas publicadas**
- Las casas de apuestas publican cuotas con 24-48h de anticipación
- El problema es técnico (no podemos acceder), no de disponibilidad

---

## 🔍 Investigación Realizada

### 1. The Odds API (Fuente Actual)
```bash
py scripts/check_tomorrow_matches.py
```
**Resultado:** ❌ No tiene cuotas O/U 2.5 para Champions League
- Tiene los eventos listados
- Solo tiene otros mercados (1X2, etc.)
- Requests usados: 15/500

### 2. API-Football
```bash
py scripts/debug_api_football_odds.py
```
**Resultado:** ❌ Respuesta vacía (`"results": 0`)
- La API responde correctamente
- Pero no tiene datos de cuotas aún
- Posible que el tier gratuito no incluya cuotas

### 3. Betsson Scraping
```bash
py scripts/test_betsson_scraper.py
```
**Resultado:** ❌ Error de conexión
```
[Errno 11001] getaddrinfo failed
```
**Posibles causas:**
- Betsson bloquea acceso desde ciertas IPs/países
- Requiere JavaScript para cargar contenido
- Necesita cookies/sesión específica
- Problema de red local

### 4. Oddsportal Scraping
```bash
py scripts/test_oddsportal_scraper.py
```
**Resultado:** ❌ No encuentra los partidos
- Puede acceder al sitio
- Pero no puede parsear la estructura HTML correctamente

---

## 💡 Soluciones Disponibles

### Opción 1: Ingreso Manual (RECOMENDADA PARA HOY) ⭐
**Script:** `scripts/manual_odds_input.py`

**Ventajas:**
- ✅ Funciona inmediatamente
- ✅ Usa las cuotas reales de Betsson
- ✅ Solo toma 2-3 minutos

**Proceso:**
```bash
py scripts/manual_odds_input.py
```
1. Abre Betsson en el navegador
2. Copia las cuotas O/U 2.5 de cada partido
3. Ingresa las cuotas en el script
4. Ejecuta detección de value bets

**Tiempo:** 5 minutos

---

### Opción 2: Esperar The Odds API (AUTOMÁTICA)
**Script:** `scripts/check_tomorrow_matches.py` (cada 6 horas)

**Ventajas:**
- ✅ Completamente automático
- ✅ Ya implementado y funcionando
- ✅ No requiere trabajo adicional

**Desventajas:**
- ⏰ Puede tardar 12-24 horas
- ⏰ Los partidos son mañana en la tarde/noche

**Proceso:**
```bash
# Verificar cada 6 horas
py scripts/check_tomorrow_matches.py

# Cuando estén disponibles:
py scripts/detect_value_all_leagues.py
```

**Tiempo:** Esperar 12-24h

---

### Opción 3: Arreglar Betsson Scraping (TÉCNICA)
**Requiere:** Selenium/Playwright para JavaScript

**Ventajas:**
- ✅ Automático una vez implementado
- ✅ Cuotas tempranas (Betsson publica antes)

**Desventajas:**
- ⏰ Requiere 1-2 horas de implementación
- 🔧 Más complejo (navegador headless)
- 🔧 Puede requerir mantenimiento

**Implementación:**
```python
# Usar Selenium o Playwright
from selenium import webdriver
from selenium.webdriver.common.by import By

driver = webdriver.Chrome()
driver.get("https://www.betsson.com/es/apuestas/futbol/uefa-champions-league")
# ... extraer cuotas del DOM
```

**Tiempo:** 1-2 horas

---

### Opción 4: Probar Otros Scrapers
**Alternativas:**
- Flashscore.com
- SofaScore.com
- Bet365 (requiere cuenta)

**Ventajas:**
- ✅ Pueden tener mejor acceso

**Desventajas:**
- ⏰ Requiere implementación nueva
- ❓ No sabemos si tienen las cuotas

**Tiempo:** 1-2 horas por sitio

---

## 🎯 Recomendación FINAL

### Para los partidos de MAÑANA:

**Usar Opción 1: Ingreso Manual**

```bash
py scripts/manual_odds_input.py
```

**Razones:**
1. ✅ Funciona inmediatamente (5 minutos)
2. ✅ Usa cuotas reales de Betsson (que ya están publicadas)
3. ✅ Permite detectar value bets HOY
4. ✅ No requiere esperar ni implementar nada nuevo

### Para el FUTURO:

**Implementar estrategia híbrida:**

1. **Primaria:** The Odds API (ya funciona, gratis, confiable)
2. **Backup:** Selenium + Betsson (para cuotas tempranas)
3. **Fallback:** Ingreso manual (casos excepcionales)

---

## 📝 Próximos Pasos

### Inmediato (HOY):
1. ✅ Ejecutar `py scripts/manual_odds_input.py`
2. ✅ Ingresar cuotas de Betsson manualmente
3. ✅ Ejecutar `py scripts/detect_value_all_leagues.py`
4. ✅ Obtener value bets para mañana

### Corto Plazo (Esta Semana):
1. Implementar Selenium + Betsson scraper
2. Crear estrategia híbrida con fallback
3. Automatizar verificación cada 6 horas

### Largo Plazo:
1. Evaluar API-Football tier de pago (si incluye cuotas)
2. Considerar Betfair API (cuotas más tempranas)
3. Documentar proceso completo

---

## 🔧 Scripts Disponibles

| Script | Propósito | Estado |
|--------|-----------|--------|
| `check_tomorrow_matches.py` | Verificar cuotas disponibles | ✅ Funciona |
| `detect_value_all_leagues.py` | Detectar value bets | ✅ Funciona |
| `manual_odds_input.py` | Ingresar cuotas manualmente | ✅ Nuevo |
| `get_odds_api_football.py` | Obtener de API-Football | ⚠️ Sin cuotas |
| `test_betsson_scraper.py` | Probar scraper Betsson | ❌ Error DNS |
| `test_oddsportal_scraper.py` | Probar scraper Oddsportal | ❌ No parsea |
| `debug_api_football_odds.py` | Debug API-Football | ✅ Funciona |

---

## 📊 Resumen Ejecutivo

**Situación:** Las cuotas O/U 2.5 para Champions League de mañana NO están disponibles en las APIs que usamos, pero SÍ están en Betsson (confirmado por usuario).

**Problema:** No podemos acceder a Betsson por scraping (error DNS).

**Solución Inmediata:** Ingreso manual de cuotas desde Betsson (5 minutos).

**Solución a Largo Plazo:** Implementar Selenium para scraping de Betsson + mantener The Odds API como fuente principal.

**Acción Requerida:** Ejecutar `py scripts/manual_odds_input.py` y copiar cuotas de Betsson.

---

## 🤔 Preguntas Frecuentes

**P: ¿Por qué The Odds API no tiene las cuotas?**
R: Las casas de apuestas publican cuotas en diferentes momentos. The Odds API agrega de múltiples fuentes y puede tardar 12-24h.

**P: ¿API-Football no incluye cuotas?**
R: El tier gratuito puede no incluir cuotas, o las cuotas aún no están disponibles. Necesitamos verificar la documentación.

**P: ¿Por qué no funciona el scraping de Betsson?**
R: Error DNS sugiere bloqueo por IP/país o que el sitio requiere JavaScript. Selenium/Playwright puede resolver esto.

**P: ¿Es seguro ingresar cuotas manualmente?**
R: Sí, es una solución temporal válida. El sistema validará las cuotas y las usará para predicciones.

**P: ¿Cuánto tiempo toma el ingreso manual?**
R: 2-3 minutos para 4 partidos (30-45 segundos por partido).
