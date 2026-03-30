#!/usr/bin/env python3
"""
Generar picks históricos para backtest por liga.

Este script:
1. Obtiene partidos finalizados de una liga específica
2. Consulta odds históricas de API-Football
3. Ejecuta el modelo sobre esos partidos
4. Genera picks como si se hubieran hecho en su momento
5. Calcula resultados con datos reales
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
import math

load_dotenv()

async def generate_historical_picks_by_league(
    league_name: str,
    start_date: str = "2025-07-01",
    end_date: str = None,
    limit: int = None,
    dry_run: bool = False
):
    """
    Generar picks históricos para una liga específica.
    
    Args:
        league_name: Nombre de la liga
        start_date: Fecha de inicio (YYYY-MM-DD)
        end_date: Fecha de fin (YYYY-MM-DD), None = hasta hoy
        limit: Límite de partidos a procesar, None = todos
        dry_run: Si True, solo muestra información sin generar picks
    """
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.api_client import APIClient
    from src.odds_extractor import OddsExtractor
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.prediction_models import MatchPredictionRequest
    from src.team_statistics_service import TeamStatisticsService
    from src.league_statistics_service import LeagueStatisticsService
    from src.rating_calculator import RatingCalculator
    from src.expected_goals_calculator import ExpectedGoalsCalculator
    from src.workflow.margin_remover import MarginRemover
    from src.pick_selector import PickSelector
    from sqlalchemy import text
    
    print(f"\n{'='*80}")
    print(f"GENERACIÓN DE PICKS HISTÓRICOS: {league_name}")
    print(f"{'='*80}\n")
    
    # Configuración
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    db = DatabaseManager(db_config)
    api_client = APIClient(api_config)
    
    try:
        await db.initialize()
        
        print(f"📅 Período: {start_date} a {end_date or 'hoy'}")
        print(f"🏆 Liga: {league_name}")
        print(f"📊 Límite: {limit or 'Sin límite'}")
        print(f"🔍 Modo: {'DRY RUN (solo análisis)' if dry_run else 'GENERACIÓN REAL'}\n")
        
        # PASO 1: Obtener partidos finalizados de la liga
        print(f"{'='*80}")
        print("PASO 1: OBTENIENDO PARTIDOS FINALIZADOS")
        print(f"{'='*80}\n")
        
        from datetime import datetime as dt
        
        where_clauses = [
            "m.status = 'FT'",
            "m.league_name = :league_name",
            "m.fecha >= :start_date"
        ]
        
        params = {
            'league_name': league_name,
            'start_date': dt.strptime(start_date, '%Y-%m-%d'),
            'limit': limit if limit else 999999
        }
        
        if end_date:
            where_clauses.append("m.fecha <= :end_date")
            params['end_date'] = dt.strptime(end_date, '%Y-%m-%d')
        
        where_clause = " AND ".join(where_clauses)
        
        query = text(f"""
            SELECT 
                m.id,
                m.external_id,
                m.home_team,
                m.away_team,
                m.league_name,
                m.league_id,
                m.fecha,
                m.home_goals,
                m.away_goals
            FROM matches m
            WHERE {where_clause}
            ORDER BY m.fecha ASC
            LIMIT :limit
        """)
        
        async with db._get_session() as session:
            result = await session.execute(query, params)
            matches = result.fetchall()
        
        print(f"✓ {len(matches)} partidos encontrados\n")
        
        if not matches:
            print("❌ No hay partidos para procesar")
            return
        
        if dry_run:
            print("🔍 DRY RUN: Mostrando primeros 5 partidos:")
            for i, match in enumerate(matches[:5], 1):
                print(f"   {i}. {match[2]} vs {match[3]} ({match[6].strftime('%Y-%m-%d')}) - {match[7]}-{match[8]}")
            print(f"\n✓ Total: {len(matches)} partidos")
            print("\nEjecuta sin --dry-run para generar picks reales")
            return
        
        # PASO 2: Obtener external_id de la liga
        async with db._get_session() as session:
            query = text("""
                SELECT external_id 
                FROM leagues 
                WHERE id = :league_id
            """)
            result = await session.execute(query, {'league_id': str(matches[0][5])})
            row = result.fetchone()
            
            if not row:
                print(f"❌ No se encontró external_id para la liga")
                return
            
            league_external_id = row[0]
        
        print(f"✓ Liga external_id: {league_external_id}\n")
        
        # PASO 3: Obtener odds históricas de API-Football
        print(f"{'='*80}")
        print("PASO 2: OBTENIENDO ODDS HISTÓRICAS")
        print(f"{'='*80}\n")
        
        print(f"Consultando odds de la liga {league_external_id} temporada 2025...")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': league_external_id,
                'season': 2025
            }
        )
        
        if not response.success or not response.data:
            print(f"❌ Error obteniendo odds: {response.error}")
            return
        
        odds_list = response.data.get('response', [])
        print(f"✓ {len(odds_list)} fixtures con odds obtenidos\n")
        
        # Mapear odds por external_id
        odds_by_fixture = {}
        for odds_data in odds_list:
            fixture_id = odds_data['fixture']['id']
            odds_by_fixture[fixture_id] = odds_data
        
        # PASO 4: Inicializar modelo xG
        print(f"{'='*80}")
        print("PASO 3: INICIALIZANDO MODELO xG")
        print(f"{'='*80}\n")
        
        team_stats_service = TeamStatisticsService(db)
        league_stats_service = LeagueStatisticsService(db)
        rating_calculator = RatingCalculator()
        xg_calculator = ExpectedGoalsCalculator()
        
        xg_engine = ExpectedGoalsEngine(
            team_stats_service,
            league_stats_service,
            rating_calculator,
            xg_calculator
        )
        
        margin_remover = MarginRemover()
        
        print("✓ Modelo xG inicializado\n")
        
        # PASO 5: Procesar partidos y generar picks
        print(f"{'='*80}")
        print("PASO 4: GENERANDO PICKS HISTÓRICOS")
        print(f"{'='*80}\n")
        
        all_value_bets = []
        matches_processed = 0
        matches_with_odds = 0
        matches_with_picks = 0
        
        for match in matches:
            match_id = match[0]
            external_id = match[1]
            home_team = match[2]
            away_team = match[3]
            league_id = match[5]
            match_date = match[6]
            home_goals = match[7]
            away_goals = match[8]
            
            matches_processed += 1
            
            # Verificar si hay odds para este partido
            if external_id not in odds_by_fixture:
                continue
            
            matches_with_odds += 1
            odds_data = odds_by_fixture[external_id]
            
            # Extraer cuotas de totales
            totals_odds = OddsExtractor.extract_totals_odds(odds_data)
            
            if not totals_odds:
                continue
            
            print(f"Procesando: {home_team} vs {away_team} ({match_date.strftime('%Y-%m-%d')})")
            
            try:
                # Calcular xG
                request = MatchPredictionRequest(
                    match_id=match_id,
                    home_team=home_team,
                    away_team=away_team,
                    league_id=league_id,
                    reference_date=match_date
                )
                
                xg_result = await xg_engine.calculate_expected_goals(request)
                
                if xg_result.expected_home_goals is None or xg_result.expected_away_goals is None:
                    print(f"  ⚠️  No se pudo calcular xG")
                    continue
                
                print(f"  xG: Home {xg_result.expected_home_goals:.2f}, Away {xg_result.expected_away_goals:.2f}")
                
                # Detectar value bets
                match_value_bets = []
                
                for odds in totals_odds:
                    lambda_total = xg_result.expected_home_goals + xg_result.expected_away_goals
                    
                    # Calcular probabilidades con Poisson
                    exp_neg_lambda = math.exp(-lambda_total)
                    p_under = 0.0
                    for k in range(int(odds['goal_line']) + 1):
                        pk = (lambda_total ** k / math.factorial(k)) * exp_neg_lambda
                        p_under += pk
                    p_over = 1.0 - p_under
                    
                    # Probabilidades del mercado
                    market_prob_over, market_prob_under = margin_remover.remove_margin(
                        odds['over_odds'], odds['under_odds']
                    )
                    
                    edge_over = p_over - market_prob_over
                    edge_under = p_under - market_prob_under
                    
                    # Detectar value bets (edge >= 5%)
                    if edge_over >= 0.05:
                        match_value_bets.append({
                            'match': f"{home_team} vs {away_team}",
                            'match_id': match_id,
                            'match_date': match_date,
                            'goal_line': odds['goal_line'],
                            'bet_type': 'OVER',
                            'odds': odds['over_odds'],
                            'model_prob': p_over,
                            'market_prob': market_prob_over,
                            'edge': edge_over,
                            'stake': 5000.0,
                            'xg_home': xg_result.expected_home_goals,
                            'xg_away': xg_result.expected_away_goals,
                            'bookmaker': odds['bookmaker'],
                            'home_goals': home_goals,
                            'away_goals': away_goals
                        })
                    elif edge_under >= 0.05:
                        match_value_bets.append({
                            'match': f"{home_team} vs {away_team}",
                            'match_id': match_id,
                            'match_date': match_date,
                            'goal_line': odds['goal_line'],
                            'bet_type': 'UNDER',
                            'odds': odds['under_odds'],
                            'model_prob': p_under,
                            'market_prob': market_prob_under,
                            'edge': edge_under,
                            'stake': 5000.0,
                            'xg_home': xg_result.expected_home_goals,
                            'xg_away': xg_result.expected_away_goals,
                            'bookmaker': odds['bookmaker'],
                            'home_goals': home_goals,
                            'away_goals': away_goals
                        })
                
                if match_value_bets:
                    # Seleccionar el mejor pick
                    best_picks = PickSelector.select_best_pick_per_match(match_value_bets)
                    
                    if best_picks:
                        pick = best_picks[0]
                        all_value_bets.append(pick)
                        matches_with_picks += 1
                        
                        print(f"  ✓ Pick: GL{pick['goal_line']} {pick['bet_type']} @ {pick['odds']} (Edge: {pick['edge']:.1%})")
                
            except Exception as e:
                print(f"  ✗ Error: {e}")
                continue
        
        print(f"\n{'='*80}")
        print("RESUMEN")
        print(f"{'='*80}\n")
        print(f"Partidos procesados: {matches_processed}")
        print(f"Partidos con odds: {matches_with_odds}")
        print(f"Partidos con picks: {matches_with_picks}")
        print(f"Total value bets detectados: {len(all_value_bets)}\n")
        
        if not all_value_bets:
            print("❌ No se generaron picks")
            return
        
        # PASO 6: Calcular resultados y guardar
        print(f"{'='*80}")
        print("PASO 5: CALCULANDO RESULTADOS Y GUARDANDO")
        print(f"{'='*80}\n")
        
        picks_saved = 0
        
        async with db._get_session() as session:
            for pick in all_value_bets:
                # Calcular resultado
                total_goals = pick['home_goals'] + pick['away_goals']
                
                if pick['bet_type'] == 'OVER':
                    result = 'won' if total_goals > pick['goal_line'] else 'lost'
                else:  # UNDER
                    result = 'won' if total_goals < pick['goal_line'] else 'lost'
                
                # Calcular profit/loss
                if result == 'won':
                    profit_loss = pick['stake'] * (pick['odds'] - 1)
                else:
                    profit_loss = -pick['stake']
                
                # Guardar en DB
                query = text("""
                    INSERT INTO value_picks (
                        match_id, home_team, away_team, competition, match_date,
                        goal_line, bet_type,
                        xg_home, xg_away, xg_total,
                        opening_odds, model_probability, market_probability,
                        edge, stake, result, profit_loss
                    ) VALUES (
                        :match_id, :home_team, :away_team, :competition, :match_date,
                        :goal_line, :bet_type,
                        :xg_home, :xg_away, :xg_total,
                        :opening_odds, :model_probability, :market_probability,
                        :edge, :stake, :result, :profit_loss
                    )
                    ON CONFLICT (match_id, goal_line, bet_type)
                    DO UPDATE SET
                        result = EXCLUDED.result,
                        profit_loss = EXCLUDED.profit_loss,
                        updated_at = CURRENT_TIMESTAMP
                """)
                
                match_parts = pick['match'].split(' vs ')
                xg_total = pick['xg_home'] + pick['xg_away']
                
                await session.execute(query, {
                    'match_id': str(pick['match_id']),
                    'home_team': match_parts[0],
                    'away_team': match_parts[1],
                    'competition': league_name,
                    'match_date': pick['match_date'],
                    'goal_line': pick['goal_line'],
                    'bet_type': pick['bet_type'].lower(),
                    'xg_home': pick['xg_home'],
                    'xg_away': pick['xg_away'],
                    'xg_total': xg_total,
                    'opening_odds': pick['odds'],
                    'model_probability': pick['model_prob'],
                    'market_probability': pick['market_prob'],
                    'edge': pick['edge'],
                    'stake': pick['stake'],
                    'result': result,
                    'profit_loss': profit_loss
                })
                
                picks_saved += 1
            
            await session.commit()
        
        print(f"✓ {picks_saved} picks guardados\n")
        
        # Resumen final
        won = len([p for p in all_value_bets if (p['home_goals'] + p['away_goals'] > p['goal_line'] and p['bet_type'] == 'OVER') or (p['home_goals'] + p['away_goals'] < p['goal_line'] and p['bet_type'] == 'UNDER')])
        hit_rate = won / len(all_value_bets) * 100 if all_value_bets else 0
        
        print(f"{'='*80}")
        print("RESULTADO FINAL")
        print(f"{'='*80}\n")
        print(f"Picks generados: {len(all_value_bets)}")
        print(f"Hit rate estimado: {hit_rate:.1f}%")
        print(f"\n✓ Picks históricos generados exitosamente\n")
        
    finally:
        await api_client.close()
        await db.close()

if __name__ == "__main__":
    import sys
    
    # Ligas disponibles
    AVAILABLE_LEAGUES = {
        'champions': 'UEFA Champions League',
        'europa': 'UEFA Europa League',
        'conference': 'UEFA Europa Conference League',
        'laliga': 'La Liga',
        'ligue1': 'Ligue 1',
        'brasileirao': 'Brasileirão Série A',
        'argentina': 'Liga Argentina',
        'chile': 'Primera División - Chile',
        'libertadores': 'Copa Libertadores',
        'sudamericana': 'Copa Sudamericana'
    }
    
    # Parámetros por defecto
    league_key = 'champions'
    start_date = "2025-07-01"
    end_date = None
    limit = None
    dry_run = '--dry-run' in sys.argv
    
    # Parsear argumentos
    if '--league' in sys.argv:
        idx = sys.argv.index('--league')
        league_key = sys.argv[idx + 1]
    
    if '--start' in sys.argv:
        idx = sys.argv.index('--start')
        start_date = sys.argv[idx + 1]
    
    if '--end' in sys.argv:
        idx = sys.argv.index('--end')
        end_date = sys.argv[idx + 1]
    
    if '--limit' in sys.argv:
        idx = sys.argv.index('--limit')
        limit = int(sys.argv[idx + 1])
    
    if league_key not in AVAILABLE_LEAGUES:
        print(f"\n❌ Liga '{league_key}' no disponible")
        print(f"\nLigas disponibles:")
        for key, name in AVAILABLE_LEAGUES.items():
            print(f"  --league {key:15} → {name}")
        print()
        sys.exit(1)
    
    league_name = AVAILABLE_LEAGUES[league_key]
    
    asyncio.run(generate_historical_picks_by_league(
        league_name=league_name,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        dry_run=dry_run
    ))
