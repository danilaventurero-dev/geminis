#!/usr/bin/env python3
"""
Workflow completo con modelo xG REAL - Versión de producción.
"""

import asyncio
import os
from datetime import date, datetime
from dotenv import load_dotenv

load_dotenv()

async def run_complete_workflow_with_model(high_confidence_only: bool = False):
    """
    Ejecutar workflow completo con modelo xG real.
    
    Args:
        high_confidence_only: Si True, solo procesa ligas con ≥50 partidos históricos finalizados
                             en la temporada actual (2025-2026). Por defecto False.
    """
    import math
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.workflow.match_retriever import MatchRetriever
    from src.workflow.models import OddsData
    from src.workflow.margin_remover import MarginRemover
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.prediction_models import MatchPredictionRequest
    from src.timezone_utils import get_chile_today, format_chile_time, get_current_chile_offset
    from sqlalchemy import text
    
    # Función Poisson simple
    def calculate_poisson_over_line(lambda_total: float, goal_line: float) -> tuple:
        """Calcular P(over) y P(under) para cualquier línea."""
        exp_neg_lambda = math.exp(-lambda_total)
        p_under = 0.0
        for k in range(int(goal_line) + 1):
            pk = (lambda_total ** k / math.factorial(k)) * exp_neg_lambda
            p_under += pk
        p_over = 1.0 - p_under
        return p_over, p_under
    
    # Configuración de base de datos
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    
    try:
        await db.initialize()
        
        # Obtener fecha actual en Chile
        today_chile = get_chile_today()
        chile_offset = get_current_chile_offset()
        
        print(f"\n{'='*80}")
        print(f"WORKFLOW COMPLETO CON MODELO xG REAL - {today_chile} ({chile_offset})")
        if high_confidence_only:
            print("MODO: Alta Confianza (solo ligas con ≥50 partidos históricos)")
        print(f"{'='*80}\n")
        
        # PASO 1: Obtener ligas con suficientes datos si está en modo alta confianza
        async with db._get_session() as session:
            if high_confidence_only:
                # Filtrar solo ligas con suficientes datos históricos
                query = text("""
                    SELECT DISTINCT m.league_name
                    FROM matches m
                    WHERE m.status = 'NS'
                    AND EXISTS (
                        SELECT 1
                        FROM matches m2
                        WHERE m2.league_name = m.league_name
                        AND m2.status = 'FT'
                        AND m2.fecha >= '2025-07-01'
                        GROUP BY m2.league_name
                        HAVING COUNT(*) >= 50
                    )
                """)
                result = await session.execute(query)
                synced_competitions = [row[0] for row in result.fetchall()]
                
                if synced_competitions:
                    print(f"✓ Ligas con alta confianza: {', '.join(synced_competitions)}\n")
                else:
                    print("❌ No hay ligas con suficientes datos históricos para hoy")
                    return
            else:
                # Obtener todas las ligas con partidos
                query = text("""
                    SELECT DISTINCT league_name 
                    FROM matches 
                    WHERE status = 'NS'
                """)
                result = await session.execute(query)
                synced_competitions = [row[0] for row in result.fetchall()]
                
                if not synced_competitions:
                    print("❌ No hay ligas con partidos para hoy")
                    return
                
                print(f"Ligas detectadas: {', '.join(synced_competitions)}\n")
        
        retriever = MatchRetriever(db, synced_competitions)
        matches = await retriever.get_todays_matches()
        
        if not matches:
            print("❌ No hay partidos para hoy")
            return
        
        print(f"Partidos encontrados: {len(matches)}\n")
        
        # PASO 2: Verificar cuotas existentes y pedir las faltantes
        all_odds = []
        
        print(f"{'='*80}")
        print("VERIFICANDO CUOTAS EN BASE DE DATOS")
        print(f"{'='*80}\n")
        
        # Verificar cuotas existentes para cada partido
        async with db._get_session() as session:
            for match in matches:
                query = text("""
                    SELECT goal_line, over_odds, under_odds, fetched_at
                    FROM odds_data
                    WHERE match_id = :match_id
                    AND odds_type = 'opening'
                    ORDER BY goal_line
                """)
                
                result = await session.execute(query, {'match_id': str(match.match_id)})
                existing_odds = result.fetchall()
                
                if existing_odds:
                    print(f"✓ {match.home_team} vs {match.away_team}: {len(existing_odds)} cuota(s) encontrada(s)")
                    for row in existing_odds:
                        odds = OddsData(
                            match_id=str(match.match_id),
                            goal_line=float(row[0]),
                            over_odds=float(row[1]),
                            under_odds=float(row[2]),
                            bookmaker='Manual',
                            odds_type='opening',
                            fetched_at=row[3]
                        )
                        all_odds.append(odds)
                        print(f"  - GL{row[0]}: Over {row[1]} / Under {row[2]}")
        
        print()
        
        # Pedir cuotas solo para partidos sin cuotas
        matches_without_odds = []
        for match in matches:
            match_has_odds = any(odds.match_id == str(match.match_id) for odds in all_odds)
            if not match_has_odds:
                matches_without_odds.append(match)
        
        if matches_without_odds:
            print(f"{'='*80}")
            print(f"INGRESANDO CUOTAS FALTANTES ({len(matches_without_odds)} partidos)")
            print(f"{'='*80}\n")
            print("💡 Tip: Escribe 'skip' o 's' para saltear un partido sin cuotas\n")
            
            # Agrupar partidos por competición
            matches_by_competition = {}
            for match in matches_without_odds:
                comp = match.competition
                if comp not in matches_by_competition:
                    matches_by_competition[comp] = []
                matches_by_competition[comp].append(match)
            
            # Procesar por competición
            for comp_idx, (competition, comp_matches) in enumerate(matches_by_competition.items(), 1):
                print(f"\n{'='*80}")
                print(f"COMPETICIÓN {comp_idx}/{len(matches_by_competition)}: {competition}")
                print(f"{'='*80}")
                print(f"{len(comp_matches)} partido(s) sin cuotas\n")
                
                # Preguntar si quiere saltear toda la competición
                skip_comp = input(f"¿Ingresar cuotas para {competition}? (Enter=sí, skip/s=no): ").strip().lower()
                
                if skip_comp in ('skip', 's'):
                    print(f"⏭️  Competición {competition} salteada\n")
                    continue
                
                # Procesar partidos de esta competición
                for i, match in enumerate(comp_matches, 1):
                    print(f"\n{'-'*80}")
                    print(f"PARTIDO {i}/{len(comp_matches)} - {competition}")
                    print(f"{'-'*80}")
                    print(f"{match.home_team} vs {match.away_team}")
                    print(f"Hora Chile: {format_chile_time(match.kickoff_time)}")
                    print(f"Match ID: {match.match_id}")
                    print()
                    
                    # Preguntar si quiere saltear este partido específico
                    skip_input = input("¿Ingresar cuotas para este partido? (Enter=sí, skip/s=no): ").strip().lower()
                    
                    if skip_input in ('skip', 's'):
                        print("⏭️  Partido salteado\n")
                        continue
                    
                    # Por ahora siempre 1 goal line
                    num_lines = 1
                    print("\nIngresa las cuotas disponibles:")
                    print()
                    
                    # Pedir cuotas
                    for j in range(num_lines):
                        
                        while True:
                            try:
                                goal_line_input = input("Goal line (ej: 2.5, 3.5): ").strip()
                                goal_line_input = goal_line_input.replace(',', '.')
                                goal_line = float(goal_line_input)
                                if goal_line > 0:
                                    break
                                print("El goal line debe ser mayor que 0")
                            except ValueError:
                                print(f"Error: '{goal_line_input}' no es válido. Usa punto para decimales")
                        
                        while True:
                            try:
                                over_input = input(f"Over {goal_line} odds: ").strip()
                                over_input = over_input.replace(',', '.')
                                over_odds = float(over_input)
                                if over_odds >= 1.01:
                                    break
                                print("Las cuotas deben ser >= 1.01")
                            except ValueError:
                                print(f"Error: '{over_input}' no es válido")
                        
                        while True:
                            try:
                                under_input = input(f"Under {goal_line} odds: ").strip()
                                under_input = under_input.replace(',', '.')
                                under_odds = float(under_input)
                                if under_odds >= 1.01:
                                    break
                                print("Las cuotas deben ser >= 1.01")
                            except ValueError:
                                print(f"Error: '{under_input}' no es válido")
                        
                        # Crear OddsData
                        odds = OddsData(
                            match_id=str(match.match_id),
                            goal_line=goal_line,
                            over_odds=over_odds,
                            under_odds=under_odds,
                            bookmaker='Manual',
                            odds_type='opening',
                            fetched_at=datetime.utcnow()
                        )
                        all_odds.append(odds)
                        
                        print(f"✓ Goal line {goal_line} guardado")
            
            print(f"\n{'='*80}")
            print("GUARDANDO NUEVAS CUOTAS EN BASE DE DATOS")
            print(f"{'='*80}\n")
            
            # Guardar solo las nuevas cuotas
            new_odds = [odds for odds in all_odds if odds.match_id in [str(m.match_id) for m in matches_without_odds]]
            
            async with db._get_session() as session:
                for odds in new_odds:
                    query = text("""
                        INSERT INTO odds_data (match_id, goal_line, over_odds, under_odds, 
                                              bookmaker, odds_type, fetched_at)
                        VALUES (:match_id, :goal_line, :over_odds, :under_odds, 
                               :bookmaker, :odds_type, :fetched_at)
                        ON CONFLICT (match_id, goal_line, odds_type) 
                        DO UPDATE SET 
                            over_odds = EXCLUDED.over_odds,
                            under_odds = EXCLUDED.under_odds,
                            fetched_at = EXCLUDED.fetched_at
                    """)
                    
                    await session.execute(query, {
                        'match_id': odds.match_id,
                        'goal_line': odds.goal_line,
                        'over_odds': odds.over_odds,
                        'under_odds': odds.under_odds,
                        'bookmaker': odds.bookmaker,
                        'odds_type': odds.odds_type,
                        'fetched_at': odds.fetched_at
                    })
                
                await session.commit()
            
            print(f"✓ {len(new_odds)} cuotas nuevas guardadas\n")
        else:
            print("✓ Todos los partidos ya tienen cuotas en la base de datos\n")
        
        # PASO 4: CALCULAR xG Y SIMULAR CON MODELO REAL
        print(f"{'='*80}")
        print("CALCULANDO EXPECTED GOALS Y SIMULANDO PARTIDOS")
        print(f"{'='*80}\n")
        
        # Inicializar todos los servicios necesarios
        from src.team_statistics_service import TeamStatisticsService
        from src.league_statistics_service import LeagueStatisticsService
        from src.rating_calculator import RatingCalculator
        from src.expected_goals_calculator import ExpectedGoalsCalculator
        
        print("Inicializando servicios del modelo xG...")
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
        print("✓ Servicios inicializados\n")
        
        margin_remover = MarginRemover()
        value_bets = []
        
        # Agrupar odds por partido
        matches_odds = {}
        for odds in all_odds:
            if odds.match_id not in matches_odds:
                matches_odds[odds.match_id] = []
            matches_odds[odds.match_id].append(odds)
        
        for match in matches:
            match_id_str = str(match.match_id)
            if match_id_str not in matches_odds:
                continue
            
            print(f"\n{match.home_team} vs {match.away_team}:")
            
            try:
                # PASO 4.1: Calcular Expected Goals con el modelo REAL
                request = MatchPredictionRequest(
                    match_id=match.match_id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    league_id=match.league_id,
                    reference_date=match.kickoff_time  # Usar kickoff_time como reference_date
                )
                
                xg_result = await xg_engine.calculate_expected_goals(request)
                
                # Validar que los xG no sean None
                if xg_result.expected_home_goals is None or xg_result.expected_away_goals is None:
                    print(f"  ⚠️  No se pudo calcular xG (datos insuficientes)")
                    continue
                
                print(f"  xG calculados: Home {xg_result.expected_home_goals:.2f}, Away {xg_result.expected_away_goals:.2f}")
                
                # PASO 4.2: Simular partido con Poisson
                for odds in matches_odds[match_id_str]:
                    # Calcular total de goles esperados
                    lambda_total = xg_result.expected_home_goals + xg_result.expected_away_goals
                    
                    # Simular probabilidades con Poisson
                    model_prob_over, model_prob_under = calculate_poisson_over_line(
                        lambda_total, odds.goal_line
                    )
                    
                    # Remover margen de las cuotas del mercado
                    market_prob_over, market_prob_under = margin_remover.remove_margin(
                        odds.over_odds, odds.under_odds
                    )
                    
                    # Calcular edge
                    edge_over = model_prob_over - market_prob_over
                    edge_under = model_prob_under - market_prob_under
                    
                    print(f"  GL{odds.goal_line}: Modelo Over={model_prob_over:.1%}, Mercado Over={market_prob_over:.1%}")
                    
                    # Detectar value bets (edge >= 5%)
                    if edge_over >= 0.05:
                        # Stake fijo de 5000 CLP por pick
                        stake = 5000.0
                        value_bets.append({
                            'match': f"{match.home_team} vs {match.away_team}",
                            'goal_line': odds.goal_line,
                            'bet_type': 'OVER',
                            'odds': odds.over_odds,
                            'model_prob': model_prob_over,
                            'market_prob': market_prob_over,
                            'edge': edge_over,
                            'stake': stake,
                            'xg_home': xg_result.expected_home_goals,
                            'xg_away': xg_result.expected_away_goals
                        })
                        print(f"  ✓ GL{odds.goal_line} OVER @ {odds.over_odds}: Edge {edge_over:.1%} - VALUE BET")
                    elif edge_under >= 0.05:
                        # Stake fijo de 5000 CLP por pick
                        stake = 5000.0
                        value_bets.append({
                            'match': f"{match.home_team} vs {match.away_team}",
                            'goal_line': odds.goal_line,
                            'bet_type': 'UNDER',
                            'odds': odds.under_odds,
                            'model_prob': model_prob_under,
                            'market_prob': market_prob_under,
                            'edge': edge_under,
                            'stake': stake,
                            'xg_home': xg_result.expected_home_goals,
                            'xg_away': xg_result.expected_away_goals
                        })
                        print(f"  ✓ GL{odds.goal_line} UNDER @ {odds.under_odds}: Edge {edge_under:.1%} - VALUE BET")
                    else:
                        print(f"  - GL{odds.goal_line}: Sin value (edge_over={edge_over:.1%}, edge_under={edge_under:.1%})")
                
            except Exception as e:
                print(f"  ✗ Error calculando xG: {e}")
                continue
        
        # PASO 5: Mostrar resumen de value bets
        print(f"\n{'='*80}")
        print("RESUMEN DE VALUE BETS (CON MODELO xG REAL)")
        print(f"{'='*80}\n")
        
        if not value_bets:
            print("❌ No se encontraron value bets con edge >= 5%")
        else:
            # Ordenar por edge (mayor a menor)
            value_bets_sorted = sorted(value_bets, key=lambda x: x['edge'], reverse=True)
            
            # Clasificar por nivel de confianza
            high_confidence = [b for b in value_bets_sorted if b['edge'] >= 0.15]  # >= 15%
            medium_confidence = [b for b in value_bets_sorted if 0.08 <= b['edge'] < 0.15]  # 8-15%
            low_confidence = [b for b in value_bets_sorted if b['edge'] < 0.08]  # 5-8%
            
            print(f"✓ {len(value_bets)} value bets encontrados\n")
            
            # Mostrar por nivel de confianza
            if high_confidence:
                print(f"{'='*80}")
                print(f"🔥 ALTA CONFIANZA (Edge >= 15%) - {len(high_confidence)} picks")
                print(f"{'='*80}\n")
                
                for bet in high_confidence:
                    print(f"⭐ {bet['match']}")
                    print(f"   xG: Home {bet['xg_home']:.2f}, Away {bet['xg_away']:.2f}")
                    print(f"   Goal Line {bet['goal_line']} {bet['bet_type'].upper()} @ {bet['odds']}")
                    print(f"   Prob Modelo: {bet['model_prob']:.1%} | Prob Mercado: {bet['market_prob']:.1%}")
                    print(f"   🎯 Edge: {bet['edge']:.1%} | 💰 Stake: {bet['stake']:,.0f} CLP")
                    print()
            
            if medium_confidence:
                print(f"{'='*80}")
                print(f"✅ CONFIANZA MEDIA (Edge 8-15%) - {len(medium_confidence)} picks")
                print(f"{'='*80}\n")
                
                for bet in medium_confidence:
                    print(f"• {bet['match']}")
                    print(f"   xG: Home {bet['xg_home']:.2f}, Away {bet['xg_away']:.2f}")
                    print(f"   Goal Line {bet['goal_line']} {bet['bet_type'].upper()} @ {bet['odds']}")
                    print(f"   Prob Modelo: {bet['model_prob']:.1%} | Prob Mercado: {bet['market_prob']:.1%}")
                    print(f"   🎯 Edge: {bet['edge']:.1%} | 💰 Stake: {bet['stake']:,.0f} CLP")
                    print()
            
            if low_confidence:
                print(f"{'='*80}")
                print(f"⚠️  CONFIANZA BAJA (Edge 5-8%) - {len(low_confidence)} picks")
                print(f"{'='*80}\n")
                
                for bet in low_confidence:
                    print(f"○ {bet['match']}")
                    print(f"   xG: Home {bet['xg_home']:.2f}, Away {bet['xg_away']:.2f}")
                    print(f"   Goal Line {bet['goal_line']} {bet['bet_type'].upper()} @ {bet['odds']}")
                    print(f"   Prob Modelo: {bet['model_prob']:.1%} | Prob Mercado: {bet['market_prob']:.1%}")
                    print(f"   🎯 Edge: {bet['edge']:.1%} | 💰 Stake: {bet['stake']:,.0f} CLP")
                    print()
            
            total_stake = sum(b['stake'] for b in value_bets)
            print(f"{'='*80}")
            print(f"💵 TOTAL A APOSTAR: {total_stake:,.0f} CLP")
            print(f"{'='*80}")
            
            # Resumen por confianza
            if high_confidence:
                high_stake = sum(b['stake'] for b in high_confidence)
                print(f"  🔥 Alta confianza: {len(high_confidence)} picks - {high_stake:,.0f} CLP")
            if medium_confidence:
                medium_stake = sum(b['stake'] for b in medium_confidence)
                print(f"  ✅ Media confianza: {len(medium_confidence)} picks - {medium_stake:,.0f} CLP")
            if low_confidence:
                low_stake = sum(b['stake'] for b in low_confidence)
                print(f"  ⚠️  Baja confianza: {len(low_confidence)} picks - {low_stake:,.0f} CLP")
            print()
            
            # PASO 6: GUARDAR PICKS EN BASE DE DATOS
            print(f"\n{'='*80}")
            print("GUARDANDO PICKS EN BASE DE DATOS")
            print(f"{'='*80}\n")
            
            async with db._get_session() as session:
                for bet in value_bets:
                    # Buscar el match para obtener match_id, competition y match_date
                    match_info = next((m for m in matches if f"{m.home_team} vs {m.away_team}" == bet['match']), None)
                    
                    if not match_info:
                        print(f"✗ No se encontró información del partido: {bet['match']}")
                        continue
                    
                    # Calcular xG total
                    xg_total = bet['xg_home'] + bet['xg_away']
                    
                    # Insertar pick
                    query = text("""
                        INSERT INTO value_picks (
                            match_id, home_team, away_team, competition, match_date,
                            goal_line, bet_type, 
                            xg_home, xg_away, xg_total,
                            opening_odds, model_probability, market_probability,
                            edge, stake
                        ) VALUES (
                            :match_id, :home_team, :away_team, :competition, :match_date,
                            :goal_line, :bet_type,
                            :xg_home, :xg_away, :xg_total,
                            :opening_odds, :model_probability, :market_probability,
                            :edge, :stake
                        )
                        ON CONFLICT (match_id, goal_line, bet_type) 
                        DO UPDATE SET
                            xg_home = EXCLUDED.xg_home,
                            xg_away = EXCLUDED.xg_away,
                            xg_total = EXCLUDED.xg_total,
                            opening_odds = EXCLUDED.opening_odds,
                            model_probability = EXCLUDED.model_probability,
                            market_probability = EXCLUDED.market_probability,
                            edge = EXCLUDED.edge,
                            stake = EXCLUDED.stake,
                            updated_at = CURRENT_TIMESTAMP
                    """)
                    
                    await session.execute(query, {
                        'match_id': str(match_info.match_id),
                        'home_team': match_info.home_team,
                        'away_team': match_info.away_team,
                        'competition': match_info.competition,
                        'match_date': match_info.kickoff_time.replace(tzinfo=None) if match_info.kickoff_time.tzinfo else match_info.kickoff_time,
                        'goal_line': bet['goal_line'],
                        'bet_type': bet['bet_type'].lower(),
                        'xg_home': bet['xg_home'],
                        'xg_away': bet['xg_away'],
                        'xg_total': xg_total,
                        'opening_odds': bet['odds'],
                        'model_probability': bet['model_prob'],
                        'market_probability': bet['market_prob'],
                        'edge': bet['edge'],
                        'stake': bet['stake']
                    })
                    
                    print(f"✓ {bet['match']} - GL{bet['goal_line']} {bet['bet_type']} guardado")
                
                await session.commit()
            
            print(f"\n✓ {len(value_bets)} picks guardados en la base de datos")
        
        print(f"\n{'='*80}")
        print("WORKFLOW COMPLETADO CON MODELO xG REAL")
        print(f"{'='*80}\n")
        
    finally:
        await db.close()

if __name__ == "__main__":
    import sys
    
    print("\n🎯 WORKFLOW CON MODELO xG REAL")
    print("Este script usa el modelo Expected Goals validado\n")
    
    # Verificar si se pasó el parámetro --high-confidence
    high_confidence = '--high-confidence' in sys.argv
    
    if high_confidence:
        print("💎 Modo Alta Confianza: Solo ligas con ≥50 partidos históricos\n")
    
    asyncio.run(run_complete_workflow_with_model(high_confidence_only=high_confidence))
