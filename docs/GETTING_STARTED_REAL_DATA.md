# Guía Completa: Ejecutar el Sistema con Datos Reales

Esta guía te llevará paso a paso desde cero hasta tener simulaciones de partidos reales funcionando.

## Prerequisitos

1. **Base de datos PostgreSQL** configurada y corriendo
2. **API Key de API-Football** (https://www.api-football.com/)
3. **Python 3.9+** instalado
4. **Dependencias instaladas**: `pip install -r requirements.txt`

## Paso 0: Configuración Inicial

### 0.1 Configurar la Base de Datos

Edita `.env` con tus credenciales:

```bash
# Database
DB_HOST=localhost
DB_PORT=5432
DB_NAME=sports_betting
DB_USER=tu_usuario
DB_PASSWORD=tu_password

# API-Football
API_KEY=tu_api_key_aqui
API_URL=https://v3.football.api-sports.io

# Logging
LOG_LEVEL=INFO
```

### 0.2 Crear las Tablas

```bash
# Crear todas las tablas (leagues, matches, match_simulations)
python scripts/create_simulation_tables.py
```

**Output esperado:**
```
✓ Database tables created successfully
```

### 0.3 Agregar Columna Round (si ya tenías datos)

```bash
# Solo si ya tenías la base de datos antes
python scripts/add_round_column.py
```

## Paso 1: Sincronizar Ligas desde la API

### 1.1 Sincronizar Todas las Ligas de un País

```bash
# Ejemplo: Sincronizar ligas de España
python main.py sync-leagues --country Spain
```

**Output esperado:**
```
✓ Synchronized 3 leagues
```

### 1.2 Ver las Ligas Disponibles

```bash
python main.py list-leagues --country Spain
```

**Output esperado:**
```
=== Leagues in Database (3 total) ===

Spain:
  • La Liga (Season 2024)
    ID: 550e8400-e29b-41d4-a716-446655440000
    External ID: 140

  • Segunda Division (Season 2024)
    ID: 6ba7b810-9dad-11d1-80b4-00c04fd430c8
    External ID: 141

  • Copa Del Rey (Season 2024)
    ID: 7c9e6679-7425-40de-944b-e07fc1f90ae7
    External ID: 143
```

**📝 Nota:** Copia el **ID** de la liga que quieres usar (el UUID largo).

### 1.3 Sincronizar Otras Ligas (Opcional)

```bash
# Premier League (Inglaterra)
python main.py sync-leagues --country England

# Bundesliga (Alemania)
python main.py sync-leagues --country Germany

# Serie A (Italia)
python main.py sync-leagues --country Italy

# Ligue 1 (Francia)
python main.py sync-leagues --country France
```

## Paso 2: Sincronizar Partidos de una Liga

### 2.1 Sincronizar Todos los Partidos de la Temporada

```bash
# Usar el External ID de la liga (no el UUID)
# Para La Liga: external_id = 140
python main.py sync-matches --league-id 140 --season 2024
```

**Output esperado:**
```
✓ Synchronized 380 matches
```

**⚠️ Importante:** 
- Usa el `external_id` (140) NO el UUID
- Esto puede tomar varios minutos dependiendo de la cantidad de partidos
- La API tiene rate limits, el sistema los respeta automáticamente

### 2.2 Sincronización Incremental (Actualizar Solo Nuevos)

```bash
# Solo sincronizar partidos desde una fecha específica
python main.py sync-matches --league-id 140 --season 2024 --from-date 2024-03-01
```

## Paso 3: Ver los Partidos Sincronizados

### 3.1 Ver Todos los Partidos

```bash
# Reemplaza con tu UUID de liga
python main.py list-matches --league-id 550e8400-e29b-41d4-a716-446655440000 --limit 50
```

### 3.2 Ver Solo Partidos Futuros (Not Started)

```bash
python main.py list-matches --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS
```

**Output esperado:**
```
=== Matches for La Liga (Spain) ===
Status: NS
Showing 10 matches

[R25] 2024-03-15 20:00 | NS   | Real Madrid vs Barcelona
      Match ID: 7c9e6679-7425-40de-944b-e07fc1f90ae7

[R25] 2024-03-15 18:00 | NS   | Atletico Madrid vs Sevilla
      Match ID: 8d0e7780-8536-51ef-a55c-f18gd2g01bf8

[R25] 2024-03-16 16:00 | NS   | Valencia vs Villarreal
      Match ID: 9e1f8901-9647-52fg-b66d-g29he3h12cg9
```

### 3.3 Ver Partidos de una Jornada Específica

```bash
python main.py list-matches --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --round 25
```

### 3.4 Ver Partidos de un Fin de Semana

```bash
python main.py list-matches --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --from-date 2024-03-15 --to-date 2024-03-17
```

## Paso 4: Sincronizar Cuotas (Odds)

### 4.1 Sincronizar Cuotas para Todos los Partidos NS

```bash
python main.py sync-odds
```

**Output esperado:**
```
✓ Synchronized odds for 45 matches
```

**📝 Nota:** Esto sincroniza cuotas Over/Under 2.5 para todos los partidos con status "NS" que no tienen cuotas.

### 4.2 Sincronizar Cuotas para Partidos Específicos

```bash
# Usar external_id de los partidos (separados por coma)
python main.py sync-odds --match-ids 867946,867947,867948
```

## Paso 5: Calcular Expected Goals (xG)

### 5.1 Calcular xG para Todos los Partidos NS de una Liga

```bash
python main.py batch-calculate-xg --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS
```

**Output esperado:**
```
=== Batch Expected Goals Calculation ===

League: 550e8400-e29b-41d4-a716-446655440000
Status: NS
Matches: 10
Reference Date: 2024-03-14 10:00:00

✓ Real Madrid vs Barcelona: 1.78 - 1.21
✓ Atletico Madrid vs Sevilla: 1.45 - 1.10
✓ Valencia vs Villarreal: 1.32 - 1.28
- Getafe vs Osasuna: Insufficient data
✓ Real Sociedad vs Athletic Bilbao: 1.56 - 1.15

✓ Successfully calculated 9/10 matches
```

**📝 Notas:**
- Usa estadísticas REALES de partidos pasados
- Necesita al menos 5 partidos históricos por equipo
- Si un equipo es nuevo, puede no tener suficientes datos

### 5.2 Calcular xG para una Jornada Específica

```bash
python main.py batch-calculate-xg --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --round 25
```

## Paso 6: Simular Partidos

### 6.1 Simular Todos los Partidos NS de una Liga

```bash
python main.py batch-simulate --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS
```

**Output esperado:**
```
=== Batch Match Simulation ===

League: 550e8400-e29b-41d4-a716-446655440000
Status: NS
Matches: 10
Reference Date: 2024-03-14 10:00:00

Step 1: Calculating expected goals...
Step 2: Simulating matches...

Results:
--------------------------------------------------------------------------------
✓ [R25] Real Madrid vs Barcelona
  xG: 1.78 - 1.21
  1X2: 45.2% / 26.5% / 28.3%
  O/U 2.5: 58.7% / 41.3%
  BTTS: 52.3%

✓ [R25] Atletico Madrid vs Sevilla
  xG: 1.45 - 1.10
  1X2: 42.1% / 28.9% / 29.0%
  O/U 2.5: 48.2% / 51.8%
  BTTS: 45.6%

✓ [R25] Valencia vs Villarreal
  xG: 1.32 - 1.28
  1X2: 35.8% / 29.4% / 34.8%
  O/U 2.5: 52.1% / 47.9%
  BTTS: 48.9%

--------------------------------------------------------------------------------

✓ Successfully simulated 9/10 matches
```

### 6.2 Simular Solo una Jornada

```bash
python main.py batch-simulate --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --round 25
```

### 6.3 Simular Partidos de un Fin de Semana

```bash
python main.py batch-simulate --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --from-date 2024-03-15 --to-date 2024-03-17
```

### 6.4 Simular un Partido Individual (Prueba)

```bash
# Simular con xG específicos (para probar)
python main.py simulate-match --home-xg 1.78 --away-xg 1.21
```

**Output esperado:**
```
=== Match Simulation Results ===

Expected Goals: Home 1.78 - Away 1.21

Market Probabilities:
  1X2:         Home 45.23% | Draw 26.45% | Away 28.32%
  Over/Under:  Over 2.5: 58.67% | Under 2.5: 41.33%
  BTTS:        Yes 52.34% | No 47.66%

Most Likely Scores:
  1. 1-1 (14.23%)
  2. 2-1 (12.45%)
  3. 1-0 (11.67%)
  4. 2-0 (9.34%)
  5. 0-1 (8.92%)
```

## Paso 7: Verificar Resultados en la Base de Datos

### 7.1 Consultar Simulaciones Guardadas

```sql
-- Ver las últimas 10 simulaciones
SELECT 
    m.home_team,
    m.away_team,
    m.round,
    ms.expected_home_goals,
    ms.expected_away_goals,
    ms.prob_home_win,
    ms.prob_over_25,
    ms.simulation_timestamp
FROM match_simulations ms
JOIN matches m ON ms.match_id = m.id
ORDER BY ms.simulation_timestamp DESC
LIMIT 10;
```

### 7.2 Comparar con Cuotas del Mercado

```sql
-- Ver simulaciones vs cuotas reales
SELECT 
    m.home_team,
    m.away_team,
    ms.prob_over_25 as calc_prob_over,
    m.odds_over_25 as market_odds_over,
    (1.0 / ms.prob_over_25) as implied_odds,
    CASE 
        WHEN m.odds_over_25 > (1.0 / ms.prob_over_25) THEN 'VALUE BET'
        ELSE 'NO VALUE'
    END as value_status
FROM match_simulations ms
JOIN matches m ON ms.match_id = m.id
WHERE m.status = 'NS'
ORDER BY m.fecha;
```

## Workflow Semanal Recomendado

### Lunes: Actualizar Datos
```bash
# Sincronizar nuevos partidos
python main.py sync-matches --league-id 140 --season 2024 --from-date 2024-03-10

# Ver qué jornada viene
python main.py list-matches --league-id <uuid> --status NS --limit 20
```

### Miércoles: Calcular y Simular
```bash
# Calcular xG
python main.py batch-calculate-xg --league-id <uuid> --status NS --round 25

# Simular partidos
python main.py batch-simulate --league-id <uuid> --status NS --round 25
```

### Viernes: Actualizar Cuotas
```bash
# Sincronizar cuotas más recientes
python main.py sync-odds
```

### Domingo: Después de los Partidos
```bash
# Sincronizar resultados
python main.py sync-matches --league-id 140 --season 2024 --from-date 2024-03-15
```

## Troubleshooting

### Error: "API credentials validation failed"
- Verifica que tu API key esté correcta en `.env`
- Verifica que tengas créditos disponibles en tu cuenta de API-Football

### Error: "No matches found"
- Asegúrate de haber sincronizado los partidos primero
- Verifica que el UUID de la liga sea correcto
- Usa `list-leagues` para ver las ligas disponibles

### Error: "Insufficient data" en xG
- El equipo necesita al menos 5 partidos históricos
- Sincroniza más partidos de la temporada
- Algunos equipos nuevos pueden no tener suficientes datos

### Warning: "Normalizing distribution"
- Esto es normal para valores altos de xG
- No afecta la precisión de los resultados

## Próximos Pasos

Una vez que tengas simulaciones funcionando:

1. **Step 4: Probability Calculator** (próximo a implementar)
   - Comparar probabilidades calculadas vs cuotas del mercado
   - Detectar value bets automáticamente
   - Calcular expected value

2. **Step 5: Value Detection**
   - Filtrar solo las mejores oportunidades
   - Aplicar criterios de selección

3. **Step 6: Stake Calculation**
   - Calcular cuánto apostar usando Kelly Criterion
   - Gestión de bankroll

4. **Step 7: Results Tracking**
   - Registrar apuestas realizadas
   - Calcular ROI
   - Análisis de performance

## Recursos Adicionales

- **Documentación API-Football**: https://www.api-football.com/documentation-v3
- **Documentación del Sistema**: `docs/SIMULATION_ENGINE.md`
- **Filtros Avanzados**: `docs/ROUND_AND_DATE_FILTERS.md`

## Soporte

Si encuentras problemas:
1. Revisa los logs en `logs/`
2. Verifica la configuración en `.env`
3. Consulta la documentación específica de cada componente
