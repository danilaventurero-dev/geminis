# Requirements Document

## Introduction

El motor de cálculo de Expected Goals (xG) es un sistema que estima el número esperado de goles que anotarán los equipos local y visitante en partidos futuros. Utiliza estadísticas históricas de rendimiento de equipos y ligas para calcular predicciones basadas en métricas ofensivas, defensivas y ventaja de local. Este motor alimentará el sistema de simulación de partidos (paso 3 del roadmap).

## Glossary

- **Expected_Goals_Engine**: Sistema que calcula goles esperados para partidos futuros
- **Team_Statistics_Service**: Componente que calcula estadísticas agregadas de un equipo
- **League_Statistics_Service**: Componente que calcula estadísticas agregadas de una liga
- **Rating_Calculator**: Componente que convierte estadísticas en ratings comparables
- **Match_Database**: Base de datos con información histórica de partidos (del paso 1)
- **Reference_Date**: Fecha límite para considerar datos históricos (simula conocimiento disponible en ese momento)
- **Finished_Match**: Partido con status='finished' en la base de datos
- **Home_Advantage_Factor**: Multiplicador que representa la ventaja del equipo local (1.10)
- **Attack_Rating**: Métrica normalizada de capacidad ofensiva de un equipo
- **Defense_Rating**: Métrica normalizada de capacidad defensiva de un equipo
- **Season_Statistics**: Estadísticas calculadas sobre todos los partidos de la temporada
- **Recent_Form_Statistics**: Estadísticas calculadas sobre los últimos 5 partidos
- **xG**: Expected Goals - métrica avanzada de calidad de ocasiones de gol
- **xGA**: Expected Goals Against - xG concedidos por un equipo

## Requirements

### Requirement 1: Calculate Team Season Statistics

**User Story:** Como analista de datos, quiero calcular estadísticas de temporada de un equipo, para poder evaluar su rendimiento histórico en contextos de local y visitante.

#### Acceptance Criteria

1. WHEN Team_Statistics_Service receives a team_name, league_id, and reference_date, THE Team_Statistics_Service SHALL retrieve all Finished_Matches for that team in that league where match date is before reference_date
2. THE Team_Statistics_Service SHALL calculate separate statistics for home matches and away matches
3. FOR home matches, THE Team_Statistics_Service SHALL calculate avg_home_goals_scored, avg_home_goals_conceded, avg_home_xg, and avg_home_xga
4. FOR away matches, THE Team_Statistics_Service SHALL calculate avg_away_goals_scored, avg_away_goals_conceded, avg_away_xg, and avg_away_xga
5. WHEN a team has zero Finished_Matches before reference_date, THE Team_Statistics_Service SHALL return null values for all statistics
6. THE Team_Statistics_Service SHALL exclude matches with status other than 'finished' from all calculations

### Requirement 2: Calculate Team Recent Form Statistics

**User Story:** Como analista de datos, quiero calcular estadísticas de forma reciente de un equipo, para poder ponderar el rendimiento actual más que el histórico.

#### Acceptance Criteria

1. WHEN Team_Statistics_Service calculates recent form, THE Team_Statistics_Service SHALL retrieve the last 5 Finished_Matches for the team before reference_date
2. THE Team_Statistics_Service SHALL calculate last5_goals_scored, last5_goals_conceded, last5_xg, and last5_xga across those 5 matches regardless of home/away context
3. WHEN a team has fewer than 5 Finished_Matches, THE Team_Statistics_Service SHALL calculate statistics using all available matches
4. THE Team_Statistics_Service SHALL order matches by date in descending order to identify the most recent 5 matches

### Requirement 3: Calculate League Average Statistics

**User Story:** Como analista de datos, quiero calcular promedios de liga, para poder normalizar el rendimiento de equipos según el contexto competitivo.

#### Acceptance Criteria

1. WHEN League_Statistics_Service receives a league_id and season, THE League_Statistics_Service SHALL retrieve all Finished_Matches for that league in that season
2. THE League_Statistics_Service SHALL calculate league_avg_home_goals as the average of home_goals across all matches
3. THE League_Statistics_Service SHALL calculate league_avg_away_goals as the average of away_goals across all matches
4. THE League_Statistics_Service SHALL calculate league_avg_home_xg as the average of home_xg across all matches
5. THE League_Statistics_Service SHALL calculate league_avg_away_xg as the average of away_xg across all matches
6. WHEN a league has zero Finished_Matches, THE League_Statistics_Service SHALL return null values for all averages

### Requirement 4: Calculate Attack Ratings

**User Story:** Como analista de datos, quiero calcular ratings de ataque ponderados, para poder comparar la capacidad ofensiva de diferentes equipos.

#### Acceptance Criteria

1. WHEN Rating_Calculator receives team statistics, THE Rating_Calculator SHALL calculate weighted_season_attack as (0.7 * avg_xg_for + 0.3 * avg_goals_for) divided by league_avg_xg
2. THE Rating_Calculator SHALL calculate weighted_recent_attack as (0.7 * last5_xg + 0.3 * last5_goals_scored) divided by league_avg_xg
3. THE Rating_Calculator SHALL calculate final Attack_Rating as (0.6 * weighted_season_attack + 0.4 * weighted_recent_attack)
4. WHEN calculating home team Attack_Rating, THE Rating_Calculator SHALL use avg_home_xg and avg_home_goals_scored for season statistics
5. WHEN calculating away team Attack_Rating, THE Rating_Calculator SHALL use avg_away_xg and avg_away_goals_scored for season statistics
6. WHEN any input statistic is null, THE Rating_Calculator SHALL return null for Attack_Rating

### Requirement 5: Calculate Defense Ratings

**User Story:** Como analista de datos, quiero calcular ratings de defensa ponderados, para poder comparar la capacidad defensiva de diferentes equipos.

#### Acceptance Criteria

1. WHEN Rating_Calculator receives team statistics, THE Rating_Calculator SHALL calculate weighted_season_defense as (0.7 * avg_xga + 0.3 * avg_goals_conceded) divided by league_avg_xga
2. THE Rating_Calculator SHALL calculate weighted_recent_defense as (0.7 * last5_xga + 0.3 * last5_goals_conceded) divided by league_avg_xga
3. THE Rating_Calculator SHALL calculate final Defense_Rating as (0.6 * weighted_season_defense + 0.4 * weighted_recent_defense)
4. WHEN calculating home team Defense_Rating, THE Rating_Calculator SHALL use avg_home_xga and avg_home_goals_conceded for season statistics
5. WHEN calculating away team Defense_Rating, THE Rating_Calculator SHALL use avg_away_xga and avg_away_goals_conceded for season statistics
6. WHEN any input statistic is null, THE Rating_Calculator SHALL return null for Defense_Rating

### Requirement 6: Calculate Expected Goals for Match

**User Story:** Como analista de predicciones, quiero calcular goles esperados para un partido futuro, para poder alimentar el sistema de simulación con estimaciones realistas.

#### Acceptance Criteria

1. WHEN Expected_Goals_Engine receives a match with home_team, away_team, league_id, and reference_date, THE Expected_Goals_Engine SHALL calculate expected_home_goals as (league_avg_home_goals * home_Attack_Rating * away_Defense_Rating * Home_Advantage_Factor)
2. THE Expected_Goals_Engine SHALL calculate expected_away_goals as (league_avg_away_goals * away_Attack_Rating * home_Defense_Rating)
3. THE Expected_Goals_Engine SHALL use Home_Advantage_Factor value of 1.10 for all calculations
4. THE Expected_Goals_Engine SHALL return both expected_home_goals and expected_away_goals for the match
5. WHEN any required rating or league average is null, THE Expected_Goals_Engine SHALL return null for both expected goals values
6. THE Expected_Goals_Engine SHALL output expected_home_goals in the range 0.4 to 2.8 for 95% of matches
7. THE Expected_Goals_Engine SHALL output expected_away_goals in the range 0.3 to 2.3 for 95% of matches

### Requirement 7: Performance Requirements

**User Story:** Como operador del sistema, quiero que el cálculo de expected goals sea rápido, para poder procesar múltiples partidos en tiempo real.

#### Acceptance Criteria

1. WHEN Expected_Goals_Engine calculates expected goals for a single match, THE Expected_Goals_Engine SHALL complete the calculation within 50 milliseconds
2. WHEN Expected_Goals_Engine processes 100 matches simultaneously, THE Expected_Goals_Engine SHALL complete all calculations within 5 seconds
3. THE Expected_Goals_Engine SHALL support concurrent calculation of multiple matches without performance degradation

### Requirement 8: Reproducibility Requirements

**User Story:** Como analista de backtesting, quiero recalcular expected goals para fechas históricas, para poder validar la precisión del modelo con datos pasados.

#### Acceptance Criteria

1. WHEN Expected_Goals_Engine receives a reference_date in the past, THE Expected_Goals_Engine SHALL use only data from Finished_Matches with dates before that reference_date
2. FOR ALL reference dates, recalculating expected goals for the same match SHALL produce identical results
3. THE Expected_Goals_Engine SHALL support reference_date values from any date where Match_Database contains data
4. THE Expected_Goals_Engine SHALL maintain calculation consistency across different execution times for the same reference_date

### Requirement 9: Data Validation Requirements

**User Story:** Como desarrollador del sistema, quiero validar datos de entrada, para poder detectar problemas de calidad de datos antes de realizar cálculos.

#### Acceptance Criteria

1. WHEN Expected_Goals_Engine receives a match with missing home_team or away_team, THE Expected_Goals_Engine SHALL return an error indicating missing team information
2. WHEN Expected_Goals_Engine receives a match with missing league_id, THE Expected_Goals_Engine SHALL return an error indicating missing league information
3. WHEN Expected_Goals_Engine receives a match with invalid reference_date, THE Expected_Goals_Engine SHALL return an error indicating invalid date format
4. WHEN Team_Statistics_Service encounters matches with null xG values, THE Team_Statistics_Service SHALL exclude those matches from xG calculations but include them in goals calculations
5. WHEN League_Statistics_Service encounters matches with null xG values, THE League_Statistics_Service SHALL exclude those matches from xG averages but include them in goals averages

### Requirement 10: Output Format Requirements

**User Story:** Como desarrollador del sistema de simulación, quiero recibir expected goals en un formato estructurado, para poder integrarlos fácilmente en el siguiente paso del pipeline.

#### Acceptance Criteria

1. THE Expected_Goals_Engine SHALL return results containing match_id, expected_home_goals, and expected_away_goals
2. THE Expected_Goals_Engine SHALL format expected_home_goals and expected_away_goals as decimal numbers with precision of 2 decimal places
3. WHEN calculation fails for a match, THE Expected_Goals_Engine SHALL return the match_id with null values for expected goals and an error message
4. THE Expected_Goals_Engine SHALL return results in a format compatible with JSON serialization
