"""
Script para hacer predicciones mostrando niveles de confianza.

Ordena las predicciones por confianza para identificar las mejores apuestas.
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
from src.db_models import MatchORM
from sqlalchemy import select


async def main():
    """Predecir partidos ordenados por confianza."""
    
    print("\n" + "="*80)
    print("PREDICCIONES CON NIVELES DE CONFIANZA")
    print("="*80 + "\n")
    
    # Configuración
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
    
    # Servicios de predicción
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    xg_engine = ExpectedGoalsEngine(
        team_stats_service,
        league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    # Servicios de simulación
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_aggregator = MarketProbabilityAggregator()
    
    sim_engine = MatchSimulationEngine(
        goal_dist_service,
        score_matrix_builder,
        market_aggregator,
        db_manager
    )
    
    try:
        # ID de La Liga 2024
        league_id = UUID("a704f427-9cb6-4b2a-8581-8722aa927e4f")
        
        # Solicitar jornada al usuario
        print("Jornadas disponibles: 1-27 (partidos ya jugados)")
        jornada_input = input("¿Qué jornada quieres analizar? (ej: 26): ").strip()
        
        try:
            jornada = int(jornada_input)
            if jornada < 1 or jornada > 27:
                print("✗ Jornada debe estar entre 1 y 27")
                return
        except ValueError:
            print("✗ Ingresa un número válido")
            return
        
        print(f"\n1. Obteniendo partidos de la Jornada {jornada}...")
        
        # Obtener partidos de la jornada
        async with db_manager._get_session() as session:
            stmt = select(MatchORM).where(
                MatchORM.league_id == league_id,
                MatchORM.round == jornada,
                MatchORM.status == 'FT'
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches = result.scalars().all()
        
        if not matches:
            print(f"✗ No se encontraron partidos para la jornada {jornada}")
            return
        
        print(f"   ✓ Encontrados {len(matches)} partidos\n")
        
        print("2. Calculando predicciones...\n")
        
        # Calcular predicciones para cada partido
        predictions = []
        
        for match in matches:
            # Usar la fecha del partido como referencia
            request = MatchPredictionRequest(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                league_id=match.league_id,
                reference_date=match.fecha
            )
            
            # Calcular xG
            xg_result = await xg_engine.calculate_expected_goals(request)
            
            if xg_result.error_message or xg_result.expected_home_goals is None:
                continue
            
            # Simular partido
            sim_result = await sim_engine.simulate_match(xg_result)
            
            if sim_result.error_message:
                continue
            
            # Calcular confianza (diferencia entre probabilidades)
            confidence = abs(sim_result.prob_over_25 - sim_result.prob_under_25)
            
            predictions.append({
                'match': match,
                'xg_home': xg_result.expected_home_goals,
                'xg_away': xg_result.expected_away_goals,
                'prob_over': sim_result.prob_over_25,
                'prob_under': sim_result.prob_under_25,
                'confidence': confidence,
                'prediction': 'OVER' if sim_result.prob_over_25 > sim_result.prob_under_25 else 'UNDER'
            })
        
        print(f"   ✓ Predicciones calculadas: {len(predictions)}/{len(matches)}\n")
        
        if not predictions:
            print("✗ No se pudieron calcular predicciones")
            return
        
        # Ordenar por confianza (mayor a menor)
        predictions.sort(key=lambda x: x['confidence'], reverse=True)
        
        # Mostrar resultados ordenados por confianza
        print("="*80)
        print(f"PREDICCIONES ORDENADAS POR CONFIANZA - JORNADA {jornada}")
        print("="*80 + "\n")
        
        total_correct = 0
        
        for i, pred in enumerate(predictions, 1):
            match = pred['match']
            xg_home = pred['xg_home']
            xg_away = pred['xg_away']
            prob_over = pred['prob_over']
            prob_under = pred['prob_under']
            confidence = pred['confidence']
            prediction = pred['prediction']
            
            # Resultado real
            real_total = match.home_goals + match.away_goals
            real_result = 'OVER' if real_total > 2.5 else 'UNDER'
            
            # ¿Acertó?
            correct = (prediction == real_result)
            if correct:
                total_correct += 1
            
            # Nivel de confianza
            if confidence >= 0.25:
                conf_level = "🔥 MUY ALTA"
            elif confidence >= 0.15:
                conf_level = "⭐ ALTA"
            elif confidence >= 0.10:
                conf_level = "👍 MEDIA"
            else:
                conf_level = "⚠️  BAJA"
            
            # Símbolo
            symbol = "✓" if correct else "✗"
            
            print(f"#{i} {conf_level} | Confianza: {confidence*100:.1f}%")
            print(f"   {symbol} {match.home_team} {match.home_goals}-{match.away_goals} {match.away_team}")
            print(f"   xG: {xg_home:.2f} - {xg_away:.2f} (Total: {xg_home + xg_away:.2f})")
            print(f"   Predicción: {prediction} ({prob_over*100:.1f}% / {prob_under*100:.1f}%)")
            print(f"   Real: {real_result} ({real_total} goles)")
            print()
        
        # Análisis por niveles de confianza
        print("="*80)
        print("ANÁLISIS POR NIVELES DE CONFIANZA")
        print("="*80 + "\n")
        
        confidence_levels = [
            ("🔥 MUY ALTA (≥25%)", 0.25),
            ("⭐ ALTA (≥15%)", 0.15),
            ("👍 MEDIA (≥10%)", 0.10),
            ("📊 TODAS", 0.0)
        ]
        
        for level_name, threshold in confidence_levels:
            filtered = [p for p in predictions if p['confidence'] >= threshold]
            
            if not filtered:
                continue
            
            correct_count = sum(1 for p in filtered if (
                (p['prediction'] == 'OVER' and (p['match'].home_goals + p['match'].away_goals) > 2.5) or
                (p['prediction'] == 'UNDER' and (p['match'].home_goals + p['match'].away_goals) <= 2.5)
            ))
            
            accuracy = (correct_count / len(filtered)) * 100
            
            print(f"{level_name}:")
            print(f"  Partidos: {len(filtered)}")
            print(f"  Aciertos: {correct_count}")
            print(f"  Accuracy: {accuracy:.1f}%")
            print()
        
        print("="*80)
        print("RECOMENDACIÓN")
        print("="*80)
        print("Apuesta solo en partidos con confianza ALTA o MUY ALTA (≥15%)")
        print("Esto maximiza el accuracy y reduce el riesgo.")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nProceso interrumpido por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
