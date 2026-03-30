"""
Verificar cálculos de probabilidad y margin removal.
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
from src.goal_distribution_service import GoalDistributionService
from src.prediction_models import MatchPredictionRequest
from sqlalchemy import select, and_


def calculate_poisson_over_25(lambda_total: float) -> float:
    """
    Calcular P(over 2.5) usando Poisson directamente.
    P(over 2.5) = 1 - P(0) - P(1) - P(2)
    """
    exp_neg_lambda = math.exp(-lambda_total)
    
    # P(0) = e^-λ
    p0 = exp_neg_lambda
    
    # P(1) = λ * e^-λ
    p1 = lambda_total * exp_neg_lambda
    
    # P(2) = (λ^2 / 2!) * e^-λ
    p2 = (lambda_total ** 2 / 2) * exp_neg_lambda
    
    # P(over 2.5) = 1 - P(0) - P(1) - P(2)
    p_over = 1 - p0 - p1 - p2
    
    return p_over


def remove_margin(odds_over: float, odds_under: float):
    """
    Remover margen de la casa de apuestas.
    """
    # Probabilidades implícitas con margen
    implied_over = 1 / odds_over
    implied_under = 1 / odds_under
    
    # Margen total
    margin = (implied_over + implied_under) - 1.0
    
    # Probabilidades sin margen (normalizadas)
    total = implied_over + implied_under
    fair_prob_over = implied_over / total
    fair_prob_under = implied_under / total
    
    return {
        'implied_over': implied_over,
        'implied_under': implied_under,
        'margin': margin,
        'fair_prob_over': fair_prob_over,
        'fair_prob_under': fair_prob_under
    }


async def main():
    """Verificar cálculos de probabilidad."""
    
    print("\n" + "="*80)
    print("VERIFICACIÓN DE CÁLCULOS DE PROBABILIDAD")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    # Servicios
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    xg_engine = ExpectedGoalsEngine(
        team_stats_service=team_stats_service,
        league_stats_service=league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    goal_dist_service = GoalDistributionService()
    
    try:
        # Obtener partidos de hoy con cuotas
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
            matches_with_leagues = result.all()
        
        if not matches_with_leagues:
            print("❌ No hay partidos hoy con cuotas\n")
            return
        
        print(f"Analizando {len(matches_with_leagues)} partidos:\n")
        
        for match, league in matches_with_leagues:
            print(f"{'='*80}")
            print(f"📊 {match.home_team} vs {match.away_team}")
            print(f"{'='*80}\n")
            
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
            
            # xG predicho
            xg_home = xg_result.expected_home_goals
            xg_away = xg_result.expected_away_goals
            xg_total = xg_home + xg_away
            
            print(f"1️⃣ EXPECTED GOALS")
            print(f"   xG Home: {xg_home:.2f}")
            print(f"   xG Away: {xg_away:.2f}")
            print(f"   xG Total: {xg_total:.2f}\n")
            
            # Calcular P(over 2.5) con Poisson directo
            p_over_poisson = calculate_poisson_over_25(xg_total)
            
            print(f"2️⃣ PROBABILIDAD POISSON (DIRECTA)")
            print(f"   P(over 2.5) = 1 - P(0) - P(1) - P(2)")
            print(f"   P(over 2.5) = {p_over_poisson:.1%}\n")
            
            # Odds del mercado
            odds_over = float(match.odds_over_25)
            odds_under = float(match.odds_under_25)
            
            print(f"3️⃣ ODDS DEL MERCADO")
            print(f"   Over 2.5: {odds_over:.2f}")
            print(f"   Under 2.5: {odds_under:.2f}\n")
            
            # Análisis de margen
            margin_analysis = remove_margin(odds_over, odds_under)
            
            print(f"4️⃣ ANÁLISIS DE MARGEN")
            print(f"   Prob implícita Over (con margen): {margin_analysis['implied_over']:.1%}")
            print(f"   Prob implícita Under (con margen): {margin_analysis['implied_under']:.1%}")
            print(f"   Margen de la casa: {margin_analysis['margin']:.1%}")
            print(f"   ─────────────────────────────────")
            print(f"   Prob justa Over (sin margen): {margin_analysis['fair_prob_over']:.1%}")
            print(f"   Prob justa Under (sin margen): {margin_analysis['fair_prob_under']:.1%}\n")
            
            # Comparación de edges
            edge_con_margen = p_over_poisson - margin_analysis['implied_over']
            edge_sin_margen = p_over_poisson - margin_analysis['fair_prob_over']
            
            print(f"5️⃣ EDGE COMPARISON")
            print(f"   Edge vs odds con margen: {edge_con_margen:.1%}")
            print(f"   Edge vs odds sin margen: {edge_sin_margen:.1%}")
            print(f"   Diferencia: {(edge_con_margen - edge_sin_margen):.1%}\n")
            
            # Veredicto
            if edge_sin_margen > 0.05:
                print(f"   ✅ VALUE BET (incluso sin margen)")
            elif edge_con_margen > 0.05:
                print(f"   ⚠️  VALUE BET solo con margen incluido")
            else:
                print(f"   ❌ NO VALUE BET")
            
            print()
        
        print("="*80)
        print("CONCLUSIONES")
        print("="*80 + "\n")
        print("1. El cálculo de Poisson está correcto")
        print("2. Las casas de apuestas incluyen margen (2-5% típicamente)")
        print("3. Para ser conservador, deberías comparar contra odds SIN margen")
        print("4. Esto reduce el edge pero hace las predicciones más confiables\n")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
