# Requirements Document

## Introduction

El motor de simulación de partidos es un sistema que toma los goles esperados (expected_home_goals, expected_away_goals) calculados en el Paso 2 y genera una distribución completa de posibles resultados usando la distribución de Poisson. Este sistema representa el Paso 3 del roadmap de predicciones deportivas y produce probabilidades para todos los mercados de apuestas principales: resultado (1X2), over/under 2.5 goles, y ambos equipos marcan (BTTS).

## Glossary

- **Match_Simulation_Engine**: Sistema que genera distribuciones de probabilidad de resultados de partidos
- **Goal_Distribution_Service**: Componente que calcula distribuciones de Poisson para goles
- **Score_Matrix_Builder**: Componente que construye matriz de probabilidades de marcadores
- **Market_Probability_Aggregator**: Componente que agrega probabilidades por mercado de apuestas
- **Poisson_Distribution**: Distribución de probabilidad discreta para eventos raros (goles en fútbol)
- **Score_Matrix**: Matriz NxM con probabilidades de cada marcador posible (0-0, 1-0, 1-1, etc.)
- **Expected_Goals_Result**: Salida del Paso 2 conteniendo expected_home_goals y expected_away_goals
- **Simulation_Result**: Salida del sistema conteniendo todas las probabilidades de mercados
- **Probability_Normalization**: Proceso de ajustar probabilidades para que sumen exactamente 1.0
- **Goal_Truncation**: Límite superior de goles considerados en la simulación (inicialmente 6)
- **Market_1X2**: Mercado de apuestas de resultado (home win, draw, away win)
- **Market_Over_Under**: Mercado de apuestas de total de goles (over/under 2.5)
- **Market_BTTS**: Mercado de apuestas "both teams to score" (ambos equipos marcan)

## Requirements

### Requirement 1: Calculate Poisson Goal Distribution

**User Story:** Como analista de probabilidades, quiero calcular la distribución de Poisson para goles esperados, para poder estimar la probabilidad de cada cantidad de goles.

#### Acceptance Criteria

1. WHEN Goal_Distribution_Service receives an expected_goals value, THE Goal_Distribution_Service SHALL calculate Poisson probabilities for goals from 0 to 6
2. THE Goal_Distribution_Service SHALL use the formula P(k goals) = (λ^k * e^-λ) / k! where λ = expected_goals
3. THE Goal_Distribution_Service SHALL return an array of 7 probabilities corresponding to 0, 1, 2, 3, 4, 5, and 6 goals
4. WHEN the sum of probabilities is less than 0.999, THE Goal_Distribution_Service SHALL normalize the distribution so probabilities sum to 1.0
5. THE Goal_Distribution_Service SHALL format each probability to 6 decimal places
6. WHEN expected_goals is less than 0.1, THE Goal_Distribution_Service SHALL return an error indicating invalid input

### Requirement 2: Build Score Matrix

**User Story:** Como analista de probabilidades, quiero construir una matriz de probabilidades de marcadores, para poder calcular la probabilidad de cada resultado específico.

#### Acceptance Criteria

1. WHEN Score_Matrix_Builder receives home_goal_distribution and away_goal_distribution, THE Score_Matrix_Builder SHALL create a 7x7 matrix of scoreline probabilities
2. THE Score_Matrix_Builder SHALL calculate each cell probability as P(home_goals=i, away_goals=j) = P(home_goals=i) * P(away_goals=j)
3. THE Score_Matrix_Builder SHALL store probabilities with keys in format "H-A" (e.g., "0-0", "1-0", "2-1")
4. THE Score_Matrix_Builder SHALL include all 49 possible scorelines from "0-0" to "6-6"
5. WHEN summing all scoreline probabilities, THE Score_Matrix_Builder SHALL ensure the total is within 0.001 of 1.0
6. THE Score_Matrix_Builder SHALL format each scoreline probability to 6 decimal places

### Requirement 3: Calculate 1X2 Market Probabilities

**User Story:** Como analista de apuestas, quiero calcular probabilidades de resultado (1X2), para poder comparar con las cuotas del mercado.

#### Acceptance Criteria

1. WHEN Market_Probability_Aggregator receives a Score_Matrix, THE Market_Probability_Aggregator SHALL calculate prob_home_win by summing probabilities where home_goals > away_goals
2. THE Market_Probability_Aggregator SHALL calculate prob_draw by summing probabilities where home_goals = away_goals
3. THE Market_Probability_Aggregator SHALL calculate prob_away_win by summing probabilities where home_goals < away_goals
4. THE Market_Probability_Aggregator SHALL ensure prob_home_win + prob_draw + prob_away_win is within 0.001 of 1.0
5. THE Market_Probability_Aggregator SHALL format each probability to 4 decimal places
6. WHEN expected_home_goals > expected_away_goals, THE Market_Probability_Aggregator SHALL produce prob_home_win > prob_away_win

### Requirement 4: Calculate Over/Under 2.5 Market Probabilities

**User Story:** Como analista de apuestas, quiero calcular probabilidades de over/under 2.5 goles, para poder identificar value en este mercado.

#### Acceptance Criteria

1. WHEN Market_Probability_Aggregator receives a Score_Matrix, THE Market_Probability_Aggregator SHALL calculate prob_over_25 by summing probabilities where home_goals + away_goals > 2
2. THE Market_Probability_Aggregator SHALL calculate prob_under_25 by summing probabilities where home_goals + away_goals <= 2
3. THE Market_Probability_Aggregator SHALL ensure prob_over_25 + prob_under_25 is within 0.001 of 1.0
4. THE Market_Probability_Aggregator SHALL format each probability to 4 decimal places
5. WHEN expected_home_goals + expected_away_goals > 2.5, THE Market_Probability_Aggregator SHALL produce prob_over_25 > 0.5
6. WHEN expected_home_goals + expected_away_goals < 2.5, THE Market_Probability_Aggregator SHALL produce prob_under_25 > 0.5

### Requirement 5: Calculate BTTS Market Probabilities

**User Story:** Como analista de apuestas, quiero calcular probabilidades de ambos equipos marcan (BTTS), para poder evaluar este mercado popular.

#### Acceptance Criteria

1. WHEN Market_Probability_Aggregator receives a Score_Matrix, THE Market_Probability_Aggregator SHALL calculate prob_btts_yes by summing probabilities where home_goals > 0 AND away_goals > 0
2. THE Market_Probability_Aggregator SHALL calculate prob_btts_no by summing probabilities where home_goals = 0 OR away_goals = 0
3. THE Market_Probability_Aggregator SHALL ensure prob_btts_yes + prob_btts_no is within 0.001 of 1.0
4. THE Market_Probability_Aggregator SHALL format each probability to 4 decimal places
5. WHEN both expected_home_goals > 1.0 AND expected_away_goals > 1.0, THE Market_Probability_Aggregator SHALL produce prob_btts_yes > 0.5

### Requirement 6: Orchestrate Match Simulation

**User Story:** Como desarrollador del sistema, quiero orquestar el flujo completo de simulación, para poder generar todas las probabilidades de un partido en una sola operación.

#### Acceptance Criteria

1. WHEN Match_Simulation_Engine receives an Expected_Goals_Result, THE Match_Simulation_Engine SHALL validate that expected_home_goals and expected_away_goals are not null
2. THE Match_Simulation_Engine SHALL invoke Goal_Distribution_Service for both home and away expected goals
3. THE Match_Simulation_Engine SHALL invoke Score_Matrix_Builder with both goal distributions
4. THE Match_Simulation_Engine SHALL invoke Market_Probability_Aggregator to calculate all market probabilities
5. THE Match_Simulation_Engine SHALL return a Simulation_Result containing match_id, all market probabilities, and the score_matrix
6. WHEN expected_home_goals or expected_away_goals is null, THE Match_Simulation_Engine SHALL return an error indicating missing input data

### Requirement 7: Performance Requirements

**User Story:** Como operador del sistema, quiero que la simulación de partidos sea rápida, para poder procesar múltiples partidos en tiempo real.

#### Acceptance Criteria

1. WHEN Match_Simulation_Engine simulates a single match, THE Match_Simulation_Engine SHALL complete the simulation within 100 milliseconds
2. WHEN Match_Simulation_Engine processes 100 matches simultaneously, THE Match_Simulation_Engine SHALL complete all simulations within 10 seconds
3. THE Match_Simulation_Engine SHALL support concurrent simulation of multiple matches without performance degradation
4. THE Goal_Distribution_Service SHALL complete Poisson calculations for one team within 10 milliseconds

### Requirement 8: Reproducibility Requirements

**User Story:** Como analista de backtesting, quiero que las simulaciones sean reproducibles, para poder validar resultados históricos.

#### Acceptance Criteria

1. FOR ALL Expected_Goals_Result inputs, simulating the same match multiple times SHALL produce identical Simulation_Result outputs
2. THE Match_Simulation_Engine SHALL use deterministic mathematical calculations without any randomness
3. THE Match_Simulation_Engine SHALL produce identical results across different execution times for the same inputs
4. THE Match_Simulation_Engine SHALL produce identical results across different machines for the same inputs

### Requirement 9: Probability Consistency Requirements

**User Story:** Como analista de calidad, quiero validar que las probabilidades sean matemáticamente consistentes, para poder confiar en los resultados.

#### Acceptance Criteria

1. FOR ALL Simulation_Result outputs, THE Match_Simulation_Engine SHALL ensure prob_home_win + prob_draw + prob_away_win is within 0.001 of 1.0
2. FOR ALL Simulation_Result outputs, THE Match_Simulation_Engine SHALL ensure prob_over_25 + prob_under_25 is within 0.001 of 1.0
3. FOR ALL Simulation_Result outputs, THE Match_Simulation_Engine SHALL ensure prob_btts_yes + prob_btts_no is within 0.001 of 1.0
4. FOR ALL Simulation_Result outputs, THE Match_Simulation_Engine SHALL ensure the sum of all score_matrix probabilities is within 0.001 of 1.0
5. FOR ALL Simulation_Result outputs, THE Match_Simulation_Engine SHALL ensure all individual probabilities are between 0.0 and 1.0 inclusive

### Requirement 10: Data Validation Requirements

**User Story:** Como desarrollador del sistema, quiero validar datos de entrada, para poder detectar problemas antes de realizar cálculos.

#### Acceptance Criteria

1. WHEN Match_Simulation_Engine receives expected_home_goals less than 0.1, THE Match_Simulation_Engine SHALL return an error indicating invalid home expected goals
2. WHEN Match_Simulation_Engine receives expected_away_goals less than 0.1, THE Match_Simulation_Engine SHALL return an error indicating invalid away expected goals
3. WHEN Match_Simulation_Engine receives expected_home_goals greater than 5.0, THE Match_Simulation_Engine SHALL return an error indicating unrealistic home expected goals
4. WHEN Match_Simulation_Engine receives expected_away_goals greater than 5.0, THE Match_Simulation_Engine SHALL return an error indicating unrealistic away expected goals
5. WHEN Goal_Distribution_Service encounters numerical overflow in Poisson calculation, THE Goal_Distribution_Service SHALL return an error indicating calculation failure

### Requirement 11: Output Format Requirements

**User Story:** Como desarrollador del sistema de value betting, quiero recibir probabilidades en un formato estructurado, para poder integrarlas fácilmente en el Paso 4.

#### Acceptance Criteria

1. THE Match_Simulation_Engine SHALL return Simulation_Result containing match_id, prob_home_win, prob_draw, prob_away_win, prob_over_25, prob_under_25, prob_btts_yes, prob_btts_no, and score_matrix
2. THE Match_Simulation_Engine SHALL format all market probabilities as decimal numbers with 4 decimal places
3. THE Match_Simulation_Engine SHALL format all score_matrix probabilities as decimal numbers with 6 decimal places
4. THE Match_Simulation_Engine SHALL include the top 10 most likely scorelines in the output for quick reference
5. WHEN simulation fails for a match, THE Match_Simulation_Engine SHALL return the match_id with null values for all probabilities and an error message
6. THE Match_Simulation_Engine SHALL return results in a format compatible with JSON serialization

### Requirement 12: Batch Processing Requirements

**User Story:** Como operador del sistema, quiero procesar múltiples partidos en lote, para poder generar probabilidades para toda una jornada de liga.

#### Acceptance Criteria

1. WHEN Match_Simulation_Engine receives a list of Expected_Goals_Result inputs, THE Match_Simulation_Engine SHALL simulate all matches concurrently
2. THE Match_Simulation_Engine SHALL return results in the same order as the input list
3. WHEN one match simulation fails, THE Match_Simulation_Engine SHALL continue processing remaining matches
4. THE Match_Simulation_Engine SHALL return partial results with error information for failed simulations
5. THE Match_Simulation_Engine SHALL log the count of successful and failed simulations

### Requirement 13: CLI Integration Requirements

**User Story:** Como usuario del sistema, quiero simular partidos desde la línea de comandos, para poder probar el sistema manualmente.

#### Acceptance Criteria

1. THE CLI SHALL provide a command "simulate-match" that accepts --home-xg and --away-xg parameters
2. WHEN the simulate-match command is executed, THE CLI SHALL display prob_home_win, prob_draw, prob_away_win, prob_over_25, prob_under_25, and prob_btts_yes
3. THE CLI SHALL provide a command "batch-simulate" that accepts --league-id and --status parameters
4. WHEN the batch-simulate command is executed, THE CLI SHALL retrieve all matches with the specified status, calculate expected goals using the Expected_Goals_Engine, simulate all matches, and display a summary table
5. THE CLI SHALL display the top 5 most likely scorelines for each match
6. THE CLI SHALL format probabilities as percentages with 2 decimal places for display

### Requirement 14: Database Integration Requirements

**User Story:** Como desarrollador del sistema, quiero almacenar resultados de simulación en la base de datos, para poder usarlos en el Paso 4.

#### Acceptance Criteria

1. THE Match_Simulation_Engine SHALL store Simulation_Result in a new table "match_simulations"
2. THE match_simulations table SHALL include columns for match_id, prob_home_win, prob_draw, prob_away_win, prob_over_25, prob_under_25, prob_btts_yes, prob_btts_no, score_matrix_json, and simulation_timestamp
3. THE Match_Simulation_Engine SHALL use match_id as foreign key to the matches table
4. THE Match_Simulation_Engine SHALL store score_matrix as JSON in the score_matrix_json column
5. WHEN a simulation already exists for a match_id, THE Match_Simulation_Engine SHALL update the existing record with new probabilities
6. THE Match_Simulation_Engine SHALL create an index on match_id for fast lookups
