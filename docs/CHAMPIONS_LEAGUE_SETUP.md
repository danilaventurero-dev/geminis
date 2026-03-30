# Champions League - Guía de Configuración

## 🎯 Problema

Champions League es diferente a La Liga porque:

1. **No es una liga regular** - Es una competición de copa con fase de grupos y eliminatorias
2. **Equipos de diferentes ligas** - Real Madrid vs Bayern Munich (diferentes contextos)
3. **Menos partidos por equipo** - Solo 6-13 partidos por temporada vs 38 en liga
4. **Formato cambiante** - Desde 2024-2025 hay nuevo formato con 8 jornadas en fase de liga

## 🔍 Análisis del Sistema Actual

### ¿Qué necesita el modelo?

El modelo calcula xG basándose en:

```python
# 1. Estadísticas de temporada (TeamStatisticsService)
- avg_home_goals_scored/conceded (de partidos en casa)
- avg_away_goals_scored/conceded (de partidos fuera)
- Filtrado por: league_id + reference_date

# 2. Forma reciente (últimos 5 partidos)
- last5_goals_scored/conceded
- Filtrado por: league_id + reference_date

# 3. Promedios de liga (LeagueStatisticsService)
- league_avg_home_goals
- league_avg_away_goals
- Filtrado por: league_id + season
```

### ⚠️ Limitaciones para Champions

1. **Pocos datos históricos**
   - Solo 6-8 partidos por equipo en fase de grupos
   - Insuficiente para estadísticas confiables

2. **Contexto diferente**
   - Real Madrid juega diferente en Champions que en La Liga
   - Pero no tenemos suficientes partidos de Champions para medir esto

3. **Equipos de diferentes ligas**
   - Bayern Munich tiene estadísticas de Bundesliga
   - Real Madrid tiene estadísticas de La Liga
   - ¿Cómo comparar?

## 💡 Soluciones Propuestas

### Opción 1: Usar Estadísticas de Liga Doméstica (RECOMENDADO)

**Concepto:** Usar las estadísticas de La Liga para predecir partidos de Champions

**Ventajas:**
- ✅ Muestra grande (27 jornadas = ~270 partidos)
- ✅ Modelo ya validado (ROI +18%)
- ✅ No requiere cambios en el código
- ✅ Funciona inmediatamente

**Desventajas:**
- ⚠️ Asume que rendimiento en liga = rendimiento en Champions
- ⚠️ No captura "mentalidad Champions" (equipos que juegan diferente)

**Implementación:**
```python
# Para Real Madrid vs Bayern Munich en Champions:
# 1. Usar estadísticas de Real Madrid en La Liga
# 2. Usar estadísticas de Bayern Munich en Bundesliga
# 3. Ajustar por promedios de liga (La Liga vs Bundesliga)
```

**Ajuste por nivel de liga:**
```python
# Coeficiente UEFA como proxy de nivel
LEAGUE_STRENGTH = {
    'La Liga': 1.00,      # Referencia
    'Premier League': 1.05,  # Ligeramente más fuerte
    'Bundesliga': 0.95,
    'Serie A': 0.95,
    'Ligue 1': 0.90
}

# Ajustar xG del equipo visitante
adjusted_xg = base_xg * (opponent_league_strength / home_league_strength)
```

---

### Opción 2: Modelo Híbrido (MEDIO PLAZO)

**Concepto:** Combinar estadísticas de liga doméstica + partidos de Champions

**Ventajas:**
- ✅ Captura diferencias entre liga y Champions
- ✅ Usa toda la información disponible

**Desventajas:**
- ⚠️ Requiere modificar TeamStatisticsService
- ⚠️ Necesita al menos 3-4 partidos de Champions para ser útil

**Implementación:**
```python
# Ponderación: 70% liga doméstica + 30% Champions
team_stats = (0.7 * domestic_stats) + (0.3 * champions_stats)
```

---

### Opción 3: Modelo Separado para Champions (LARGO PLAZO)

**Concepto:** Entrenar modelo específico para Champions con múltiples temporadas

**Ventajas:**
- ✅ Modelo especializado
- ✅ Captura dinámicas únicas de Champions

**Desventajas:**
- ❌ Requiere 2-3 temporadas de datos (500+ partidos)
- ❌ Mucho trabajo de desarrollo
- ❌ No disponible para mañana

---

## 🚀 Plan de Acción INMEDIATO

### Para el partido de mañana:

**Paso 1: Sincronizar datos de Champions League**

```bash
# Agregar Champions a football_data_client.py
COMPETITION_IDS = {
    "la_liga": 2014,
    "champions_league": 2001,  # UEFA Champions League
    "premier_league": 2021,
    # ...
}
```

**Paso 2: Crear script de sincronización**

```bash
py scripts/sync_champions_league.py
```

**Paso 3: Usar estadísticas de liga doméstica**

El sistema ya funciona automáticamente:
- Real Madrid → usa stats de La Liga
- Bayern Munich → necesitamos sincronizar Bundesliga

---

## 📋 Implementación Detallada

### 1. Actualizar football_data_client.py

```python
COMPETITION_IDS = {
    "la_liga": 2014,
    "premier_league": 2021,
    "bundesliga": 2002,
    "serie_a": 2019,
    "ligue_1": 2015,
    "champions_league": 2001,  # ← AGREGAR
}
```

### 2. Crear script sync_champions_league.py

```python
"""
Sincronizar Champions League 2025-2026.

Este script sincroniza partidos de Champions pero usa estadísticas
de las ligas domésticas para las predicciones.
"""

async def main():
    # 1. Sincronizar Champions League
    fd_client = FootballDataClient(API_KEY)
    
    # 2. Obtener partidos de Champions
    matches = await fd_client.get_competition_matches(
        competition="champions_league",
        season=2025,
        status=None  # Todos los partidos
    )
    
    # 3. Guardar en BD con league_id de Champions
    # ...
    
    # 4. Para predicciones, el sistema buscará automáticamente
    #    estadísticas de cada equipo en su liga doméstica
```

### 3. Modificar TeamStatisticsService (OPCIONAL)

Para buscar estadísticas en liga doméstica cuando no hay datos en Champions:

```python
async def get_season_statistics(
    self,
    team_name: str,
    league_id: UUID,
    reference_date: datetime,
    fallback_to_domestic: bool = True  # ← NUEVO
) -> TeamSeasonStatistics:
    
    # Intentar obtener stats de la liga especificada
    stats = await self._get_stats_from_league(team_name, league_id, reference_date)
    
    # Si no hay datos y fallback está activado
    if stats.home_matches_count == 0 and fallback_to_domestic:
        # Buscar liga doméstica del equipo
        domestic_league_id = await self._find_domestic_league(team_name, reference_date)
        if domestic_league_id:
            stats = await self._get_stats_from_league(
                team_name, 
                domestic_league_id, 
                reference_date
            )
    
    return stats
```

---

## 🎯 Estrategia Recomendada

### Para MAÑANA (Champions League):

1. **Sincronizar Champions League** (10 min)
   - Agregar competition_id 2001
   - Ejecutar sync script

2. **Sincronizar ligas domésticas necesarias** (30 min)
   - Bundesliga (para equipos alemanes)
   - Premier League (para equipos ingleses)
   - Serie A (para equipos italianos)

3. **Usar modelo actual SIN modificaciones**
   - El sistema buscará stats en liga doméstica
   - Si no encuentra, devolverá "insufficient data"

4. **Validar con 1-2 partidos**
   - Ver si las predicciones tienen sentido
   - Comparar con cuotas del mercado

### Para PRÓXIMAS SEMANAS:

1. **Recopilar datos de Champions** (pasivo)
   - Sincronizar resultados después de cada jornada
   - Acumular histórico

2. **Implementar ajuste por nivel de liga** (2-3 horas)
   - Coeficientes UEFA
   - Ajustar xG según fuerza de liga

3. **Validar con backtest** (cuando tengamos 3-4 jornadas)
   - Ver si el modelo funciona en Champions
   - Ajustar si es necesario

---

## 📊 Datos Necesarios

### Ligas a Sincronizar (para Champions):

```python
LEAGUES_TO_SYNC = {
    'la_liga': 2014,        # España (Real Madrid, Barcelona, Atlético)
    'premier_league': 2021, # Inglaterra (Man City, Liverpool, Arsenal)
    'bundesliga': 2002,     # Alemania (Bayern, Dortmund, Leipzig)
    'serie_a': 2019,        # Italia (Inter, Milan, Juventus)
    'ligue_1': 2015,        # Francia (PSG, Monaco)
}
```

### Temporada 2025-2026:

- **Fase de Liga:** 8 jornadas (septiembre 2025 - enero 2026)
- **Eliminatorias:** Febrero - Mayo 2026
- **Final:** Mayo 2026

---

## ⚠️ Consideraciones Importantes

### 1. Calidad de Predicciones

**Champions League tendrá MENOS precisión que La Liga porque:**
- Menos datos históricos
- Contexto diferente (equipos juegan diferente)
- Equipos de diferentes ligas (difícil comparar)

**Expectativa realista:**
- Accuracy La Liga: 60% → Champions: 50-55%
- ROI La Liga: +18% → Champions: +5-10% (si hay edge)

### 2. Value Bets

**Champions League puede tener MÁS value porque:**
- Mercado menos eficiente
- Bookmakers tienen más incertidumbre
- Cuotas más volátiles

**Pero también más riesgo:**
- Resultados más impredecibles
- Menos datos para validar modelo

### 3. Gestión de Bankroll

**Recomendación para Champions:**
- Stakes más conservadores (50% de lo normal)
- Edge mínimo más alto (8% en vez de 5%)
- Confianza mínima más alta (15% en vez de 10%)

---

## 🔧 Código de Ejemplo

### Script completo: sync_champions_league.py

```python
"""
Sincronizar Champions League 2025-2026.
"""

import asyncio
from src.football_data_client import FootballDataClient
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.db_models import LeagueORM, MatchORM
from sqlalchemy import select
from uuid import uuid4
from datetime import datetime

FOOTBALL_DATA_API_KEY = "def2cb66b5c74dc5be24e85dcf4d0fe4"
SEASON = 2025

async def main():
    print("\n" + "="*80)
    print(f"SINCRONIZACIÓN - UEFA CHAMPIONS LEAGUE {SEASON}-{SEASON+1}")
    print("="*80 + "\n")
    
    fd_client = FootballDataClient(FOOTBALL_DATA_API_KEY)
    
    config = ConfigurationManager.load()
    db_manager = DatabaseManager(config.config.database)
    await db_manager.initialize()
    
    try:
        # Buscar o crear liga Champions
        async with db_manager._get_session() as session:
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == 2001,
                LeagueORM.season == SEASON
            )
            result = await session.execute(stmt)
            league = result.scalar_one_or_none()
            
            if not league:
                league = LeagueORM(
                    id=uuid4(),
                    external_id=2001,
                    name="UEFA Champions League",
                    country="Europe",
                    season=SEASON,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(league)
                await session.commit()
                print("✓ Liga Champions creada en BD\n")
            
            league_id = league.id
        
        # Obtener partidos
        print("Obteniendo partidos de Champions League...")
        matches = await fd_client.get_competition_matches(
            competition="champions_league",
            season=SEASON,
            status=None
        )
        
        print(f"✓ {len(matches)} partidos encontrados\n")
        
        # Guardar en BD
        total_new = 0
        total_updated = 0
        
        async with db_manager._get_session() as session:
            for fd_match in matches:
                match_id = fd_match.get('id')
                
                stmt = select(MatchORM).where(MatchORM.external_id == match_id)
                result = await session.execute(stmt)
                existing = result.scalar_one_or_none()
                
                status_map = {'FINISHED': 'FT', 'SCHEDULED': 'NS', 'TIMED': 'NS'}
                status = status_map.get(fd_match.get('status'), 'NS')
                
                home_team = fd_match.get('homeTeam', {}).get('name', 'Unknown')
                away_team = fd_match.get('awayTeam', {}).get('name', 'Unknown')
                
                score = fd_match.get('score', {})
                full_time = score.get('fullTime', {})
                home_goals = full_time.get('home')
                away_goals = full_time.get('away')
                
                fecha = datetime.fromisoformat(fd_match.get('utcDate').replace('Z', '+00:00'))
                matchday = fd_match.get('matchday')
                
                if existing:
                    existing.home_goals = home_goals
                    existing.away_goals = away_goals
                    existing.status = status
                    existing.fecha = fecha
                    existing.updated_at = datetime.utcnow()
                    total_updated += 1
                else:
                    match_orm = MatchORM(
                        id=uuid4(),
                        external_id=match_id,
                        league_id=league_id,
                        league_name="UEFA Champions League",
                        fecha=fecha,
                        home_team=home_team,
                        away_team=away_team,
                        status=status,
                        round=matchday,
                        home_goals=home_goals,
                        away_goals=away_goals,
                        home_xg=None,
                        away_xg=None,
                        odds_over_25=None,
                        odds_under_25=None,
                        odds_timestamp=None,
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow()
                    )
                    session.add(match_orm)
                    total_new += 1
            
            await session.commit()
        
        print("="*80)
        print(f"✓ Completado: {total_new} nuevos | {total_updated} actualizados")
        print("="*80 + "\n")
        
        print("⚠️  IMPORTANTE:")
        print("   Para predicciones, el sistema usará estadísticas de ligas domésticas")
        print("   Asegúrate de tener sincronizadas:")
        print("   - La Liga (para equipos españoles)")
        print("   - Premier League (para equipos ingleses)")
        print("   - Bundesliga (para equipos alemanes)")
        print("   - Serie A (para equipos italianos)")
        print("   - Ligue 1 (para equipos franceses)\n")
        
    finally:
        await fd_client.close()
        await db_manager.close()

if __name__ == '__main__':
    asyncio.run(main())
```

---

## 📝 Resumen

### ✅ Solución Inmediata (para mañana):

1. Sincronizar Champions League
2. Sincronizar ligas domésticas principales
3. Usar modelo actual sin cambios
4. Predicciones basadas en stats de liga doméstica

### 🔄 Mejoras Futuras:

1. Ajuste por nivel de liga (coeficientes UEFA)
2. Modelo híbrido (liga + Champions)
3. Backtest cuando tengamos más datos

### ⚠️ Expectativas:

- Menos precisión que La Liga
- Posiblemente más value (mercado menos eficiente)
- Stakes más conservadores recomendados

---

**¿Listo para implementar?** 🚀
