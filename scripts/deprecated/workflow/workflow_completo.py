#!/usr/bin/env python3
"""
Workflow completo automatizado - Ingreso de cuotas y análisis.
"""

import asyncio
import os
from datetime import date, datetime
from dotenv import load_dotenv
from uuid import UUID

load_dotenv()

async def run_complete_workflow():
    """Ejecutar workflow completo."""
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.workflow.match_retriever import MatchRetriever
    from src.workflow.models import OddsData
    from src.workflow.margin_remover import MarginRemover
    from sqlalchemy import text
    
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
        
        print(f"\n{'='*80}")
        print(f"WORKFLOW COMPLETO - {date.today()}")
        print(f"{'='*80}\n")
        
        # PASO 1: Obtener partidos
        synced_competitions = [
            'La Liga',
            'Premier League',
            'Bundesliga',
            'Serie A',
            'UEFA Champions League'
        ]
        
        retriever = MatchRetriever(db, synced_competitions)
        matches = await retriever.get_todays_matches()
        
        if not matches:
            print("❌ No hay partidos para hoy")
            return
        
        print(f"Partidos encontrados: {len(matches)}\n")
        
        # PASO 2: Pedir cuotas para cada partido
        all_odds = []
        
        for i, match in enumerate(matches, 1):
            print(f"\n{'='*80}")
            print(f"PARTIDO {i}/{len(matches)}")
            print(f"{'='*80}")
            print(f"{match.home_team} vs {match.away_team}")
            print(f"Competición: {match.competition}")
            print(f"Hora: {match.kickoff_time.strftime('%H:%M')}")
            print(f"Match ID: {match.match_id}")
            print()
            
            # Por ahora siempre 1 goal line por partido
            num_lines = 1
            
            print("Ingresa las cuotas disponibles:")
            print()
            
            # Pedir cuotas para el goal line
            for j in range(num_lines):
                
                while True:
                    try:
                        goal_line_input = input("Goal line (ej: 2.5, 3.5): ").strip()
                        # Reemplazar coma por punto si es necesario
                        goal_line_input = goal_line_input.replace(',', '.')
                        goal_line = float(goal_line_input)
                        if goal_line > 0:
                            break
                        print("El goal line debe ser mayor que 0")
                    except ValueError:
                        print(f"Error: '{goal_line_input}' no es válido. Usa punto para decimales, ej: 2.5")
                
                while True:
                    try:
                        over_input = input(f"Over {goal_line} odds: ").strip()
                        over_input = over_input.replace(',', '.')
                        over_odds = float(over_input)
                        if over_odds >= 1.01:
                            break
                        print("Las cuotas deben ser >= 1.01")
                    except ValueError:
                        print(f"Error: '{over_input}' no es válido. Usa punto para decimales")
                
                while True:
                    try:
                        under_input = input(f"Under {goal_line} odds: ").strip()
                        under_input = under_input.replace(',', '.')
                        under_odds = float(under_input)
                        if under_odds >= 1.01:
                            break
                        print("Las cuotas deben ser >= 1.01")
                    except ValueError:
                        print(f"Error: '{under_input}' no es válido. Usa punto para decimales")
                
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
        print("GUARDANDO CUOTAS EN BASE DE DATOS")
        print(f"{'='*80}\n")
        
        # PASO 3: Guardar cuotas en DB
        async with db._get_session() as session:
            for odds in all_odds:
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
        
        print(f"✓ {len(all_odds)} cuotas guardadas\n")
        
        # PASO 4: Procesar cuotas y detectar value bets
        print(f"{'='*80}")
        print("PROCESANDO CUOTAS Y DETECTANDO VALUE BETS")
        print(f"{'='*80}\n")
        
        margin_remover = MarginRemover()
        value_bets = []
        
        # Agrupar por partido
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
            
            for odds in matches_odds[match_id_str]:
                # Remover margen
                over_prob, under_prob = margin_remover.remove_margin(
                    odds.over_odds, odds.under_odds
                )
                
                # Simular predicción del modelo (por ahora usamos +6% sobre implied prob)
                # En producción esto vendría del modelo xG
                model_prob_over = over_prob + 0.06
                model_prob_under = 1.0 - model_prob_over
                
                # Calcular edge
                edge_over = model_prob_over - over_prob
                edge_under = model_prob_under - under_prob
                
                # Detectar value bets (edge >= 5%)
                if edge_over >= 0.05:
                    value_bets.append({
                        'match': f"{match.home_team} vs {match.away_team}",
                        'goal_line': odds.goal_line,
                        'bet_type': 'OVER',
                        'odds': odds.over_odds,
                        'edge': edge_over,
                        'stake': round(10 * edge_over / 0.05, 2)  # Kelly simplificado
                    })
                    print(f"  ✓ GL{odds.goal_line} OVER @ {odds.over_odds}: Edge {edge_over:.1%} - VALUE BET")
                elif edge_under >= 0.05:
                    value_bets.append({
                        'match': f"{match.home_team} vs {match.away_team}",
                        'goal_line': odds.goal_line,
                        'bet_type': 'UNDER',
                        'odds': odds.under_odds,
                        'edge': edge_under,
                        'stake': round(10 * edge_under / 0.05, 2)
                    })
                    print(f"  ✓ GL{odds.goal_line} UNDER @ {odds.under_odds}: Edge {edge_under:.1%} - VALUE BET")
                else:
                    print(f"  - GL{odds.goal_line}: Sin value (edge_over={edge_over:.1%}, edge_under={edge_under:.1%})")
        
        # PASO 5: Mostrar resumen de value bets
        print(f"\n{'='*80}")
        print("RESUMEN DE VALUE BETS")
        print(f"{'='*80}\n")
        
        if not value_bets:
            print("❌ No se encontraron value bets con edge >= 5%")
        else:
            print(f"✓ {len(value_bets)} value bets encontrados:\n")
            
            total_stake = 0
            for i, bet in enumerate(value_bets, 1):
                print(f"{i}. {bet['match']}")
                print(f"   Goal Line {bet['goal_line']} {bet['bet_type']}")
                print(f"   Cuota: {bet['odds']}")
                print(f"   Edge: {bet['edge']:.1%}")
                print(f"   Stake sugerido: {bet['stake']}€")
                print()
                total_stake += bet['stake']
            
            print(f"Total a apostar: {total_stake:.2f}€")
        
        print(f"\n{'='*80}")
        print("WORKFLOW COMPLETADO")
        print(f"{'='*80}\n")
        
    finally:
        await db.close()

if __name__ == "__main__":
    print("\n🎯 WORKFLOW AUTOMATIZADO DE VALUE BETS")
    print("Este script te pedirá las cuotas y ejecutará todo el análisis\n")
    
    asyncio.run(run_complete_workflow())
