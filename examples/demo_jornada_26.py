"""
Demo: Simulación de la Jornada 26 de La Liga con datos de ejemplo.

Este script crea datos de ejemplo para demostrar la funcionalidad de simulación
cuando no hay datos reales disponibles de la API.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta
from uuid import uuid4

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.models import League, Match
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


# Datos de ejemplo de la Jornada 26 de La Liga
JORNADA_26_MATCHES = [
    {"home": "Real Madrid", "away": "Barcelona", "date": "2026-03-07 20:00:00"},
    {"home": "Atlético Madrid", "away": "Sevilla", "date": "2026-03-07 18:30:00"},
    {"home": "Real Sociedad", "away": "Athletic Bilbao", "date": "2026-03-07 16:15:00"},
    {"home": "Valencia", "away": "Villarreal", "date": "2026-03-08 14:00:00"},
    {"home": "Real Betis", "away": "Getafe", "date": "2026-03-08 16:15:00"},
]

# Datos históricos de ejemplo para calcular estadísticas
HISTORICAL_MATCHES = [
    # Jornada 25 (ejemplo)
    {"home": "Barcelona", "away": "Getafe", "home_goals": 3, "away_goals": 1, "home_xg": 2.8, "away_xg": 0.9, "round": 25},
    {"home": "Real Madrid", "away": "Valencia", "home_goals": 2, "away_goals": 0, "home_xg": 2.3, "away_xg": 0.7, "round": 25},
    {"home": "Sevilla", "away": "Real Sociedad", "home_goals": 1, "away_goals": 1, "home_xg": 1.5, "away_xg": 1.4, "round": 25},
    {"home": "Athletic Bilbao", "away": "Atlético Madrid", "home_goals": 0, "away_goals": 2, "home_xg": 0.8, "away_xg": 2.1, "round": 25},
    {"home": "Villarreal", "away": "Real Betis", "home_goals": 2, "away_goals": 2, "home_xg": 1.9, "away_xg": 1.8, "round": 25},
    
    # Jornada 24 (ejemplo)
    {"home": "Real Madrid", "away": "Sevilla", "home_goals": 3, "away_goals": 0, "home_xg": 2.9, "away_xg": 0.6, "round": 24},
    {"home": "Barcelona", "away": "Atlético Madrid", "home_goals": 2, "away_goals": 1, "home_xg": 2.4, "away_xg": 1.3, "round": 24},
    {"home": "Real Sociedad", "away": "Valencia", "home_goals": 1, "away_goals": 0, "home_xg": 1.6, "away_xg": 0.9, "round": 24},
    {"home": "Getafe", "away": "Villarreal", "home_goals": 0, "away_goals": 1, "home_xg": 0.7, "away_xg": 1.5, "round": 24},
    {"home": "Real Betis", "away": "Athletic Bilbao", "home_goals": 2, "away_goals": 2, "home_xg": 1.8, "away_xg": 1.7, "round": 24},
]


async def main():
    """Ejecutar demo de simulación de Jornada 26."""
    
    print("\n" + "="*80)
    print("DEMO: SIMULACIÓN DE LA JORNADA 26 DE LA LIGA")
    print("="*80 + "\n")
    
    # Load configuration
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    
    # Initialize database
    print("Inicializando base de datos...")
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    print("✓ Base de datos conectada\n")
    
    # Create La Liga 2024 if not exists
    print("-" * 80)
    print("PASO 1: Verificando liga en base de datos")
    print("-" * 80)
    
    league_id = uuid4()
    league = League(
        id=league_id,
        external_id=140,
        name="La Liga",
        country="Spain",
        season=2024,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    try:
        await db_manager.save_league(league)
        print(f"✓ Liga creada: {league.name} (Season {league.season})")
        print(f"  ID: {league.id}\n")
    except Exception as e:
        print(f"Liga ya existe o error: {e}\n")
    
    # Insert historical matches for statistics
    print("-" * 80)
    print("PASO 2: Insertando partidos históricos para estadísticas")
    print("-" * 80)
    
    base_date = datetime(2026, 2, 15)  # Fecha base para partidos históricos
    
    for i, match_data in enumerate(HISTORICAL_MATCHES):
        match = Match(
            id=uuid4(),
            external_id=1000 + i,
            league_id=league_id,
            league_name="La Liga",
            fecha=base_date + timedelta(days=i),
            home_team=match_data["home"],
            away_team=match_data["away"],
            status="FT",  # Finished
            home_goals=match_data["home_goals"],
            away_goals=match_data["away_goals"],
            home_xg=match_data["home_xg"],
            away_xg=match_data["away_xg"],
            round=match_data["round"],
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        try:
            await db_manager.save_match(match)
        except Exception as e:
            pass  # Ya existe
    
    print(f"✓ {len(HISTORICAL_MATCHES)} partidos históricos insertados\n")
    
    # Create Jornada 26 matches (not started)
    print("-" * 80)
    print("PASO 3: Creando partidos de la Jornada 26")
    print("-" * 80)
    
    jornada_26_ids = []
    for i, match_data in enumerate(JORNADA_26_MATCHES):
        match_date = datetime.strptime(match_data["date"], "%Y-%m-%d %H:%M:%S")
        match = Match(
            id=uuid4(),
            external_id=2000 + i,
            league_id=league_id,
            league_name="La Liga",
            fecha=match_date,
            home_team=match_data["home"],
            away_team=match_data["away"],
            status="NS",  # Not Started
            round=26,
            home_goals=None,
            away_goals=None,
            home_xg=None,
            away_xg=None,
            odds_over_25=None,
            odds_under_25=None,
            odds_timestamp=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        try:
            await db_manager.save_match(match)
            jornada_26_ids.append(match.id)
            print(f"✓ {match.home_team} vs {match.away_team}")
        except Exception as e:
            print(f"✗ Error: {e}")
    
    print(f"\n✓ {len(JORNADA_26_MATCHES)} partidos de Jornada 26 creados\n")
    
    # Initialize prediction services
    print("-" * 80)
    print("PASO 4: Calculando expected goals con datos históricos")
    print("-" * 80)
    
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    xg_engine = ExpectedGoalsEngine(
        team_stats_service,
        league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    # Reference date: 1 day before Jornada 26
    reference_date = datetime(2026, 3, 6, 12, 0, 0)
    
    # Calculate xG for all Jornada 26 matches
    xg_requests = []
    for match_id in jornada_26_ids:
        # Get match details
        async with db_manager._get_session() as session:
            from sqlalchemy import select
            from src.db_models import MatchORM
            stmt = select(MatchORM).where(MatchORM.id == match_id)
            result = await session.execute(stmt)
            match_orm = result.scalar_one()
            
            xg_requests.append(
                MatchPredictionRequest(
                    match_id=match_id,
                    home_team=match_orm.home_team,
                    away_team=match_orm.away_team,
                    league_id=league_id,
                    reference_date=reference_date
                )
            )
    
    xg_results = await xg_engine.calculate_batch(xg_requests)
    
    success_count = sum(1 for r in xg_results if r.error_message is None and r.expected_home_goals is not None)
    print(f"✓ Calculado xG para {success_count}/{len(xg_results)} partidos\n")
    
    # Initialize simulation services
    print("-" * 80)
    print("PASO 5: Simulando partidos de la Jornada 26")
    print("-" * 80)
    
    goal_dist_service = GoalDistributionService()
    score_matrix_builder = ScoreMatrixBuilder()
    market_aggregator = MarketProbabilityAggregator()
    
    sim_engine = MatchSimulationEngine(
        goal_dist_service,
        score_matrix_builder,
        market_aggregator,
        db_manager
    )
    
    sim_results = await sim_engine.simulate_batch(xg_results)
    
    success_count = sum(1 for r in sim_results if r.error_message is None)
    print(f"✓ Simulados {success_count}/{len(sim_results)} partidos\n")
    
    # Display results
    print("=" * 80)
    print("RESULTADOS: PREDICCIONES PARA LA JORNADA 26")
    print("=" * 80 + "\n")
    
    for i, result in enumerate(sim_results):
        req = xg_requests[i]
        
        if result.error_message or result.expected_home_goals == 0.0:
            print(f"✗ {req.home_team} vs {req.away_team}")
            print(f"   No se pudo calcular (datos insuficientes)\n")
            continue
        
        print(f"⚽ {req.home_team} vs {req.away_team}")
        print(f"   Expected Goals: {result.expected_home_goals:.2f} - {result.expected_away_goals:.2f}")
        print(f"   1X2: Local {result.prob_home_win*100:.1f}% | Empate {result.prob_draw*100:.1f}% | Visitante {result.prob_away_win*100:.1f}%")
        print(f"   Over/Under 2.5: {result.prob_over_25*100:.1f}% over | {result.prob_under_25*100:.1f}% under")
        print(f"   BTTS: {result.prob_btts_yes*100:.1f}% ambos marcan | {result.prob_btts_no*100:.1f}% no")
        
        # Most likely scores
        print(f"   Resultados más probables:")
        for j, (score, prob) in enumerate(result.top_10_scores[:3], 1):
            print(f"     {j}. {score} ({prob*100:.1f}%)")
        print()
    
    print("=" * 80)
    print("DEMO COMPLETADO")
    print("=" * 80)
    print("\nNota: Este es un demo con datos de ejemplo.")
    print("Para usar datos reales, sincroniza partidos desde la API con:")
    print("  py main.py sync-matches --league-id 140 --season 2024 --from-date 2024-08-01")
    print()
    
    await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nDemo interrumpido por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error inesperado: {e}")
        import traceback
        traceback.print_exc()
