"""
Guardar los picks de hoy con TODOS los campos necesarios para tracking.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
import math

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import MatchORM, LeagueORM, ValueBetORM, MatchPredictionORM
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.prediction_models import MatchPredictionRequest
from sqlalchemy import select, and_


def calculate_poisson_over_line(lambda_total: float, goal_line: float) -> tuple:
    """Calcular P(over) y P(under) para cualquier línea."""
    exp_neg_lambda = math.exp(-lambda_total)
    p_under = 0.0
    for k in range(int(goal_line) + 1):
        pk = (lambda_total ** k / math.factorial(k)) * exp_neg_lambda
        p_under += pk
    p_over = 1.0 - p_under
    return p_over, p_under


def remove_margin(odds_over: float, odds_under: float):
    """Remover margen de la casa."""
    implied_over = 1 / odds_over
    implied_under = 1 / odds_under
    total = implied_over + implied_under
    return implied_over / total, implied_under / total


def calculate_stake(edge: float) -> int:
    """Calcular stake basado en edge."""
    if edge < 0.05:
        return 0
    elif edge < 0.08:
        return 1
    elif edge < 0.12:
        return 2
    else:
        return 3


async def main():
    """Guardar picks de hoy."""
    
    print("\n" + "="*80)
    print("GUARDAR PICKS DE HOY EN BASE DE DATOS")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    xg_engine = ExpectedGoalsEngine(
        team_stats_service=team_stats_service,
        league_stats_service=league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    try:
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
                    MatchORM.odds_over_25.isnot(None)
                )
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches = result.all()
        
        if not matches:
            print("❌ No hay partidos\n")
            return
        
        predictions_saved = 0
        value_bets_saved = 0
        
        for match, league in matches:
            goal_line = float(match.goal_line) if match.goal_line else 2.5
            
            print(f"📊 {match.home_team} vs {match.away_team}")
            print(f"   Línea: Over/Under {goal_line}")
            
            # Calcular xG
            request = MatchPredictionRequest(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                league_id=match.league_id,
                reference_date=datetime.utcnow()
            )
            
            xg_result = await xg_engine.calculate_expected_goals(request)
            
            if xg_result.error_message:
                print(f"   ✗ Error: {xg_result.error_message}\n")
                continue
            
            xg_total = xg_result.expected_home_goals + xg_result.expected_away_goals
            
            # Calcular probabilidades
            p_over, p_under = calculate_poisson_over_line(xg_total, goal_line)
            
            # Margin removal
            fair_prob_over, fair_prob_under = remove_margin(
                float(match.odds_over_25),
                float(match.odds_under_25)
            )
            
            # Calcular edges
            edge_over = p_over - fair_prob_over
            edge_under = p_under - fair_prob_under
            
            # Guardar predicción (SIEMPRE)
            async with db_manager._get_session() as session:
                prediction = MatchPredictionORM(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    league_name=league.name,
                    match_date=match.fecha,
                    expected_home_goals=xg_result.expected_home_goals,
                    expected_away_goals=xg_result.expected_away_goals,
                    model_prob_over_25=p_over,
                    model_prob_under_25=p_under,
                    goal_line=goal_line,
                    market_odds_over_25=float(match.odds_over_25),
                    market_odds_under_25=float(match.odds_under_25),
                    implied_prob_over_25=fair_prob_over,
                    implied_prob_under_25=fair_prob_under,
                    bookmaker='Betsson',
                    edge_over=edge_over,
                    edge_under=edge_under,
                    odds_timestamp=match.odds_timestamp or datetime.utcnow(),
                    predicted_at=datetime.utcnow()
                )
                session.add(prediction)
                await session.commit()
            
            predictions_saved += 1
            print(f"   ✓ Predicción guardada")
            
            # Guardar value bet (solo si hay value)
            min_edge = 0.05
            
            if edge_over >= min_edge and edge_over > edge_under:
                bet_type = 'OVER'
                edge = edge_over
                model_prob = p_over
                market_odds = float(match.odds_over_25)
                implied_prob = fair_prob_over
            elif edge_under >= min_edge and edge_under > edge_over:
                bet_type = 'UNDER'
                edge = edge_under
                model_prob = p_under
                market_odds = float(match.odds_under_25)
                implied_prob = fair_prob_under
            else:
                print(f"   ❌ No value bet\n")
                continue
            
            # Calcular EV y stake
            ev = (model_prob * (market_odds - 1)) - (1 - model_prob)
            stake = calculate_stake(edge)
            confidence = abs(p_over - p_under)
            
            async with db_manager._get_session() as session:
                value_bet = ValueBetORM(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    match_date=match.fecha,
                    market_type='over_under',
                    bet_type=bet_type,
                    goal_line=goal_line,
                    expected_home_goals=xg_result.expected_home_goals,
                    expected_away_goals=xg_result.expected_away_goals,
                    model_probability=model_prob,
                    confidence=confidence,
                    market_odds=market_odds,
                    implied_probability=implied_prob,
                    bookmaker='Betsson',
                    edge=edge,
                    expected_value=ev,
                    recommended_stake=stake,
                    odds_timestamp=match.odds_timestamp or datetime.utcnow(),
                    detected_at=datetime.utcnow()
                )
                session.add(value_bet)
                await session.commit()
            
            value_bets_saved += 1
            print(f"   ✅ Value bet guardada: {bet_type} {goal_line} @ {market_odds:.2f}")
            print(f"      Edge: {edge:.1%} | EV: {ev:.1%} | Stake: {stake}u\n")
        
        print("="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        print(f"✓ {predictions_saved} predicciones guardadas")
        print(f"✓ {value_bets_saved} value bets guardadas")
        print("\nCampos guardados para tracking:")
        print("  - match_id, goal_line, model_prob, market_odds")
        print("  - implied_prob (sin margen), edge, stake")
        print("  - Listos para actualizar: result, closing_odds, profit_loss")
        print("\nPróximos pasos:")
        print("  1. Esperar resultados de los partidos")
        print("  2. Actualizar closing_odds antes del partido")
        print("  3. Actualizar result y profit_loss después del partido")
        print("  4. Calcular ROI, Yield, CLV, Calibration")
        print("\n" + "="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
