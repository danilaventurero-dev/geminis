# The Odds API - Setup Guide

## Paso 1: Obtener API Key (5 minutos)

### 1.1 Registro
1. Ir a https://the-odds-api.com/
2. Click en **"Get API Key"** (arriba derecha)
3. Crear cuenta:
   - Email
   - Contraseña
   - Aceptar términos
4. **Confirmar email** (revisar inbox/spam)

### 1.2 Obtener API Key
1. Login en https://the-odds-api.com/
2. Ir al **Dashboard**
3. Copiar tu **API Key** (formato: `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`)

### 1.3 Tier Gratuito
- ✅ **500 requests/mes**
- ✅ Cuotas en tiempo real
- ✅ Múltiples bookmakers
- ✅ Histórico de cuotas
- ✅ Over/Under 2.5 incluido

## Paso 2: Configurar en el Sistema

### 2.1 Guardar API Key
Crea un archivo `.env` en la raíz del proyecto (si no existe):

```bash
# .env
THE_ODDS_API_KEY=tu_api_key_aqui
```

### 2.2 Actualizar Configuration Manager
El sistema ya está preparado para usar la API key del `.env`.

## Paso 3: Probar la Integración

### 3.1 Test Básico
```bash
py src/the_odds_api_client.py
```

Esto te pedirá la API key y mostrará:
- Deportes disponibles
- Partidos próximos de La Liga
- Cuotas Over/Under 2.5
- Cuota de requests restantes

### 3.2 Detectar Value Bets en Vivo
```bash
py scripts/detect_value_bets_live.py
```

Esto:
1. Obtiene partidos próximos con cuotas
2. Calcula predicciones del modelo
3. Compara con cuotas del mercado
4. Identifica value bets
5. Recomienda stakes

## Paso 4: Uso en Producción

### 4.1 Workflow Recomendado

**Lunes - Viernes (días sin partidos):**
```bash
# No hacer requests - ahorrar cuota
```

**Viernes (antes de la jornada):**
```bash
# 1 request para ver partidos del fin de semana
py scripts/detect_value_bets_live.py
```

**Sábado/Domingo (día de partidos):**
```bash
# 1-2 requests para actualizar cuotas
py scripts/detect_value_bets_live.py
```

**Total por jornada: 2-3 requests**
**Total por mes: ~10-15 requests** (sobran 485 requests)

### 4.2 Optimización de Cuota

**Estrategia 1: Una liga**
- La Liga: 38 jornadas/temporada
- 2 requests/jornada = 76 requests/temporada
- ✅ Cabe en tier gratuito

**Estrategia 2: Múltiples ligas**
- La Liga + Premier League + Bundesliga
- 3 ligas × 2 requests/jornada × 38 jornadas = 228 requests/temporada
- ✅ Cabe en tier gratuito

**Estrategia 3: Todas las ligas top**
- 5 ligas × 2 requests/jornada × 38 jornadas = 380 requests/temporada
- ✅ Cabe en tier gratuito

## Paso 5: Monitoreo de Cuota

### 5.1 Ver Cuota Actual
Cada vez que ejecutas un script, verás:
```
CUOTA DE API
================================================================================
Requests usados en esta sesión: 1
Requests restantes este mes: 499
================================================================================
```

### 5.2 Dashboard Web
También puedes ver tu cuota en:
https://the-odds-api.com/account

## Paso 6: Upgrade (Opcional)

Si necesitas más requests:

### Starter Plan - $10/mes
- 5,000 requests/mes
- Suficiente para:
  - Múltiples ligas
  - Actualizaciones frecuentes
  - Tracking de CLV

### Pro Plan - $30/mes
- 25,000 requests/mes
- Suficiente para:
  - Todas las ligas principales
  - Múltiples mercados
  - Sistema automatizado

## Deportes Disponibles

### Fútbol
- `soccer_spain_la_liga` - La Liga
- `soccer_epl` - Premier League
- `soccer_germany_bundesliga` - Bundesliga
- `soccer_italy_serie_a` - Serie A
- `soccer_france_ligue_one` - Ligue 1
- `soccer_uefa_champs_league` - Champions League
- `soccer_uefa_europa_league` - Europa League

### Otros Deportes
- NBA, NFL, MLB, NHL
- Tennis, Cricket, Rugby
- MMA, Boxing
- Y más...

## Mercados Disponibles

- `h2h` - 1X2 (Home/Draw/Away)
- `totals` - Over/Under (incluye 2.5)
- `spreads` - Handicap
- `btts` - Both Teams To Score
- `outrights` - Ganador de liga/torneo

## Bookmakers Incluidos

### Europa
- Pinnacle (mejores cuotas, bajo margen)
- Bet365
- William Hill
- Unibet
- Betfair
- Betsson
- Bwin

### UK
- Ladbrokes
- Coral
- Paddy Power

### Otros
- DraftKings (US)
- FanDuel (US)
- TAB (Australia)

## Troubleshooting

### Error: "Invalid API key"
- ✗ API key incorrecta
- ✓ Verifica que copiaste la key completa
- ✓ No incluyas espacios al inicio/final

### Error: "Rate limit exceeded"
- ✗ Agotaste los 500 requests del mes
- ✓ Espera al próximo mes
- ✓ O upgrade a plan pago

### Error: "No events found"
- ✗ No hay partidos próximos
- ✓ La Liga juega principalmente Sábado/Domingo
- ✓ Verifica que es temporada activa (Agosto-Mayo)

### Partidos no coinciden con BD
- ✗ Nombres de equipos diferentes
- ✓ Revisa `TEAM_MAPPINGS` en `the_odds_api_client.py`
- ✓ Añade mappings si es necesario

## Mejores Prácticas

### ✅ Hacer
- Cachear resultados para evitar requests duplicados
- Usar bookmaker preferido (Pinnacle) para mejores cuotas
- Monitorear cuota mensual
- Guardar cuotas históricas en BD

### ❌ No Hacer
- Hacer requests innecesarios
- Hacer polling cada minuto
- Ignorar límites de cuota
- Compartir API key públicamente

## Recursos

- **Documentación**: https://the-odds-api.com/liveapi/guides/v4/
- **Dashboard**: https://the-odds-api.com/account
- **Pricing**: https://the-odds-api.com/pricing
- **Support**: support@the-odds-api.com

## Siguiente Paso

Una vez configurado, ejecuta:

```bash
py scripts/detect_value_bets_live.py
```

Y empieza a detectar value bets en tiempo real! 🎯
