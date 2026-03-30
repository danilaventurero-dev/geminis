# Oddsportal Scraping Guide

## Situación Actual (2024-2026)

Oddsportal cambió significativamente su estructura en 2023-2024:

### Cambios Principales
1. **JavaScript Rendering**: El contenido ahora se carga dinámicamente con JavaScript
2. **Estructura HTML**: Cambió completamente la estructura de clases y IDs
3. **Anti-Scraping**: Implementaron medidas contra scraping automatizado
4. **Rate Limiting**: Límites más estrictos en requests

### Implicaciones
- ❌ `httpx` + `BeautifulSoup` ya no es suficiente
- ✅ Se necesita `Playwright` o `Selenium` para renderizar JavaScript
- ⚠️ El scraping puede ser bloqueado o requerir CAPTCHA
- ⚠️ La estructura HTML puede cambiar sin aviso

## Opciones Disponibles

### Opción 1: Playwright (Recomendado para Scraping)

**Ventajas:**
- ✅ Renderiza JavaScript correctamente
- ✅ Puede manejar contenido dinámico
- ✅ Simula navegador real
- ✅ Puede tomar screenshots para debugging

**Desventajas:**
- ❌ Más lento (2-5 segundos por página)
- ❌ Consume más recursos (RAM, CPU)
- ❌ Requiere instalación de navegador
- ❌ Más complejo de mantener

**Instalación:**
```bash
pip install playwright
playwright install chromium
```

**Código de Ejemplo:**
```python
from playwright.async_api import async_playwright

async with async_playwright() as p:
    browser = await p.chromium.launch(headless=True)
    page = await browser.new_page()
    await page.goto('https://www.oddsportal.com/...')
    
    # Esperar a que cargue el contenido
    await page.wait_for_selector('.odds-table')
    
    # Extraer datos
    odds = await page.query_selector_all('.odds-value')
    
    await browser.close()
```

### Opción 2: The Odds API (Recomendado para Producción)

**Ventajas:**
- ✅ API oficial y confiable
- ✅ 500 requests gratis/mes
- ✅ Datos estructurados (JSON)
- ✅ Múltiples bookmakers
- ✅ Histórico de cuotas
- ✅ Sin riesgo de bloqueo

**Desventajas:**
- ❌ Limitado en tier gratuito
- ❌ Requiere pago para uso intensivo ($10-30/mes)

**Instalación:**
```bash
# No requiere instalación especial
pip install httpx  # Ya lo tienes
```

**Registro:**
1. Ir a https://the-odds-api.com/
2. Crear cuenta gratis
3. Obtener API key
4. 500 requests/mes gratis

**Código de Ejemplo:**
```python
import httpx

API_KEY = "tu_api_key"
SPORT = "soccer_spain_la_liga"
MARKET = "totals"  # Over/Under

url = f"https://api.the-odds-api.com/v4/sports/{SPORT}/odds/"
params = {
    "apiKey": API_KEY,
    "regions": "eu",
    "markets": MARKET,
    "oddsFormat": "decimal"
}

response = httpx.get(url, params=params)
data = response.json()

# Extraer cuotas Over/Under 2.5
for game in data:
    for bookmaker in game['bookmakers']:
        for market in bookmaker['markets']:
            if market['key'] == 'totals':
                for outcome in market['outcomes']:
                    if outcome['point'] == 2.5:
                        print(f"{outcome['name']}: {outcome['price']}")
```

### Opción 3: Input Manual (Para Testing)

**Ventajas:**
- ✅ Rápido para validar el sistema
- ✅ Sin dependencias externas
- ✅ Control total sobre los datos

**Desventajas:**
- ❌ No escalable
- ❌ Tedioso para muchos partidos
- ❌ Propenso a errores humanos

**Uso:**
```python
from src.oddsportal_scraper import ManualOddsInput

# Opción A: Desde diccionario
odds = {
    "Barcelona_vs_Real Madrid": (1.85, 2.05),
    "Atletico_vs_Sevilla": (2.10, 1.75)
}
odds_data = ManualOddsInput.load_from_dict(odds)

# Opción B: Desde CSV
odds_data = ManualOddsInput.load_from_csv("odds_jornada_26.csv")
```

## Recomendación por Caso de Uso

### Para Validación Inicial (AHORA)
**→ Opción 3: Input Manual**
- Busca cuotas de cierre en Oddsportal manualmente
- Carga en CSV o diccionario
- Valida que el sistema funciona correctamente

### Para Desarrollo y Testing
**→ Opción 2: The Odds API (Tier Gratuito)**
- 500 requests/mes = ~16 requests/día
- Suficiente para testear con 1-2 jornadas por semana
- Datos confiables y estructurados

### Para Producción (Futuro)
**→ Opción 2: The Odds API (Tier Pago)**
- $10-30/mes según uso
- Acceso a histórico completo
- Múltiples ligas y mercados
- Soporte técnico

### Si Quieres Scraping Real
**→ Opción 1: Playwright**
- Solo si The Odds API no es viable
- Requiere mantenimiento constante
- Riesgo de bloqueo

## Implementación Recomendada

### Fase 1: Validación (1-2 semanas)
```
Input Manual → Validar modelo → Confirmar ROI positivo
```

### Fase 2: Automatización (2-4 semanas)
```
The Odds API (gratis) → Testear en producción → Medir CLV
```

### Fase 3: Escalado (1-2 meses)
```
The Odds API (pago) → Múltiples ligas → Sistema completo
```

## Estructura HTML de Oddsportal (Referencia)

**NOTA:** Esta estructura puede cambiar en cualquier momento.

### Página de Resultados
```html
<!-- URL: /football/spain/laliga-2024-2025/results/ -->
<div class="eventRow">
    <div class="name">
        <a href="/football/spain/laliga-2024-2025/barcelona-real-madrid-xyz/">
            Barcelona - Real Madrid
        </a>
    </div>
    <div class="score">2:1</div>
    <div class="odds-cell">...</div>
</div>
```

### Página de Partido
```html
<!-- URL: /football/spain/laliga-2024-2025/barcelona-real-madrid-xyz/ -->
<div class="odds-tabs">
    <div class="tab" data-market="over-under">Over/Under</div>
</div>

<div class="odds-table">
    <div class="odds-row">
        <div class="bookmaker">Pinnacle</div>
        <div class="odds-value over">1.85</div>
        <div class="odds-value under">2.05</div>
    </div>
</div>
```

**⚠️ IMPORTANTE:** Estas clases son ejemplos. Debes inspeccionar el HTML real.

## Consideraciones Legales y Éticas

### ✅ Permitido
- Scraping para uso personal y educativo
- Respetar robots.txt
- Delays entre requests (2-3 segundos mínimo)
- No sobrecargar el servidor

### ❌ No Permitido
- Scraping comercial sin permiso
- Reventa de datos
- Ataques DDoS o sobrecarga
- Evadir medidas anti-scraping

### 📋 Mejores Prácticas
1. Usar User-Agent realista
2. Implementar rate limiting
3. Cachear resultados
4. Manejar errores gracefully
5. Respetar términos de servicio

## Conclusión

**Para tu caso específico:**

1. **AHORA**: Usa input manual para validar el sistema con jornada 26
2. **PRÓXIMA SEMANA**: Regístrate en The Odds API (gratis)
3. **PRÓXIMO MES**: Si el modelo es rentable, considera tier pago

**No implementes Playwright scraping a menos que:**
- The Odds API no cubra tus necesidades
- Estés dispuesto a mantener el código constantemente
- Tengas experiencia con scraping y anti-scraping

## Recursos

- **The Odds API**: https://the-odds-api.com/
- **Playwright Docs**: https://playwright.dev/python/
- **Oddsportal**: https://www.oddsportal.com/
- **BeautifulSoup**: https://www.crummy.com/software/BeautifulSoup/

## Siguiente Paso

Ejecuta este comando para crear un CSV de ejemplo:

```bash
py scripts/create_odds_template.py
```

Luego llena las cuotas manualmente y carga con:

```bash
py scripts/detect_value_bets_from_csv.py odds_jornada_26.csv
```
