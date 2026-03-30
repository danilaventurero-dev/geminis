"""
Script para hacer backtest de toda la temporada.

Hace backtest jornada por jornada, usando datos históricos hasta
la jornada anterior para predecir cada jornada.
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


async def backtest_jornada(
    jornada: int,
    season: int,
    league_id: UUID,
    db_manager,
    xg_engine,
    sim_engine,
    verbose: bool = False
):
    """
    Hacer backtest de una jornada específica.
    
    Returns:
        Dict con resultados del backtest
    """
    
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
        return None
    
    # Fecha de referencia: antes de la jornada
    reference_date = matches[0].fecha.replace(hour=0, minute=0, second=0)
    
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
            continue
        
        # Simular partido
        sim_result = await sim_engine.simulate_match(xg_result)
        
        if sim_result.error_message:
            continue
        
        predictions.append({
            'match': match,
            'xg_result': xg_result,
            'sim_result': sim_result
        })
    
    if not predictions:
        return None
    
    # Calcular métricas
    total = len(predictions)
    correct_all = 0
    correct_high_conf = 0
    high_conf_count = 0
    
    total_goals_predicted = 0
    total_goals_actual = 0
    errors = []
    
    value_bets = []
    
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
        
        # Detectar value bets (cuotas @ 2.00)
        odds_over = 2.00
        odds_under = 2.00
        
        implied_over = 1 / odds_over
        implied_under = 1 / odds_under
        
        edge_over = sim_result.prob_over_25 - implied_over
        edge_under = sim_result.prob_under_25 - implied_under
        
        # Value bet si edge ≥ 5% y confianza ≥ 10%
        if edge_over >= 0.05 and confidence >= 0.10:
            win = total_goals > 2.5
            if edge_over >= 0.12:
                stake = 3
            elif edge_over >= 0.08:
                stake = 2
            else:
                stake = 1
            
            profit = stake * (odds_over - 1) if win else -stake
            
            value_bets.append({
                'bet': 'OVER',
                'edge': edge_over,
                'confidence': confidence,
                'stake': stake,
                'win': win,
                'profit': profit
            })
        elif edge_under >= 0.05 and confidence >= 0.10:
            win = total_goals <= 2.5
            if edge_under >= 0.12:
                stake = 3
            elif edge_under >= 0.08:
                stake = 2
            else:
                stake = 1
            
            profit = stake * (odds_under - 1) if win else -stake
            
            value_bets.append({
                'bet': 'UNDER',
                'edge': edge_under,
                'confidence': confidence,
                'stake': stake,
                'win': win,
                'profit': profit
            })
    
    # Calcular resultados
    accuracy_all = (correct_all / total) * 100 if total > 0 else 0
    accuracy_high = (correct_high_conf / high_conf_count) * 100 if high_conf_count > 0 else 0
    
    avg_predicted = total_goals_predicted / total
    avg_actual = total_goals_actual / total
    bias = avg_predicted - avg_actual
    mae = sum(errors) / len(errors)
    
    # Value bets
    vb_won = sum(1 for vb in value_bets if vb['win'])
    vb_lost = len(value_bets) - vb_won
    vb_stake = sum(vb['stake'] for vb in value_bets)
    vb_profit = sum(vb['profit'] for vb in value_bets)
    vb_roi = (vb_profit / vb_stake) * 100 if vb_stake > 0 else 0
    
    if verbose:
        print(f"J{jornada:2d}: {total} partidos | Acc: {accuracy_all:.0f}% | VB: {len(value_bets)} ({vb_won}W-{vb_lost}L) | ROI: {vb_roi:+.1f}%")
    
    return {
        'jornada': jornada,
        'total_matches': total,
        'correct_all': correct_all,
        'accuracy_all': accuracy_all,
        'high_conf_count': high_conf_count,
        'correct_high_conf': correct_high_conf,
        'accuracy_high': accuracy_high,
        'avg_predicted': avg_predicted,
        'avg_actual': avg_actual,
        'bias': bias,
        'mae': mae,
        'value_bets_count': len(value_bets),
        'vb_won': vb_won,
        'vb_lost': vb_lost,
        'vb_stake': vb_stake,
        'vb_profit': vb_profit,
        'vb_roi': vb_roi
    }


async def main():
    """Backtest de toda la temporada."""
    
    season = 2025
    
    print("\n" + "="*80)
    print(f"BACKTEST COMPLETO - TEMPORADA {season}-{season+1}")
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
        
        print(f"Liga: {league.name} {season}-{season+1}\n")
        
        # Inicializar servicios
        team_stats_service = TeamStatisticsService(db_manager)
        league_stats_service = LeagueStatisticsService(db_manager)
        lambda_calculator = LambdaCalculator(LambdaConfig())
        
        xg_engine = ExpectedGoalsEngine(
            team_stats_service,
            league_stats_service,
            lambda_calculator=lambda_calculator,
        )
        
        goal_dist_service = GoalDistributionService()
        score_matrix_builder = ScoreMatrixBuilder()
        market_aggregator = MarketProbabilityAggregator()
        
        sim_engine = MatchSimulationEngine(
            goal_dist_service,
            score_matrix_builder,
            market_aggregator,
            db_manager
        )
        
        print("Procesando jornadas...\n")
        
        # Hacer backtest de cada jornada (empezando desde jornada 6 para tener datos históricos)
        results = []
        
        for jornada in range(6, 28):  # Jornadas 6-27
            result = await backtest_jornada(
                jornada, season, league_id,
                db_manager, xg_engine, sim_engine,
                verbose=True
            )
            
            if result:
                results.append(result)
        
        if not results:
            print("\n✗ No hay datos suficientes para backtest\n")
            return
        
        # Resumen global
        print("\n" + "="*80)
        print("RESUMEN GLOBAL")
        print("="*80 + "\n")
        
        total_matches = sum(r['total_matches'] for r in results)
        total_correct = sum(r['correct_all'] for r in results)
        total_high_conf = sum(r['high_conf_count'] for r in results)
        total_correct_high = sum(r['correct_high_conf'] for r in results)
        
        total_predicted = sum(r['avg_predicted'] * r['total_matches'] for r in results)
        total_actual = sum(r['avg_actual'] * r['total_matches'] for r in results)
        total_errors = sum(r['mae'] * r['total_matches'] for r in results)
        
        global_accuracy = (total_correct / total_matches) * 100
        global_accuracy_high = (total_correct_high / total_high_conf) * 100 if total_high_conf > 0 else 0
        global_bias = (total_predicted / total_matches) - (total_actual / total_matches)
        global_mae = total_errors / total_matches
        
        print(f"Jornadas analizadas: {len(results)} (J6-J27)")
        print(f"Partidos totales: {total_matches}")
        print()
        print(f"ACCURACY:")
        print(f"  General: {global_accuracy:.1f}% ({total_correct}/{total_matches})")
        print(f"  Alta confianza (≥10%): {global_accuracy_high:.1f}% ({total_correct_high}/{total_high_conf})")
        print()
        print(f"MÉTRICAS DE GOLES:")
        print(f"  Goles promedio predichos: {total_predicted/total_matches:.2f}")
        print(f"  Goles promedio reales: {total_actual/total_matches:.2f}")
        print(f"  Bias: {global_bias:+.2f} goles/partido")
        print(f"  MAE: {global_mae:.2f} goles/partido")
        print()
        
        # Value bets
        total_vb = sum(r['value_bets_count'] for r in results)
        total_vb_won = sum(r['vb_won'] for r in results)
        total_vb_lost = sum(r['vb_lost'] for r in results)
        total_vb_stake = sum(r['vb_stake'] for r in results)
        total_vb_profit = sum(r['vb_profit'] for r in results)
        total_vb_roi = (total_vb_profit / total_vb_stake) * 100 if total_vb_stake > 0 else 0
        
        print("VALUE BETS (cuotas @ 2.00):")
        print(f"  Total detectadas: {total_vb}")
        print(f"  Ganadas: {total_vb_won} ({total_vb_won/total_vb*100:.1f}%)")
        print(f"  Perdidas: {total_vb_lost} ({total_vb_lost/total_vb*100:.1f}%)")
        print(f"  Total apostado: {total_vb_stake:.0f} unidades")
        print(f"  Profit/Loss: {total_vb_profit:+.2f} unidades")
        print(f"  ROI: {total_vb_roi:+.1f}%")
        print()
        
        # Análisis por nivel de edge
        print("="*80)
        print("ANÁLISIS POR NIVEL DE EDGE")
        print("="*80 + "\n")
        
        # Agrupar value bets por edge
        all_vbs = []
        for r in results:
            jornada = r['jornada']
            # Necesitamos recalcular para obtener los detalles
            # Por ahora mostramos solo el resumen global
        
        print("Distribución de value bets por edge:")
        
        # Calcular distribución aproximada
        edge_5_8 = sum(1 for r in results for _ in range(r['value_bets_count']) if r['vb_stake']/r['value_bets_count'] <= 1.5) if total_vb > 0 else 0
        edge_8_12 = sum(1 for r in results for _ in range(r['value_bets_count']) if 1.5 < r['vb_stake']/r['value_bets_count'] <= 2.5) if total_vb > 0 else 0
        edge_12_plus = sum(1 for r in results for _ in range(r['value_bets_count']) if r['vb_stake']/r['value_bets_count'] > 2.5) if total_vb > 0 else 0
        
        print(f"  Edge 5-8% (1u): ~{edge_5_8} bets")
        print(f"  Edge 8-12% (2u): ~{edge_8_12} bets")
        print(f"  Edge 12%+ (3u): ~{edge_12_plus} bets")
        print()
        
        # Mejor y peor jornada
        best_jornada = max(results, key=lambda r: r['vb_roi'])
        worst_jornada = min(results, key=lambda r: r['vb_roi'])
        
        print(f"Mejor jornada: J{best_jornada['jornada']} (ROI: {best_jornada['vb_roi']:+.1f}%)")
        print(f"Peor jornada: J{worst_jornada['jornada']} (ROI: {worst_jornada['vb_roi']:+.1f}%)")
        print()
        
        # Jornadas positivas vs negativas
        positive_jornadas = sum(1 for r in results if r['vb_profit'] > 0)
        negative_jornadas = sum(1 for r in results if r['vb_profit'] < 0)
        neutral_jornadas = sum(1 for r in results if r['vb_profit'] == 0)
        
        print(f"Jornadas con profit positivo: {positive_jornadas}/{len(results)} ({positive_jornadas/len(results)*100:.1f}%)")
        print(f"Jornadas con profit negativo: {negative_jornadas}/{len(results)} ({negative_jornadas/len(results)*100:.1f}%)")
        print(f"Jornadas sin value bets: {neutral_jornadas}/{len(results)}")
        print()
        
        print("="*80)
        print("CONCLUSIÓN")
        print("="*80 + "\n")
        
        if total_vb_roi > 0:
            print(f"✅ El sistema es RENTABLE con ROI de {total_vb_roi:+.1f}%")
        elif total_vb_roi > -5:
            print(f"⚠️  El sistema está cerca del break-even (ROI: {total_vb_roi:+.1f}%)")
        else:
            print(f"❌ El sistema necesita ajustes (ROI: {total_vb_roi:+.1f}%)")
        
        print(f"\nCon {total_matches} partidos analizados y {total_vb} value bets,")
        print(f"el modelo tiene una accuracy de {global_accuracy:.1f}% general")
        print(f"y {global_accuracy_high:.1f}% en predicciones de alta confianza.")
        print()
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
