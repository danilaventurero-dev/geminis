"""
Demo script para detectar value bets con cuotas manuales.

Este script muestra cómo funciona el sistema de detección de value bets
usando cuotas de ejemplo para la jornada 26.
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
from src.value_models import MarketOdds
from src.value_bet_detector import ValueBetDetector, ValueBetReportGenerator
from src.logging_config import setup_logging, get_logger
from src.db_models import MatchORM
from sqlalchemy import select


# Cuotas de ejemplo para jornada 26 (aproximadas de mercado real)
# Formato: "equipo_local_vs_equipo_visitante": (odds_over_25, odds_under_25)
EXAMPLE_ODDS_JORNADA_26 = {
    "Real Valladolid CF_vs_UD Las Palmas": (1.90, 1.95),
    "Girona FC_vs_RC Celta de Vigo": (1.70, 2.20),
    "Rayo Vallecano de Madrid_vs_Sevilla FC": (1.85, 2.00),
    "Real Betis Balompié_vs_Real Madrid CF": (1.75, 2.10),
    "Club Atlético de Madrid_vs_Athletic Club": (2.05, 1.80),
    "CD Leganés_vs_Getafe CF": (2.20, 1.70),
    "FC Barcelona_vs_Real Sociedad de Fútbol": (1.80, 2.05),
    "RCD Mallorca_vs_Deportivo Alavés": (1.95, 1.90),
    "CA Osasuna_vs_Valencia CF": (1.75, 2.10),
    "Villarreal CF_vs_RCD Espanyol de Barcelona": (1.65, 2.30)
}


async def main():
    """Detectar value bets en jornada 26."""
    
    print("\n" + "="*80)
    print("DETECCIÓN DE VALUE BETS - DEMO")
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
    
    # Detector de value bets
    value_detector = ValueBetDetector(
        min_edge=0.05,  # 5% mínimo
        min_confidence=0.10  # 10% mínimo
    )
    
    try:
        # ID de La Liga 2024
        league_id = UUID("a704f427-9cb6-4b2a-8581-8722aa927e4f")
        jornada = 26
        
        print(f"1. Obteniendo partidos de la Jornada {jornada}...")
        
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
        
        print("2. Calculando predicciones y detectando value bets...\n")
        
        # Procesar cada partido
        value_bets = []
        
        for match in matches:
            # Buscar cuotas para este partido
            match_key = f"{match.home_team}_vs_{match.away_team}"
            
            if match_key not in EXAMPLE_ODDS_JORNADA_26:
                logger.warning(f"No odds found for {match_key}")
                continue
            
            odds_over, odds_under = EXAMPLE_ODDS_JORNADA_26[match_key]
            
            # Calcular predicción del modelo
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
            
            # Crear market odds
            market_odds = MarketOdds(
                match_id=match.id,
                market_type="over_under_25",
                odds_over=odds_over,
                odds_under=odds_under,
                bookmaker="Example",
                timestamp=datetime.utcnow()
            )
            
            # Detectar value bet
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
                value_bets.append(value_bet)
        
        # Ordenar por edge
        value_bets = value_detector.rank_by_edge(value_bets)
        
        # Generar reporte
        report = ValueBetReportGenerator.generate_console_report(value_bets)
        print(report)
        
        # Mostrar comparación con resultados reales
        if value_bets:
            print("="*80)
            print("VALIDACIÓN CON RESULTADOS REALES")
            print("="*80 + "\n")
            
            correct = 0
            total = len(value_bets)
            
            for vb in value_bets:
                # Buscar resultado real
                match = next(m for m in matches if m.id == vb.match_id)
                real_total = match.home_goals + match.away_goals
                real_result = "OVER" if real_total > 2.5 else "UNDER"
                
                correct_bet = (vb.recommended_market == real_result)
                if correct_bet:
                    correct += 1
                
                symbol = "✓" if correct_bet else "✗"
                
                print(f"{symbol} {vb.home_team} {match.home_goals}-{match.away_goals} {vb.away_team}")
                print(f"   Recomendación: {vb.recommended_market} @ {vb.recommended_odds} ({vb.recommended_stake}u)")
                print(f"   Real: {real_result} ({real_total} goles)")
                
                if correct_bet:
                    profit = (vb.recommended_odds - 1) * vb.recommended_stake
                    print(f"   Resultado: GANADA (+{profit:.2f}u)")
                else:
                    print(f"   Resultado: PERDIDA (-{vb.recommended_stake}u)")
                print()
            
            accuracy = (correct / total) * 100
            
            # Calcular ROI
            total_staked = sum(vb.recommended_stake for vb in value_bets)
            total_profit = 0
            
            for vb in value_bets:
                match = next(m for m in matches if m.id == vb.match_id)
                real_total = match.home_goals + match.away_goals
                real_result = "OVER" if real_total > 2.5 else "UNDER"
                
                if vb.recommended_market == real_result:
                    total_profit += (vb.recommended_odds - 1) * vb.recommended_stake
                else:
                    total_profit -= vb.recommended_stake
            
            roi = (total_profit / total_staked) * 100 if total_staked > 0 else 0
            
            print("="*80)
            print("RESUMEN DE RESULTADOS")
            print("="*80)
            print(f"Value bets apostadas: {total}")
            print(f"Aciertos: {correct}")
            print(f"Accuracy: {accuracy:.1f}%")
            print(f"Total apostado: {total_staked}u")
            print(f"Beneficio: {total_profit:+.2f}u")
            print(f"ROI: {roi:+.1f}%")
            print("="*80 + "\n")
            
            if roi > 0:
                print("🎯 ¡Sistema rentable! El modelo detectó value correctamente.")
            else:
                print("⚠️  Pérdidas en esta jornada. Recuerda: se necesitan 100+ apuestas para validar.")
            print()
        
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
