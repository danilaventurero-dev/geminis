"""
Script para hacer backtest de una jornada específica.

Simula cómo se hubiera comportado el sistema usando datos históricos
hasta la jornada anterior.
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
from src.db_models import MatchORM, LeagueORM
from sqlalchemy import select


async def main():
    """Backtest de una jornada."""
    
    import sys
    
    # Parsear argumentos
    jornada = 27
    season = 2025
    
    if len(sys.argv) > 1:
        try:
            jornada = int(sys.argv[1])
        except:
            print("Uso: py scripts/backtest_jornada.py <jornada> [season]")
            print("Ejemplo: py scripts/backtest_jornada.py 27 2025")
            sys.exit(1)
    
    if len(sys.argv) > 2:
        try:
            season = int(sys.argv[2])
        except:
            pass
    
    await backtest(jornada, season)


async def backtest(jornada: int, season: int):
    """
    Hacer backtest de una jornada.
    
    Args:
        jornada: Número de jornada a testear
        season: Temporada (año de inicio)
    """
    
    print("\n" + "="*80)
    print(f"BACKTEST - JORNADA {jornada} (Temporada {season}-{season+1})")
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
    
    try:
        # Obtener liga
        async with db_manager._get_session() as session:
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == 2014,
                LeagueORM.season == season
            )
            result = await session.execute(stmt)
            league = result.scalar_one_or_none()
            
            if not league:
                print(f"✗ Liga temporada {season}-{season+1} no encontrada")
                print("  Ejecuta: py main.py sync-season\n")
                return
            
            league_id = league.id
        
        print(f"Liga: {league.name} {season}-{season+1}")
        print(f"Usando datos de jornadas 1-{jornada-1} para predecir jornada {jornada}\n")
        
        # Obtener partidos de la jornada a testear
        async with db_manager._get_session() as session:
            stmt = select(MatchORM).where(
                MatchORM.league_id == league_id,
                MatchORM.round == jornada,
                MatchORM.status == 'FT'  # Solo partidos finalizados
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches = result.scalars().all()
        
        if not matches:
            print(f"✗ No hay partidos finalizados en la jornada {jornada}\n")
            return
        
        print(f"Partidos a analizar: {len(matches)}\n")
        
        # Inicializar servicios de predicción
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
        
        # Fecha de referencia: justo antes de la jornada
        # Usamos la fecha del primer partido de la jornada - 1 día
        reference_date = matches[0].fecha.replace(hour=0, minute=0, second=0)
        
        print(f"Fecha de referencia: {reference_date.strftime('%Y-%m-%d')}")
        print("(Simulando predicción antes de que empezara la jornada)\n")
        print("="*80)
        print("PREDICCIONES")
        print("="*80 + "\n")
        
        # Calcular predicciones
        predictions = []
        
        for match in matches:
            request = MatchPredictionRequest(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                league_id=match.league_id,
                reference_date=reference_date
            )
            
            # Calcular xG
            xg_result = await xg_engine.calculate_expected_goals(request)
            
            if xg_result.error_message or xg_result.expected_home_goals is None:
                print(f"⚠️  {match.home_team} vs {match.away_team}")
                print(f"   Error: {xg_result.error_message or 'Datos insuficientes'}\n")
                continue
            
            # Simular partido
            sim_result = await sim_engine.simulate_match(xg_result)
            
            if sim_result.error_message:
                print(f"⚠️  {match.home_team} vs {match.away_team}")
                print(f"   Error simulación: {sim_result.error_message}\n")
                continue
            
            # Guardar predicción
            predictions.append({
                'match': match,
                'xg_result': xg_result,
                'sim_result': sim_result
            })
            
            # Mostrar predicción
            total_goals = match.home_goals + match.away_goals
            predicted_over = sim_result.prob_over_25 > sim_result.prob_under_25
            actual_over = total_goals > 2.5
            correct = predicted_over == actual_over
            
            emoji = "✅" if correct else "❌"
            
            print(f"{emoji} {match.home_team} vs {match.away_team}")
            print(f"   Resultado real: {match.home_goals}-{match.away_goals} ({total_goals:.0f} goles)")
            print(f"   xG predicho: {xg_result.expected_home_goals:.2f} - {xg_result.expected_away_goals:.2f} (Total: {xg_result.expected_home_goals + xg_result.expected_away_goals:.2f})")
            print(f"   Probabilidades: OVER {sim_result.prob_over_25*100:.1f}% | UNDER {sim_result.prob_under_25*100:.1f}%")
            
            if predicted_over:
                print(f"   Predicción: OVER 2.5 ({'✓ CORRECTO' if correct else '✗ INCORRECTO'})")
            else:
                print(f"   Predicción: UNDER 2.5 ({'✓ CORRECTO' if correct else '✗ INCORRECTO'})")
            
            # Calcular confianza
            confidence = abs(sim_result.prob_over_25 - sim_result.prob_under_25)
            if confidence >= 0.15:
                conf_label = "🔥 MUY ALTA"
            elif confidence >= 0.10:
                conf_label = "⭐ ALTA"
            elif confidence >= 0.05:
                conf_label = "👍 MEDIA"
            else:
                conf_label = "⚠️ BAJA"
            
            print(f"   Confianza: {confidence*100:.1f}% {conf_label}")
            print()
        
        # Resumen de accuracy
        if predictions:
            print("="*80)
            print("RESUMEN DE ACCURACY")
            print("="*80 + "\n")
            
            total = len(predictions)
            correct_all = 0
            correct_high_conf = 0
            high_conf_count = 0
            
            total_goals_predicted = 0
            total_goals_actual = 0
            errors = []
            
            for pred in predictions:
                match = pred['match']
                sim_result = pred['sim_result']
                xg_result = pred['xg_result']
                
                total_goals = match.home_goals + match.away_goals
                predicted_total = xg_result.expected_home_goals + xg_result.expected_away_goals
                
                total_goals_predicted += predicted_total
                total_goals_actual += total_goals
                errors.append(abs(predicted_total - total_goals))
                
                predicted_over = sim_result.prob_over_25 > sim_result.prob_under_25
                actual_over = total_goals > 2.5
                
                if predicted_over == actual_over:
                    correct_all += 1
                
                confidence = abs(sim_result.prob_over_25 - sim_result.prob_under_25)
                if confidence >= 0.10:
                    high_conf_count += 1
                    if predicted_over == actual_over:
                        correct_high_conf += 1
            
            accuracy_all = (correct_all / total) * 100
            print(f"Accuracy general: {accuracy_all:.1f}% ({correct_all}/{total})")
            
            if high_conf_count > 0:
                accuracy_high = (correct_high_conf / high_conf_count) * 100
                print(f"Accuracy alta confianza (≥10%): {accuracy_high:.1f}% ({correct_high_conf}/{high_conf_count})")
            
            # Métricas de goles
            avg_predicted = total_goals_predicted / total
            avg_actual = total_goals_actual / total
            bias = avg_predicted - avg_actual
            mae = sum(errors) / len(errors)
            
            print(f"\nGoles promedio predichos: {avg_predicted:.2f}")
            print(f"Goles promedio reales: {avg_actual:.2f}")
            print(f"Bias: {bias:+.2f} goles/partido")
            print(f"MAE: {mae:.2f} goles/partido")
            
            print("\n" + "="*80)
            
            # Simulación de value bets (asumiendo cuotas típicas)
            print("\nSIMULACIÓN DE VALUE BETS")
            print("(Asumiendo cuotas típicas: OVER @ 2.00, UNDER @ 2.00)")
            print("="*80 + "\n")
            
            value_bets = []
            for pred in predictions:
                match = pred['match']
                sim_result = pred['sim_result']
                
                # Cuotas típicas
                odds_over = 2.00
                odds_under = 2.00
                
                implied_over = 1 / odds_over
                implied_under = 1 / odds_under
                
                edge_over = sim_result.prob_over_25 - implied_over
                edge_under = sim_result.prob_under_25 - implied_under
                
                confidence = abs(sim_result.prob_over_25 - sim_result.prob_under_25)
                
                # Detectar value bet (edge ≥ 5% y confianza ≥ 10%)
                if edge_over >= 0.05 and confidence >= 0.10:
                    value_bets.append({
                        'match': match,
                        'bet': 'OVER',
                        'edge': edge_over,
                        'confidence': confidence,
                        'model_prob': sim_result.prob_over_25,
                        'odds': odds_over
                    })
                elif edge_under >= 0.05 and confidence >= 0.10:
                    value_bets.append({
                        'match': match,
                        'bet': 'UNDER',
                        'edge': edge_under,
                        'confidence': confidence,
                        'model_prob': sim_result.prob_under_25,
                        'odds': odds_under
                    })
            
            if value_bets:
                print(f"Value bets detectadas: {len(value_bets)}\n")
                
                won = 0
                lost = 0
                total_stake = 0
                total_profit = 0
                
                for i, vb in enumerate(value_bets, 1):
                    match = vb['match']
                    total_goals = match.home_goals + match.away_goals
                    
                    # Determinar resultado
                    if vb['bet'] == 'OVER':
                        win = total_goals > 2.5
                    else:
                        win = total_goals <= 2.5
                    
                    # Calcular stake (1-3 unidades según edge)
                    if vb['edge'] >= 0.12:
                        stake = 3
                    elif vb['edge'] >= 0.08:
                        stake = 2
                    else:
                        stake = 1
                    
                    # Calcular profit/loss
                    if win:
                        profit = stake * (vb['odds'] - 1)
                        won += 1
                        result_emoji = "✅"
                    else:
                        profit = -stake
                        lost += 1
                        result_emoji = "❌"
                    
                    total_stake += stake
                    total_profit += profit
                    
                    emoji = "🔥" if vb['edge'] >= 0.15 else "⭐" if vb['edge'] >= 0.10 else "👍"
                    
                    print(f"{result_emoji} {emoji} {match.home_team} vs {match.away_team} ({match.home_goals}-{match.away_goals})")
                    print(f"   {vb['bet']} @ {vb['odds']:.2f} | Edge: {vb['edge']*100:.1f}% | Stake: {stake}u")
                    print(f"   P/L: {profit:+.2f}u")
                    print()
                
                roi = (total_profit / total_stake) * 100 if total_stake > 0 else 0
                
                print("="*80)
                print(f"Ganadas: {won} | Perdidas: {lost}")
                print(f"Total apostado: {total_stake}u")
                print(f"Profit/Loss: {total_profit:+.2f}u")
                print(f"ROI: {roi:+.1f}%")
                print("="*80)
            else:
                print("No se detectaron value bets con los criterios establecidos")
                print("(Edge ≥ 5% y Confianza ≥ 10%)\n")
        
        print()
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
