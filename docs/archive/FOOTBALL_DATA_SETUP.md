# Configuración de Football-Data.org

## Paso 1: Obtener API Key Gratuita

1. Ve a: https://www.football-data.org/client/register
2. Regístrate con tu email
3. Recibirás tu API key por email
4. Límites gratuitos: 10 llamadas/minuto

## Paso 2: Configurar en el Sistema

Agrega tu API key al archivo `.env`:

```bash
# Football-Data.org API (para temporada actual)
FOOTBALL_DATA_API_KEY=tu_api_key_aqui
```

## Paso 3: Probar la Conexión

```bash
py -m src.football_data_client
```

## Paso 4: Sincronizar Datos de Temporada Actual

Una vez configurado, puedes usar el script de sincronización:

```bash
py scripts/sync_current_season.py
```

## Datos Disponibles

✅ Partidos de temporada actual (2024-2025)
✅ Resultados y marcadores
✅ Jornadas/Matchdays
✅ Tabla de posiciones
✅ Estadísticas básicas de equipos

⚠️ NO incluye:
- Expected Goals (xG) - Lo calculamos con nuestro motor
- Odds de apuestas - Opcional

## Competiciones Disponibles (Plan Gratuito)

- ✅ La Liga (España)
- ✅ Premier League (Inglaterra)
- ✅ Bundesliga (Alemania)
- ✅ Serie A (Italia)
- ✅ Ligue 1 (Francia)
- ✅ Champions League
- ✅ Copa del Mundo
- Y más...

## Notas Importantes

1. **Rate Limiting**: Máximo 10 llamadas por minuto
2. **Datos Históricos**: Usa API-Football para temporadas anteriores
3. **xG**: No disponible, pero nuestro sistema lo calcula basándose en datos históricos
