"""
Match Simulation Engine for orchestrating match simulations.

This module provides the MatchSimulationEngine class which orchestrates
the complete simulation flow from expected goals to market probabilities.

Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 7.1, 7.2, 7.3, 7.4, 8.1, 8.2, 8.3, 8.4
"""

import asyncio
import json
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert

from src.simulation_models import SimulationResult
from src.prediction_models import ExpectedGoalsResult
from src.goal_distribution_service import GoalDistributionService
from src.score_matrix_builder import ScoreMatrixBuilder
from src.market_probability_aggregator import MarketProbabilityAggregator
from src.database_manager import DatabaseManager
from src.db_models import MatchSimulationORM
from src.logging_config import get_logger


logger = get_logger(__name__)


class MatchSimulationEngine:
    """
    Orquesta el flujo completo de simulación de partidos.
    
    Flujo:
    1. Valida inputs (expected_home_goals, expected_away_goals)
    2. Calcula distribuciones de Poisson para ambos equipos
    3. Construye matriz de marcadores
    4. Agrega probabilidades por mercado
    5. Almacena en base de datos
    6. Retorna SimulationResult
    
    Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6
    """
    
    def __init__(
        self,
        goal_distribution_service: GoalDistributionService,
        score_matrix_builder: ScoreMatrixBuilder,
        market_aggregator: MarketProbabilityAggregator,
        db_manager: DatabaseManager
    ):
        """
        Inicializa el engine con todos los servicios necesarios.
        
        Args:
            goal_distribution_service: Servicio para calcular distribuciones de Poisson
            score_matrix_builder: Constructor de matriz de marcadores
            market_aggregator: Agregador de probabilidades por mercado
            db_manager: Gestor de base de datos
        """
        self.goal_distribution_service = goal_distribution_service
        self.score_matrix_builder = score_matrix_builder
        self.market_aggregator = market_aggregator
        self.db_manager = db_manager
        
        logger.info("MatchSimulationEngine initialized")
    
    async def simulate_match(
        self,
        expected_goals_result: ExpectedGoalsResult
    ) -> SimulationResult:
        """
        Simula un partido completo.
        
        Flujo:
        1. Valida inputs (expected_home_goals, expected_away_goals not null)
        2. Calcula distribuciones de Poisson para ambos equipos
        3. Construye matriz de marcadores
        4. Agrega probabilidades por mercado
        5. Almacena en base de datos
        6. Retorna SimulationResult
        
        Maneja errores retornando SimulationResult con error_message.
        
        Args:
            expected_goals_result: Resultado del cálculo de expected goals
        
        Returns:
            SimulationResult con todas las probabilidades o error
        
        Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6
        """
        simulation_timestamp = datetime.utcnow()
        
        try:
            # Validate inputs
            if expected_goals_result.error_message:
                logger.warning(
                    "Expected goals result contains error",
                    match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None,
                    error=expected_goals_result.error_message
                )
                return SimulationResult(
                    match_id=expected_goals_result.match_id,
                    expected_home_goals=0.0,
                    expected_away_goals=0.0,
                    prob_home_win=0.0,
                    prob_draw=0.0,
                    prob_away_win=0.0,
                    prob_over_25=0.0,
                    prob_under_25=0.0,
                    prob_btts_yes=0.0,
                    prob_btts_no=0.0,
                    score_matrix={},
                    top_10_scores=[],
                    simulation_timestamp=simulation_timestamp,
                    error_message=expected_goals_result.error_message
                )
            
            if expected_goals_result.expected_home_goals is None:
                error_msg = "Missing expected_home_goals value"
                logger.error(error_msg, match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None)
                return SimulationResult(
                    match_id=expected_goals_result.match_id,
                    expected_home_goals=0.0,
                    expected_away_goals=0.0,
                    prob_home_win=0.0,
                    prob_draw=0.0,
                    prob_away_win=0.0,
                    prob_over_25=0.0,
                    prob_under_25=0.0,
                    prob_btts_yes=0.0,
                    prob_btts_no=0.0,
                    score_matrix={},
                    top_10_scores=[],
                    simulation_timestamp=simulation_timestamp,
                    error_message=error_msg
                )
            
            if expected_goals_result.expected_away_goals is None:
                error_msg = "Missing expected_away_goals value"
                logger.error(error_msg, match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None)
                return SimulationResult(
                    match_id=expected_goals_result.match_id,
                    expected_home_goals=0.0,
                    expected_away_goals=0.0,
                    prob_home_win=0.0,
                    prob_draw=0.0,
                    prob_away_win=0.0,
                    prob_over_25=0.0,
                    prob_under_25=0.0,
                    prob_btts_yes=0.0,
                    prob_btts_no=0.0,
                    score_matrix={},
                    top_10_scores=[],
                    simulation_timestamp=simulation_timestamp,
                    error_message=error_msg
                )
            
            logger.info(
                "Starting match simulation",
                match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None,
                expected_home_goals=expected_goals_result.expected_home_goals,
                expected_away_goals=expected_goals_result.expected_away_goals
            )
            
            # Step 1: Calculate goal distributions
            home_distribution = self.goal_distribution_service.calculate_poisson_distribution(
                expected_goals_result.expected_home_goals
            )
            away_distribution = self.goal_distribution_service.calculate_poisson_distribution(
                expected_goals_result.expected_away_goals
            )
            
            logger.debug(
                "Goal distributions calculated",
                home_normalized=home_distribution.is_normalized,
                away_normalized=away_distribution.is_normalized
            )
            
            # Step 2: Build score matrix
            score_matrix = self.score_matrix_builder.build_score_matrix(
                home_distribution,
                away_distribution
            )
            
            logger.debug(
                "Score matrix built",
                total_probability=score_matrix.total_probability,
                most_likely_score=score_matrix.most_likely_scores[0] if score_matrix.most_likely_scores else None
            )
            
            # Step 3: Aggregate market probabilities
            market_probs = self.market_aggregator.aggregate_all_markets(score_matrix)
            
            logger.debug(
                "Market probabilities aggregated",
                prob_home_win=market_probs.prob_home_win,
                prob_over_25=market_probs.prob_over_25,
                prob_btts_yes=market_probs.prob_btts_yes
            )
            
            # Step 4: Create result
            result = SimulationResult(
                match_id=expected_goals_result.match_id,
                expected_home_goals=expected_goals_result.expected_home_goals,
                expected_away_goals=expected_goals_result.expected_away_goals,
                prob_home_win=market_probs.prob_home_win,
                prob_draw=market_probs.prob_draw,
                prob_away_win=market_probs.prob_away_win,
                prob_over_25=market_probs.prob_over_25,
                prob_under_25=market_probs.prob_under_25,
                prob_btts_yes=market_probs.prob_btts_yes,
                prob_btts_no=market_probs.prob_btts_no,
                score_matrix=score_matrix.probabilities,
                top_10_scores=score_matrix.most_likely_scores,
                simulation_timestamp=simulation_timestamp,
                error_message=None
            )
            
            # Step 5: Store in database (if match_id is provided)
            if expected_goals_result.match_id:
                await self.store_simulation(result)
            
            logger.info(
                "Match simulation completed",
                match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None,
                prob_home_win=market_probs.prob_home_win,
                prob_over_25=market_probs.prob_over_25
            )
            
            return result
            
        except ValueError as e:
            # Validation errors (e.g., expected_goals out of range)
            error_msg = f"Validation error: {str(e)}"
            logger.error(
                error_msg,
                match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None,
                exc_info=True
            )
            return SimulationResult(
                match_id=expected_goals_result.match_id,
                expected_home_goals=expected_goals_result.expected_home_goals or 0.0,
                expected_away_goals=expected_goals_result.expected_away_goals or 0.0,
                prob_home_win=0.0,
                prob_draw=0.0,
                prob_away_win=0.0,
                prob_over_25=0.0,
                prob_under_25=0.0,
                prob_btts_yes=0.0,
                prob_btts_no=0.0,
                score_matrix={},
                top_10_scores=[],
                simulation_timestamp=simulation_timestamp,
                error_message=error_msg
            )
        
        except Exception as e:
            # Unexpected errors
            error_msg = f"Simulation failed: {str(e)}"
            logger.error(
                error_msg,
                match_id=str(expected_goals_result.match_id) if expected_goals_result.match_id else None,
                error_type=type(e).__name__,
                exc_info=True
            )
            return SimulationResult(
                match_id=expected_goals_result.match_id,
                expected_home_goals=expected_goals_result.expected_home_goals or 0.0,
                expected_away_goals=expected_goals_result.expected_away_goals or 0.0,
                prob_home_win=0.0,
                prob_draw=0.0,
                prob_away_win=0.0,
                prob_over_25=0.0,
                prob_under_25=0.0,
                prob_btts_yes=0.0,
                prob_btts_no=0.0,
                score_matrix={},
                top_10_scores=[],
                simulation_timestamp=simulation_timestamp,
                error_message=error_msg
            )
    
    async def simulate_batch(
        self,
        expected_goals_results: List[ExpectedGoalsResult]
    ) -> List[SimulationResult]:
        """
        Simula múltiples partidos de forma concurrente.
        
        Usa asyncio.gather para procesamiento paralelo.
        Retorna resultados en el mismo orden que inputs.
        
        Args:
            expected_goals_results: Lista de resultados de expected goals
        
        Returns:
            Lista de SimulationResult en el mismo orden
        
        Requirements: 12.1, 12.2, 12.3, 12.4, 12.5
        """
        logger.info(
            "Starting batch simulation",
            count=len(expected_goals_results)
        )
        
        # Simulate all matches concurrently
        results = await asyncio.gather(
            *[self.simulate_match(xg_result) for xg_result in expected_goals_results],
            return_exceptions=False
        )
        
        # Count successes and failures
        success_count = sum(1 for r in results if r.error_message is None)
        failure_count = len(results) - success_count
        
        logger.info(
            "Batch simulation completed",
            total=len(results),
            success=success_count,
            failures=failure_count
        )
        
        return results
    
    async def store_simulation(
        self,
        result: SimulationResult
    ) -> None:
        """
        Almacena resultado de simulación en base de datos.
        
        Usa UPSERT (ON CONFLICT DO UPDATE) para idempotencia.
        
        Args:
            result: Resultado de simulación a almacenar
        
        Requirements: 14.1, 14.2, 14.3, 14.4, 14.5
        """
        if result.match_id is None:
            logger.warning("Cannot store simulation without match_id")
            return
        
        if result.error_message:
            logger.warning(
                "Not storing simulation with error",
                match_id=str(result.match_id),
                error=result.error_message
            )
            return
        
        try:
            async with self.db_manager._get_session() as session:
                # Serialize score matrix to JSON
                score_matrix_json = json.dumps(result.score_matrix)
                
                # UPSERT statement
                stmt = insert(MatchSimulationORM).values(
                    match_id=result.match_id,
                    expected_home_goals=result.expected_home_goals,
                    expected_away_goals=result.expected_away_goals,
                    prob_home_win=result.prob_home_win,
                    prob_draw=result.prob_draw,
                    prob_away_win=result.prob_away_win,
                    prob_over_25=result.prob_over_25,
                    prob_under_25=result.prob_under_25,
                    prob_btts_yes=result.prob_btts_yes,
                    prob_btts_no=result.prob_btts_no,
                    score_matrix_json=score_matrix_json,
                    simulation_timestamp=result.simulation_timestamp,
                )
                
                # On conflict, update all fields
                stmt = stmt.on_conflict_do_update(
                    index_elements=['match_id'],
                    set_={
                        'expected_home_goals': stmt.excluded.expected_home_goals,
                        'expected_away_goals': stmt.excluded.expected_away_goals,
                        'prob_home_win': stmt.excluded.prob_home_win,
                        'prob_draw': stmt.excluded.prob_draw,
                        'prob_away_win': stmt.excluded.prob_away_win,
                        'prob_over_25': stmt.excluded.prob_over_25,
                        'prob_under_25': stmt.excluded.prob_under_25,
                        'prob_btts_yes': stmt.excluded.prob_btts_yes,
                        'prob_btts_no': stmt.excluded.prob_btts_no,
                        'score_matrix_json': stmt.excluded.score_matrix_json,
                        'simulation_timestamp': stmt.excluded.simulation_timestamp,
                        'updated_at': datetime.utcnow(),
                    }
                )
                
                await session.execute(stmt)
                await session.commit()
                
                logger.info(
                    "Simulation stored in database",
                    match_id=str(result.match_id)
                )
        
        except Exception as e:
            logger.error(
                "Failed to store simulation",
                match_id=str(result.match_id),
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            raise
