"""
Recalcular value bets para hoy usando las líneas correctas (2.5 o 3.5).
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
import math

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import MatchORM, LeagueORM
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.prediction_models import MatchPredictionRequest
from sqlalchemy import select, and_


def calculate_poisson_over_line(lambda_total: float, goal_line: float) -> tuple:
    """
    Calcular P(over goal_line) y P(under goal_line) usando Poisson.
    """
    exp_neg_lambda = math.exp(-lambda_total)
    
    # Calcular P(0), P(1), P(2), ... hasta goal_line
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


async def main():
    """Recalcular con líneas correctas."""
    
    print("\n" + "="*80)
    print("RECALCULAR VALUE BETS CON LÍNEAS CORRECTAS")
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
        
        value_bets = []
        
        for match, league in matches:
            goal_line = float(match.goal_line) if match.goal_line else 2.5
            
            print(f"{'='*80}")
            print(f"📊 {match.home_team} vs {match.away_team}")
            print(f"{'='*80}\n")
            print(f"Línea de goles: Over/Under {goal_line}")
            print(f"Cuotas: Over {float(match.odds_over_25):.2f} / Under {float(match.odds_under_25):.2f}\n")
            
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
                print(f"✗ Error: {xg_result.error_message}\n")
                continue
            
            xg_total = xg_result.expected_home_goals + xg_result.expected_away_goals
            
            print(f"xG: {xg_result.expected_home_goals:.2f} - {xg_result.expected_away_goals:.2f}")
            print(f"xG Total: {xg_total:.2f}\n")
            
            # Calcular probabilidades para la línea correcta
            p_over, p_under = calculate_poisson_over_line(xg_total, goal_line)
            
            print(f"Probabilidades modelo:")
            print(f"  P(over {goal_line}): {p_over:.1%}")
            print(f"  P(under {goal_line}): {p_under:.1%}\n")
            
            # Margin removal
            fair_prob_over, fair_prob_under = remove_margin(
                float(match.odds_over_25),
                float(match.odds_under_25)
            )
            
            print(f"Probabilidades mercado (sin margen):")
            print(f"  P(over {goal_line}): {fair_prob_over:.1%}")
            print(f"  P(under {goal_line}): {fair_prob_under:.1%}\n")
            
            # Calcular edges
            edge_over = p_over - fair_prob_over
            edge_under = p_under - fair_prob_under
            
            print(f"Edges:")
            print(f"  Edge Over: {edge_over:.1%}")
            print(f"  Edge Under: {edge_under:.1%}\n")
            
            # Determinar si hay value
            min_edge = 0.05
            
            if edge_over >= min_edge and edge_over > edge_under:
                ev = (p_over * (float(match.odds_over_25) - 1)) - (1 - p_over)
                print(f"✅ VALUE BET: OVER {goal_line} @ {float(match.odds_over_25):.2f}")
                print(f"   Edge: {edge_over:.1%} | EV: {ev:.1%}")
                value_bets.append((match, 'OVER', edge_over, ev))
            elif edge_under >= min_edge and edge_under > edge_over:
                ev = (p_under * (float(match.odds_under_25) - 1)) - (1 - p_under)
                print(f"✅ VALUE BET: UNDER {goal_line} @ {float(match.odds_under_25):.2f}")
                print(f"   Edge: {edge_under:.1%} | EV: {ev:.1%}")
                value_bets.append((match, 'UNDER', edge_under, ev))
            else:
                print(f"❌ NO VALUE BET")
            
            print()
        
        print("="*80)
        print("RESUMEN FINAL")
        print("="*80 + "\n")
        
        if value_bets:
            print(f"🎯 {len(value_bets)} VALUE BETS ENCONTRADAS:\n")
            for i, (match, bet_type, edge, ev) in enumerate(value_bets, 1):
                goal_line = float(match.goal_line) if match.goal_line else 2.5
                odds = float(match.odds_over_25) if bet_type == 'OVER' else float(match.odds_under_25)
                print(f"{i}. {match.home_team} vs {match.away_team}")
                print(f"   {bet_type} {goal_line} @ {odds:.2f}")
                print(f"   Edge: {edge:.1%} | EV: {ev:.1%}")
                print()
        else:
            print("❌ No se encontraron value bets\n")
        
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
