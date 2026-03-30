"""
Script para probar predicciones en partidos históricos.

Este script simula partidos ya jugados para evaluar el modelo.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
from uuid import UUID

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.goal_distribution_service import GoalDistributionService
from src.score_matrix_builder import ScoreMatrixBuilder
from src.market_probability_aggregator import MarketProbabilityAggregator
from src.match_simulation_engine import MatchSimulationEngine
from src.prediction_models import MatchPredictionRequest
from src.logging_config import setup_logging, get_logger


async def main():
    """Probar predicciones en partidos de una jornada específica."""
    
    # Configuración
    LEAGUE_ID = "a704f427-9cb6-4b2a-8581-8722aa927e4f"  # La Liga 2024
    JORNADA = 27  # Jornada a predecir
    
    print("\n" + "="*80)
    print(f"PRUEBA DE PREDICCIONES - JORNADA {JORNADA}")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    # Inicializar componentes
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Obtener partidos de la jornada
        print(f"1. Obteniendo partidos de la Jornada {JORNADA}...\n")
        
        async with db_manager._get_session() as session:
            from sqlalchemy import select
            from src.db_models import MatchORM
            
            stmt = select(MatchORM).where(
                MatchORM.league_id == UUID(LEAGUE_ID),
                MatchORM.round == JORNADA,
                MatchORM.status == 'FT'
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches = result.scalars().all()
        
        if not matches:
            print(f"   ✗ No se encontraron partidos terminados en la Jornada {JORNADA}")
            return
        
        print(f"   ✓ Encontrados {len(matches)} partidos\n")
        
        # Inicializar servicios de predicción
        team_stats_service = TeamStatisticsService(db_manager)
        league_stats_service = LeagueStatisticsService(db_manager)
        lambda_calculator = LambdaCalculator(LambdaConfig())
        
        xg_engine = ExpectedGoalsEngine(
            team_stats_service,
            league_stats_service,
            lambda_calculator=lambda_calculator,
        )
        
        # Inicializar servicios de simulación
        goal_dist_service = GoalDistributionService()
        score_matrix_builder = ScoreMatrixBuilder()
        market_aggregator = MarketProbabilityAggregator()
        
        sim_engine = MatchSimulationEngine(
            goal_dist_service,
            score_matrix_builder,
            market_aggregator,
            db_manager
        )
        
        # Procesar cada partido
        print("2. Calculando predicciones...\n")
        print("="*80)
        
        predictions = []
        for match in matches:
            # Usar fecha del partido como referencia (simular predicción antes del partido)
            reference_date = match.fecha
            
            # Calcular expected goals
            request = MatchPredictionRequest(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                league_id=match.league_id,
                reference_date=reference_date
            )
            
            xg_result = await xg_engine.calculate_expected_goals(request)
            
            if xg_result.error_message or xg_result.expected_home_goals is None:
                print(f"\n✗ {match.home_team} vs {match.away_team}")
                print(f"  Error: {xg_result.error_message or 'Datos insuficientes'}")
                continue
            
            # Simular partido
            sim_result = await sim_engine.simulate_match(xg_result)
            
            if sim_result.error_message:
                print(f"\n✗ {match.home_team} vs {match.away_team}")
                print(f"  Error: {sim_result.error_message}")
                continue
            
            # Resultado real
            real_total = match.home_goals + match.away_goals
            real_over_25 = real_total > 2.5
            
            # Predicción
            pred_total = xg_result.expected_home_goals + xg_result.expected_away_goals
            pred_over_25 = sim_result.prob_over_25 > 0.5
            
            # Guardar para resumen
            predictions.append({
                'match': match,
                'xg_home': xg_result.expected_home_goals,
                'xg_away': xg_result.expected_away_goals,
                'pred_total': pred_total,
                'real_total': real_total,
                'pred_over_25': pred_over_25,
                'real_over_25': real_over_25,
                'prob_over_25': sim_result.prob_over_25,
                'prob_under_25': sim_result.prob_under_25
            })
            
            # Mostrar resultado
            print(f"\n{match.home_team} vs {match.away_team}")
            print(f"  Fecha: {match.fecha.strftime('%Y-%m-%d %H:%M')}")
            print(f"  Resultado Real: {match.home_goals}-{match.away_goals} (Total: {real_total:.1f})")
            print(f"  Expected Goals: {xg_result.expected_home_goals:.2f}-{xg_result.expected_away_goals:.2f} (Total: {pred_total:.2f})")
            print(f"  Probabilidades O/U 2.5: Over {sim_result.prob_over_25*100:.1f}% | Under {sim_result.prob_under_25*100:.1f}%")
            
            # Evaluación
            correct_ou = (pred_over_25 == real_over_25)
            ou_symbol = "✓" if correct_ou else "✗"
            ou_text = "OVER 2.5" if real_over_25 else "UNDER 2.5"
            pred_text = "OVER 2.5" if pred_over_25 else "UNDER 2.5"
            
            print(f"  Real: {ou_text} | Predicción: {pred_text} {ou_symbol}")
        
        # Resumen
        print("\n" + "="*80)
        print("RESUMEN DE PREDICCIONES")
        print("="*80 + "\n")
        
        if not predictions:
            print("No se pudieron generar predicciones")
            return
        
        # Accuracy O/U 2.5
        correct_ou = sum(1 for p in predictions if p['pred_over_25'] == p['real_over_25'])
        accuracy_ou = correct_ou / len(predictions) * 100
        
        # MAE (Mean Absolute Error) en goles totales
        mae = sum(abs(p['pred_total'] - p['real_total']) for p in predictions) / len(predictions)
        
        # Bias (sesgo)
        bias = sum(p['pred_total'] - p['real_total'] for p in predictions) / len(predictions)
        
        print(f"Partidos analizados: {len(predictions)}")
        print(f"Accuracy O/U 2.5: {accuracy_ou:.1f}% ({correct_ou}/{len(predictions)})")
        print(f"MAE (goles totales): {mae:.2f}")
        print(f"Bias (sesgo): {bias:+.2f} goles/partido")
        print()
        
        # Distribución de aciertos
        over_correct = sum(1 for p in predictions if p['real_over_25'] and p['pred_over_25'])
        over_total = sum(1 for p in predictions if p['real_over_25'])
        under_correct = sum(1 for p in predictions if not p['real_over_25'] and not p['pred_over_25'])
        under_total = sum(1 for p in predictions if not p['real_over_25'])
        
        if over_total > 0:
            print(f"Aciertos OVER 2.5: {over_correct}/{over_total} ({over_correct/over_total*100:.1f}%)")
        if under_total > 0:
            print(f"Aciertos UNDER 2.5: {under_correct}/{under_total} ({under_correct/under_total*100:.1f}%)")
        print()
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nPrueba interrumpida por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
