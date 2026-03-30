"""
Detectar value bets en TODAS las ligas disponibles.

Este script reemplazará el comando detect-value en main.py
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
from uuid import uuid4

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
from src.the_odds_api_client import TheOddsAPIClient
from src.value_bet_detector import ValueBetDetector
from src.value_models import MarketOdds
from src.prediction_models import MatchPredictionRequest
from src.db_models import LeagueORM, MatchORM, ValueBetORM
from src.logging_config import setup_logging, get_logger
from sqlalchemy import select, and_


# Mapeo de ligas en BD a sports en The Odds API
LEAGUE_MAPPING = {
    2014: 'soccer_spain_la_liga',          # La Liga
    2021: 'soccer_epl',                     # Premier League
    2002: 'soccer_germany_bundesliga',      # Bundesliga
    2019: 'soccer_italy_serie_a',           # Serie A
    2015: 'soccer_france_ligue_one',        # Ligue 1
    2001: 'soccer_uefa_champs_league',      # Champions League
    2146: 'soccer_uefa_europa_league',      # Europa League
}


async def process_league(
    league,
    odds_client,
    db_manager,
    xg_engine,
    sim_engine,
    value_detector
):
    """Procesar una liga específica."""
    
    external_id = league.external_id
    sport_key = LEAGUE_MAPPING.get(external_id)
    
    if not sport_key:
        return []
    
    print(f"\n{'─'*80}")
    print(f"📊 {league.name} ({league.country})")
    print(f"{'─'*80}\n")
    
    # Obtener cuotas de The Odds API
    print(f"Obteniendo cuotas de {league.name}...")
    try:
        events = await odds_client.get_odds(sport=sport_key, markets="totals")
        print(f"✓ {len(events)} eventos con cuotas\n")
    except Exception as e:
        print(f"✗ Error obteniendo cuotas: {e}\n")
        return []
    
    if not events:
        print("No hay partidos con cuotas disponibles\n")
        return []
    
    # Obtener partidos próximos de esta liga
    async with db_manager._get_session() as session:
        stmt = select(MatchORM).where(
            and_(
                MatchORM.league_id == league.id,
                MatchORM.status == 'NS'
            )
        )
        result = await session.execute(stmt)
        upcoming_matches = result.scalars().all()
    
    if not upcoming_matches:
        print("No hay partidos próximos en BD\n")
        return []
    
    print(f"Partidos próximos en BD: {len(upcoming_matches)}")
    
    # Procesar cada evento de The Odds API
    value_bets = []
    processed = 0
    matches_with_api_odds = set()
    
    for event in events:
        odds_data = odds_client.extract_over_under_odds(event)
        if not odds_data:
            continue
        
        # Buscar partido en BD
        match = None
        for m in upcoming_matches:
            if odds_client.match_event_to_teams(event, m.home_team, m.away_team):
                match = m
                matches_with_api_odds.add(match.id)
                break
        
        if not match:
            continue
        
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
                continue
            
            sim_result = await sim_engine.simulate_match(xg_result)
            if sim_result.error_message:
                continue
        except Exception as e:
            print(f"✗ Error calculando {match.home_team} vs {match.away_team}: {e}")
            continue
        
        # Detectar value bet
        market_odds = MarketOdds(
            match_id=match.id,
            market_type="over_under_25",
            odds_over=odds_data['odds_over_25'],
            odds_under=odds_data['odds_under_25'],
            bookmaker=odds_data['bookmaker'],
            timestamp=datetime.utcnow()
        )
        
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
            value_bets.append((value_bet, match, market_odds))
        
        processed += 1
    
    # Procesar partidos con cuotas en BD (no encontradas en API)
    for match in upcoming_matches:
        if match.id in matches_with_api_odds:
            continue  # Ya procesado con cuotas de API
        
        # Verificar si tiene cuotas en BD
        if not match.odds_over_25 or not match.odds_under_25:
            continue
        
        print(f"Usando cuotas de BD: {match.home_team} vs {match.away_team}")
        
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
                continue
            
            sim_result = await sim_engine.simulate_match(xg_result)
            if sim_result.error_message:
                continue
        except Exception as e:
            print(f"✗ Error calculando {match.home_team} vs {match.away_team}: {e}")
            continue
        
        # Detectar value bet con cuotas de BD
        market_odds = MarketOdds(
            match_id=match.id,
            market_type="over_under_25",
            odds_over=match.odds_over_25,
            odds_under=match.odds_under_25,
            bookmaker='Manual',
            timestamp=match.odds_timestamp or datetime.utcnow()
        )
        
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
            value_bets.append((value_bet, match, market_odds))
        
        processed += 1
    
    print(f"✓ Procesados: {processed} partidos")
    if value_bets:
        print(f"🎯 Value bets encontradas: {len(value_bets)}")
    
    return value_bets


async def main():
    """Detectar value bets en todas las ligas."""
    
    THE_ODDS_API_KEY = "2c4c3aa7d4c514d6d4c64b6ed1f9c83c"
    SEASON = 2025
    
    print("\n" + "="*80)
    print("DETECCIÓN DE VALUE BETS - TODAS LAS LIGAS")
    print("="*80)
    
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
    
    odds_client = TheOddsAPIClient(THE_ODDS_API_KEY)
    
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
    value_detector = ValueBetDetector(min_edge=0.05, min_confidence=0.10)
    
    try:
        # Obtener todas las ligas de la temporada actual
        async with db_manager._get_session() as session:
            stmt = select(LeagueORM).where(
                LeagueORM.season == SEASON,
                LeagueORM.external_id.in_(list(LEAGUE_MAPPING.keys()))
            ).order_by(LeagueORM.name)
            
            result = await session.execute(stmt)
            leagues = result.scalars().all()
        
        if not leagues:
            print("\n✗ No hay ligas sincronizadas para la temporada 2025-2026")
            print("  Ejecuta: py scripts/sync_all_leagues_for_champions.py\n")
            return
        
        print(f"\nLigas disponibles: {len(leagues)}")
        for league in leagues:
            print(f"  • {league.name} ({league.country})")
        
        # Procesar cada liga
        all_value_bets = []
        
        for league in leagues:
            league_value_bets = await process_league(
                league,
                odds_client,
                db_manager,
                xg_engine,
                sim_engine,
                value_detector
            )
            all_value_bets.extend(league_value_bets)
        
        # Guardar value bets en BD
        if all_value_bets:
            print("\n" + "="*80)
            print(f"💾 GUARDANDO {len(all_value_bets)} VALUE BETS EN BD")
            print("="*80 + "\n")
            
            async with db_manager._get_session() as session:
                for value_bet, match, market_odds in all_value_bets:
                    value_bet_orm = ValueBetORM(
                        id=uuid4(),
                        match_id=match.id,
                        home_team=match.home_team,
                        away_team=match.away_team,
                        match_date=match.fecha,
                        market_type="over_under_25",
                        bet_type=value_bet.recommended_market,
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
            
            print("✓ Value bets guardadas\n")
        
        # Mostrar resumen
        print("\n" + "="*80)
        print("RESUMEN FINAL")
        print("="*80 + "\n")
        
        if all_value_bets:
            print(f"🎯 VALUE BETS DETECTADAS: {len(all_value_bets)}\n")
            
            # Ordenar por edge
            all_value_bets.sort(key=lambda x: x[0].edge_over if x[0].recommended_market == "OVER" else x[0].edge_under, reverse=True)
            
            for i, (vb, match, _) in enumerate(all_value_bets, 1):
                edge = vb.edge_over if vb.recommended_market == "OVER" else vb.edge_under
                emoji = "🔥" if edge >= 0.15 else "⭐" if edge >= 0.10 else "👍"
                
                print(f"{emoji} #{i} {vb.home_team} vs {vb.away_team}")
                print(f"   {match.league_name}")
                print(f"   {vb.match_date.strftime('%Y-%m-%d %H:%M')} UTC")
                print(f"   {vb.recommended_market} @ {vb.recommended_odds:.2f}")
                print(f"   Edge: {edge*100:.1f}% | EV: {vb.expected_value*100:.1f}% | Stake: {vb.recommended_stake}u")
                print()
        else:
            print("No se detectaron value bets\n")
        
        # Mostrar cuota API
        quota = odds_client.get_quota_info()
        print("="*80)
        print(f"API Requests: {quota['requests_used']} usados | {quota['requests_remaining']} restantes")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()
        await odds_client.close()


if __name__ == '__main__':
    asyncio.run(main())
