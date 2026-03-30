"""
Detectar value bets SOLO para partidos de HOY.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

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
from src.value_bet_detector import ValueBetDetector
from src.value_models import MarketOdds
from src.prediction_models import MatchPredictionRequest
from src.db_models import LeagueORM, MatchORM, ValueBetORM, MatchPredictionORM
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select, and_


async def main():
    """Detectar value bets solo para partidos de hoy."""
    
    print("\n" + "="*80)
    print("DETECCIÓN DE VALUE BETS - PARTIDOS DE HOY")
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
        team_stats_service=team_stats_service,
        league_stats_service=league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_prob_aggregator = MarketProbabilityAggregator()
    
    sim_engine = MatchSimulationEngine(
        goal_distribution_service=goal_dist_service,
        score_matrix_builder=score_matrix_builder,
        market_aggregator=market_prob_aggregator,
        db_manager=db_manager
    )
    
    value_detector = ValueBetDetector(min_edge=0.05)
    
    try:
        # Obtener partidos de HOY con cuotas en BD
        today = datetime.now().date()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())
        
        async with db_manager._get_session() as session:
            stmt = select(MatchORM, LeagueORM).join(
                LeagueORM, MatchORM.league_id == LeagueORM.id
            ).where(
                and_(
                    MatchORM.status == 'NS',
                    MatchORM.fecha >= today_start,
                    MatchORM.fecha <= today_end,
                    MatchORM.odds_over_25.isnot(None),
                    MatchORM.odds_under_25.isnot(None)
                )
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches_with_leagues = result.all()
        
        if not matches_with_leagues:
            print("❌ No hay partidos hoy con cuotas disponibles\n")
            return
        
        print(f"✓ {len(matches_with_leagues)} partidos hoy con cuotas:\n")
        
        # Procesar cada partido
        value_bets = []
        all_predictions = []  # Guardar TODAS las predicciones
        
        for match, league in matches_with_leagues:
            print(f"{'─'*80}")
            print(f"📊 {match.home_team} vs {match.away_team}")
            print(f"   {league.name} | {match.fecha.strftime('%H:%M UTC')}")
            print(f"   Cuotas: Over {float(match.odds_over_25):.2f} | Under {float(match.odds_under_25):.2f}")
            print(f"{'─'*80}\n")
            
            # Calcular predicción
            request = MatchPredictionRequest(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                league_id=match.league_id,
                reference_date=datetime.utcnow()
            )
            
            try:
                xg_result = await xg_engine.calculate_expected_goals(request)
                if xg_result.error_message or xg_result.expected_home_goals is None:
                    print(f"✗ Error calculando xG: {xg_result.error_message}\n")
                    continue
                
                sim_result = await sim_engine.simulate_match(xg_result)
                if sim_result.error_message:
                    print(f"✗ Error en simulación: {sim_result.error_message}\n")
                    continue
                
                # Mostrar predicción
                print(f"Predicción:")
                print(f"  xG: {xg_result.expected_home_goals:.2f} - {xg_result.expected_away_goals:.2f}")
                print(f"  Prob Over 2.5: {sim_result.prob_over_25:.1%}")
                print(f"  Prob Under 2.5: {sim_result.prob_under_25:.1%}\n")
                
            except Exception as e:
                print(f"✗ Error: {e}\n")
                continue
            
            # Detectar value bet
            market_odds = MarketOdds(
                match_id=match.id,
                market_type="over_under_25",
                odds_over=float(match.odds_over_25),
                odds_under=float(match.odds_under_25),
                bookmaker='Manual',
                timestamp=match.odds_timestamp or datetime.utcnow()
            )
            
            # Calcular probabilidades implícitas y edges
            implied_prob_over = 1.0 / float(match.odds_over_25)
            implied_prob_under = 1.0 / float(match.odds_under_25)
            edge_over = sim_result.prob_over_25 - implied_prob_over
            edge_under = sim_result.prob_under_25 - implied_prob_under
            
            # Guardar predicción (SIEMPRE, tenga o no value)
            all_predictions.append({
                'match': match,
                'league': league,
                'xg_result': xg_result,
                'sim_result': sim_result,
                'market_odds': market_odds,
                'implied_prob_over': implied_prob_over,
                'implied_prob_under': implied_prob_under,
                'edge_over': edge_over,
                'edge_under': edge_under
            })
            
            value_bet = value_detector.detect_value_bet(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                match_date=match.fecha,
                xg_result=xg_result,
                sim_result=sim_result,
                market_odds=market_odds
            )
            
            if value_bet:
                print(f"✅ VALUE BET ENCONTRADO!")
                print(f"   Apuesta: {value_bet.recommended_market} @ {value_bet.recommended_odds:.2f}")
                print(f"   Edge: {value_bet.edge_over if value_bet.recommended_market == 'OVER' else value_bet.edge_under:.1%} | EV: {value_bet.expected_value:.1%}")
                print(f"   Stake: {value_bet.recommended_stake}u\n")
                value_bets.append((value_bet, match, market_odds))
            else:
                print(f"❌ No hay value bet\n")
        
        # Guardar TODAS las predicciones en BD
        if all_predictions:
            print("\n" + "="*80)
            print(f"💾 GUARDANDO {len(all_predictions)} PREDICCIONES EN BD")
            print("="*80 + "\n")
            
            async with db_manager._get_session() as session:
                for pred in all_predictions:
                    match = pred['match']
                    league = pred['league']
                    xg_result = pred['xg_result']
                    sim_result = pred['sim_result']
                    market_odds = pred['market_odds']
                    
                    prediction_orm = MatchPredictionORM(
                        match_id=match.id,
                        home_team=match.home_team,
                        away_team=match.away_team,
                        league_name=league.name,
                        match_date=match.fecha,
                        expected_home_goals=xg_result.expected_home_goals,
                        expected_away_goals=xg_result.expected_away_goals,
                        model_prob_over_25=sim_result.prob_over_25,
                        model_prob_under_25=sim_result.prob_under_25,
                        market_odds_over_25=market_odds.odds_over,
                        market_odds_under_25=market_odds.odds_under,
                        implied_prob_over_25=pred['implied_prob_over'],
                        implied_prob_under_25=pred['implied_prob_under'],
                        bookmaker=market_odds.bookmaker,
                        edge_over=pred['edge_over'],
                        edge_under=pred['edge_under'],
                        odds_timestamp=market_odds.timestamp,
                        predicted_at=datetime.utcnow()
                    )
                    session.add(prediction_orm)
                
                await session.commit()
            
            print("✓ Todas las predicciones guardadas\n")
        
        # Guardar value bets
        if value_bets:
            print("\n" + "="*80)
            print(f"💾 GUARDANDO {len(value_bets)} VALUE BETS EN BD")
            print("="*80 + "\n")
            
            async with db_manager._get_session() as session:
                for value_bet, match, market_odds in value_bets:
                    # Determinar qué apuesta es (over o under)
                    bet_type = value_bet.recommended_market.lower()
                    odds = value_bet.recommended_odds
                    edge = value_bet.edge_over if bet_type == 'over' else value_bet.edge_under
                    model_prob = value_bet.model_prob_over if bet_type == 'over' else value_bet.model_prob_under
                    implied_prob = value_bet.implied_prob_over if bet_type == 'over' else value_bet.implied_prob_under
                    
                    value_bet_orm = ValueBetORM(
                        match_id=match.id,
                        home_team=match.home_team,
                        away_team=match.away_team,
                        match_date=match.fecha,
                        market_type='over_under_25',
                        bet_type=bet_type.upper(),
                        expected_home_goals=value_bet.expected_home_goals,
                        expected_away_goals=value_bet.expected_away_goals,
                        model_probability=model_prob,
                        confidence=value_bet.confidence,
                        market_odds=odds,
                        implied_probability=implied_prob,
                        bookmaker=market_odds.bookmaker,
                        edge=edge,
                        expected_value=value_bet.expected_value,
                        recommended_stake=value_bet.recommended_stake,
                        odds_timestamp=market_odds.timestamp,
                        detected_at=datetime.utcnow()
                    )
                    session.add(value_bet_orm)
                
                await session.commit()
            
            print("✓ Value bets guardadas\n")
        
        # Resumen
        print("\n" + "="*80)
        print("RESUMEN FINAL")
        print("="*80 + "\n")
        
        if value_bets:
            print(f"🎯 VALUE BETS DETECTADAS: {len(value_bets)}\n")
            
            for i, (value_bet, match, market_odds) in enumerate(value_bets, 1):
                bet_type = value_bet.recommended_market
                edge = value_bet.edge_over if bet_type == 'OVER' else value_bet.edge_under
                
                print(f"👍 #{i} {match.home_team} vs {match.away_team}")
                print(f"   {match.fecha.strftime('%H:%M UTC')}")
                print(f"   {bet_type} @ {value_bet.recommended_odds:.2f}")
                print(f"   Edge: {edge:.1%} | EV: {value_bet.expected_value:.1%} | Stake: {value_bet.recommended_stake}u")
                print()
        else:
            print("❌ No se encontraron value bets para los partidos de hoy\n")
        
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
