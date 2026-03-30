"""
Script para detectar value bets usando cuotas en vivo de The Odds API.

Este script obtiene cuotas actuales del mercado y las compara con
las predicciones del modelo para identificar value bets.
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
from src.the_odds_api_client import TheOddsAPIClient
from src.logging_config import setup_logging, get_logger
from src.db_models import MatchORM, ValueBetORM
from sqlalchemy import select
from uuid import uuid4


async def main():
    """Detectar value bets con cuotas en vivo."""
    
    print("\n" + "="*80)
    print("DETECCIÓN DE VALUE BETS - CUOTAS EN VIVO")
    print("="*80 + "\n")
    
    # Solicitar API key
    api_key = input("Ingresa tu API key de The Odds API: ").strip()
    
    if not api_key:
        print("\n✗ API key requerida")
        print("\nPasos para obtener una API key gratuita:")
        print("1. Ir a https://the-odds-api.com/")
        print("2. Click en 'Get API Key'")
        print("3. Crear cuenta (email + contraseña)")
        print("4. Confirmar email")
        print("5. Copiar API key del dashboard")
        print("\n✅ Tier gratuito: 500 requests/mes\n")
        return
    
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
    
    # Cliente de The Odds API
    odds_client = TheOddsAPIClient(api_key)
    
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
        # ID de La Liga 2025-2026 (temporada actual)
        # Obtener el league_id de la temporada 2025
        async with db_manager._get_session() as session:
            from sqlalchemy import select
            from src.db_models import LeagueORM
            
            stmt = select(LeagueORM).where(
                LeagueORM.external_id == 2014,
                LeagueORM.season == 2025
            )
            result = await session.execute(stmt)
            league = result.scalar_one_or_none()
            
            if not league:
                print("✗ No se encontró la liga La Liga 2025-2026 en la base de datos")
                print("  Ejecuta primero: py scripts/sync_future_matches.py\n")
                return
            
            league_id = league.id
            print(f"✓ Liga encontrada: {league.name} {league.season}-{league.season+1}")
            print(f"  ID: {league_id}\n")
        
        print("1. Obteniendo partidos próximos de La Liga desde The Odds API...")
        
        # Obtener eventos con cuotas
        events = await odds_client.get_odds(
            sport="soccer_spain_la_liga",
            markets="totals"
        )
        
        if not events:
            print("   ✗ No se encontraron partidos próximos")
            print("\n   Esto puede significar que:")
            print("   - No hay partidos programados en los próximos días")
            print("   - La API key es inválida")
            print("   - Se agotó la cuota mensual")
            
            # Mostrar cuota
            quota = odds_client.get_quota_info()
            print(f"\n   Requests usados: {quota['requests_used']}")
            if quota['requests_remaining'] is not None:
                print(f"   Requests restantes: {quota['requests_remaining']}")
            print()
            return
        
        print(f"   ✓ Encontrados {len(events)} partidos con cuotas\n")
        
        print("2. Calculando predicciones y detectando value bets...\n")
        
        # Procesar cada evento
        value_bets = []
        processed = 0
        skipped = 0
        
        for event in events:
            home_team_api = event['home_team']
            away_team_api = event['away_team']
            
            # Extraer cuotas Over/Under 2.5
            odds_data = odds_client.extract_over_under_odds(event)
            
            if not odds_data:
                logger.warning(f"No Over/Under 2.5 odds for {home_team_api} vs {away_team_api}")
                skipped += 1
                continue
            
            # Buscar partido en nuestra base de datos
            # Intentar match por nombre de equipos
            async with db_manager._get_session() as session:
                # Buscar partidos próximos (status NS)
                stmt = select(MatchORM).where(
                    MatchORM.league_id == league_id,
                    MatchORM.status == 'NS'
                )
                
                result = await session.execute(stmt)
                upcoming_matches = result.scalars().all()
            
            # Intentar hacer match con nuestros equipos
            match = None
            for m in upcoming_matches:
                if odds_client.match_event_to_teams(event, m.home_team, m.away_team):
                    match = m
                    break
            
            if not match:
                logger.info(f"Match not in database: {home_team_api} vs {away_team_api}")
                skipped += 1
                continue
            
            # Calcular predicción del modelo
            request = MatchPredictionRequest(
                match_id=match.id,
                home_team=match.home_team,
                away_team=match.away_team,
                league_id=match.league_id,
                reference_date=datetime.utcnow()
            )
            
            # Calcular xG
            xg_result = await xg_engine.calculate_expected_goals(request)
            
            if xg_result.error_message or xg_result.expected_home_goals is None:
                logger.warning(f"Cannot calculate xG for {match.home_team} vs {match.away_team}")
                skipped += 1
                continue
            
            # Simular partido
            sim_result = await sim_engine.simulate_match(xg_result)
            
            if sim_result.error_message:
                logger.warning(f"Cannot simulate {match.home_team} vs {match.away_team}")
                skipped += 1
                continue
            
            # Crear market odds
            market_odds = MarketOdds(
                match_id=match.id,
                market_type="over_under_25",
                odds_over=odds_data['odds_over_25'],
                odds_under=odds_data['odds_under_25'],
                bookmaker=odds_data['bookmaker'],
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
                
                # Guardar en base de datos
                async with db_manager._get_session() as session:
                    value_bet_orm = ValueBetORM(
                        id=uuid4(),
                        match_id=match.id,
                        home_team=match.home_team,
                        away_team=match.away_team,
                        match_date=match.fecha,
                        market_type="over_under_25",
                        bet_type=value_bet.recommended_market,  # "OVER" or "UNDER"
                        expected_home_goals=float(value_bet.expected_home_goals),
                        expected_away_goals=float(value_bet.expected_away_goals),
                        model_probability=float(value_bet.model_prob_over if value_bet.recommended_market == "OVER" else value_bet.model_prob_under),
                        confidence=float(value_bet.confidence),
                        market_odds=float(value_bet.recommended_odds),
                        implied_probability=float(value_bet.implied_prob_over if value_bet.recommended_market == "OVER" else value_bet.implied_prob_under),
                        bookmaker=market_odds.bookmaker,
                        edge=float(value_bet.edge_over if value_bet.recommended_market == "OVER" else value_bet.edge_under),
                        expected_value=float(value_bet.expected_value),
                        recommended_stake=value_bet.recommended_stake,
                        actual_result='PENDING',
                        odds_timestamp=market_odds.timestamp
                    )
                    session.add(value_bet_orm)
                    await session.commit()
                    logger.info(f"Value bet saved to database: {match.home_team} vs {match.away_team}")
            
            processed += 1
        
        print(f"   ✓ Procesados: {processed} partidos")
        print(f"   ⚠️  Omitidos: {skipped} partidos")
        print()
        
        # Ordenar por edge
        value_bets = value_detector.rank_by_edge(value_bets)
        
        # Generar reporte
        report = ValueBetReportGenerator.generate_console_report(value_bets)
        print(report)
        
        # Mostrar cuota de API
        quota = odds_client.get_quota_info()
        print("="*80)
        print("CUOTA DE API")
        print("="*80)
        print(f"Requests usados en esta sesión: {quota['requests_used']}")
        if quota['requests_remaining'] is not None:
            print(f"Requests restantes este mes: {quota['requests_remaining']}")
        print("="*80 + "\n")
        
        if value_bets:
            print("💡 SIGUIENTE PASO:")
            print("   Guarda estas value bets y espera a que se jueguen los partidos")
            print("   para validar el modelo y calcular CLV (Closing Line Value).\n")
        
    finally:
        await odds_client.close()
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
