# Fuentes Alternativas de Cuotas

## 🎯 Problema Actual

The Odds API no tiene cuotas Over/Under 2.5 para los partidos de Champions League de mañana (probablemente porque las casas de apuestas aún no las han publicado).

## 📊 Alternativas de Fuentes de Cuotas

### 1. APIs Comerciales

#### A. **Odds API** (Actual)
- **URL:** https://the-odds-api.com/
- **Precio:** $0 (500 requests/mes) | $10-30/mes (más requests)
- **Cobertura:** Buena para ligas principales
- **Ventaja:** Fácil de usar, bien documentada
- **Desventaja:** Cuotas no siempre disponibles con anticipación

#### B. **API-Football (Rapid API)**
- **URL:** https://rapidapi.com/api-sports/api/api-football
- **Precio:** $0 (100 requests/día) | $10-50/mes
- **Cobertura:** Excelente, incluye cuotas históricas
- **Ventaja:** Misma API que usas para partidos
- **Desventaja:** Rate limits estrictos en tier gratuito
- **Endpoint:** `/odds` - Ya tienes el cliente implementado

#### C. **BetFair API**
- **URL:** https://www.betfair.com/exchange/plus/
- **Precio:** Gratis (requiere cuenta)
- **Cobertura:** Excelente, exchange de apuestas
- **Ventaja:** Cuotas en tiempo real, muy precisas
- **Desventaja:** Complejo de implementar, requiere autenticación OAuth

#### D. **Pinnacle API**
- **URL:** https://www.pinnacle.com/en/api/
- **Precio:** Gratis (requiere cuenta con fondos)
- **Cobertura:** Excelente
- **Ventaja:** Cuotas muy competitivas (sharp bookmaker)
- **Desventaja:** Requiere cuenta activa

### 2. Web Scraping

#### A. **Oddsportal.com**
- **URL:** https://www.oddsportal.com/
- **Precio:** Gratis
- **Cobertura:** Excelente, agrega múltiples bookmakers
- **Ventaja:** Datos históricos, comparación de cuotas
- **Desventaja:** Requiere scraping (puede ser bloqueado)
- **Ya tienes:** Guía en `docs/ODDSPORTAL_SCRAPING_GUIDE.md`

#### B. **Flashscore.com**
- **URL:** https://www.flashscore.com/
- **Precio:** Gratis
- **Cobertura:** Muy buena
- **Ventaja:** Interfaz simple, fácil de scrapear
- **Desventaja:** Puede cambiar estructura HTML

#### C. **SofaScore.com**
- **URL:** https://www.sofascore.com/
- **Precio:** Gratis
- **Cobertura:** Excelente
- **Ventaja:** API no oficial disponible
- **Desventaja:** No oficial, puede cambiar

### 3. Bookmakers Directos

#### A. **Bet365**
- Cuotas disponibles 3-4 días antes
- Requiere scraping o API no oficial

#### B. **William Hill**
- API disponible para afiliados
- Cuotas tempranas

#### C. **Betfair Exchange**
- API oficial
- Cuotas más tempranas (mercado de intercambio)

---

## 🚀 Recomendaciones por Prioridad

### Opción 1: API-Football (RECOMENDADA)
**Ya tienes el cliente implementado** en `src/api_client.py`

```python
# Ya existe en tu código
async def get_fixture_odds(self, fixture_id: int) -> APIResponse:
    """Get odds for a specific fixture."""
    endpoint = f"/odds"
    params = {"fixture": fixture_id}
    return await self._make_request(endpoint, params)
```

**Ventajas:**
- ✅ Ya implementado
- ✅ Misma API que usas para partidos
- ✅ Tier gratuito: 100 requests/día
- ✅ Cuotas históricas disponibles

**Implementación:** 5-10 minutos

---

### Opción 2: Oddsportal Scraping
**Ya tienes la guía** en `docs/ODDSPORTAL_SCRAPING_GUIDE.md`

**Ventajas:**
- ✅ Gratis
- ✅ Agrega múltiples bookmakers
- ✅ Cuotas históricas

**Desventajas:**
- ⚠️ Puede ser bloqueado
- ⚠️ Requiere mantenimiento

**Implementación:** 1-2 horas

---

### Opción 3: Betfair API
**Cuotas más tempranas y precisas**

**Ventajas:**
- ✅ Cuotas en tiempo real
- ✅ Exchange = cuotas más precisas
- ✅ API oficial

**Desventajas:**
- ⚠️ Requiere cuenta Betfair
- ⚠️ Autenticación OAuth compleja

**Implementación:** 3-4 horas

---

## 💡 Estrategia Híbrida (MEJOR)

Usar múltiples fuentes con fallback:

```python
async def get_odds_with_fallback(match):
    # 1. Intentar The Odds API
    odds = await the_odds_api.get_odds(match)
    if odds:
        return odds
    
    # 2. Intentar API-Football
    odds = await api_football.get_odds(match)
    if odds:
        return odds
    
    # 3. Intentar Oddsportal (scraping)
    odds = await oddsportal_scraper.get_odds(match)
    if odds:
        return odds
    
    # 4. Sin cuotas disponibles
    return None
```

**Ventajas:**
- ✅ Máxima cobertura
- ✅ Redundancia
- ✅ Siempre encuentra cuotas

---

## 🎯 Plan de Acción INMEDIATO

### Para los partidos de mañana:

**Opción A: Esperar (SIMPLE)**
- Ejecutar `py scripts/check_tomorrow_matches.py` cada 6 horas
- Cuando las cuotas estén disponibles, ejecutar `py scripts/detect_value_all_leagues.py`
- **Tiempo:** 0 minutos
- **Probabilidad de éxito:** 80% (cuotas disponibles en 12-24h)

**Opción B: Implementar API-Football (RÁPIDO)**
- Modificar `src/api_client.py` para obtener cuotas
- Crear adaptador para convertir formato API-Football → The Odds API
- **Tiempo:** 10-15 minutos
- **Probabilidad de éxito:** 90%

**Opción C: Scraping Oddsportal (MEDIO)**
- Implementar scraper básico
- Obtener cuotas manualmente para los 4 partidos
- **Tiempo:** 30-60 minutos
- **Probabilidad de éxito:** 70%

---

## 📋 Código de Ejemplo: API-Football

```python
# En src/api_client.py (ya existe)
async def get_fixture_odds(self, fixture_id: int) -> APIResponse:
    """Get odds for a specific fixture."""
    endpoint = f"/odds"
    params = {
        "fixture": fixture_id,
        "bookmaker": 2,  # Bet365
        "bet": 5  # Goals Over/Under
    }
    return await self._make_request(endpoint, params)

# Nuevo adaptador
class APIFootballOddsAdapter:
    """Adaptar cuotas de API-Football a formato The Odds API."""
    
    def extract_over_under_25(self, api_response):
        """Extraer cuotas Over/Under 2.5."""
        for bookmaker in api_response.get('response', []):
            for bet in bookmaker.get('bets', []):
                if bet.get('name') == 'Goals Over/Under':
                    for value in bet.get('values', []):
                        if value.get('value') == '2.5':
                            return {
                                'odds_over_25': float(value.get('odd')),
                                'odds_under_25': float(value.get('odd')),  # Calcular
                                'bookmaker': bookmaker.get('name')
                            }
        return None
```

---

## 🤔 ¿Qué Prefieres?

1. **Esperar** a que The Odds API tenga las cuotas (12-24h)
2. **Implementar API-Football** (10-15 min, ya tienes el código)
3. **Scraping Oddsportal** (30-60 min, más trabajo)
4. **Estrategia híbrida** (mejor a largo plazo, 1-2 horas)

---

## 📊 Comparación Rápida

| Fuente | Tiempo | Costo | Cobertura | Mantenimiento |
|--------|--------|-------|-----------|---------------|
| The Odds API | ✅ Ya hecho | Gratis | Media | Bajo |
| API-Football | 15 min | Gratis | Alta | Bajo |
| Oddsportal | 1 hora | Gratis | Muy Alta | Medio |
| Betfair | 3 horas | Gratis* | Muy Alta | Medio |
| Híbrido | 2 horas | Gratis | Máxima | Medio |

*Requiere cuenta

---

## 💬 Recomendación Final

Para **HOY/MAÑANA:**
- Implementar API-Football (15 minutos)
- Tendrás cuotas para Champions League

Para **LARGO PLAZO:**
- Estrategia híbrida con 2-3 fuentes
- Máxima cobertura y redundancia

¿Quieres que implemente API-Football ahora? Es rápido y ya tienes el 80% del código.
