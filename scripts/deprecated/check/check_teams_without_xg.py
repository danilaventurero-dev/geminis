#!/usr/bin/env python3
"""
Identificar equipos que no tienen suficientes datos para calcular xG.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_teams():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.team_statistics_service import TeamStatisticsService
    from src.league_statistics_service import LeagueStatisticsService
    from src.rating_calculator import RatingCalculator
    from src.expected_goals_calculator import ExpectedGoalsCalculator
    from src.prediction_models import MatchPredictionRequest
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    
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
    await db.initialize()
    
    print('\n' + '='*80)
    print('EQUIPOS CON PROBLEMAS DE xG')
    print('='*80 + '\n')
    
    # Obtener partidos de hoy
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                id,
                league_id,
                league_name,
                home_team,
                away_team,
                fecha
            FROM matches
            WHERE fecha >= :start_utc
            AND fecha <= :end_utc
            AND status = 'NS'
            ORDER BY league_name, fecha
        """)
        
        result = await session.execute(query, {
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        
        matches = result.fetchall()
    
    if not matches:
        print("No hay partidos para hoy\n")
        await db.close()
        return
    
    print(f"Encontrados {len(matches)} partidos para hoy\n")
    print("Probando cálculo de xG...\n")
    
    # Inicializar servicios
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
    
    teams_with_issues = []
    teams_ok = []
    
    for match in matches:
        match_id = match[0]
        league_id = match[1]
        league_name = match[2]
        home_team = match[3]
        away_team = match[4]
        fecha = match[5]
        
        try:
            request = MatchPredictionRequest(
                match_id=match_id,
                home_team=home_team,
                away_team=away_team,
                league_id=league_id,
                reference_date=fecha
            )
            
            xg_result = await xg_engine.calculate_expected_goals(request)
            
            if xg_result.expected_home_goals is None or xg_result.expected_away_goals is None:
                teams_with_issues.append({
                    'league': league_name,
                    'home': home_team,
                    'away': away_team,
                    'home_xg': xg_result.expected_home_goals,
                    'away_xg': xg_result.expected_away_goals
                })
                print(f"❌ {league_name}: {home_team} vs {away_team}")
                print(f"   Home xG: {xg_result.expected_home_goals}, Away xG: {xg_result.expected_away_goals}")
            else:
                teams_ok.append({
                    'league': league_name,
                    'home': home_team,
                    'away': away_team
                })
                print(f"✓ {league_name}: {home_team} vs {away_team}")
                print(f"   Home xG: {xg_result.expected_home_goals:.2f}, Away xG: {xg_result.expected_away_goals:.2f}")
        
        except Exception as e:
            teams_with_issues.append({
                'league': league_name,
                'home': home_team,
                'away': away_team,
                'error': str(e)
            })
            print(f"❌ {league_name}: {home_team} vs {away_team}")
            print(f"   Error: {e}")
        
        print()
    
    # Resumen
    print(f"{'='*80}")
    print("RESUMEN")
    print(f"{'='*80}\n")
    
    print(f"✓ Partidos con xG calculado: {len(teams_ok)}")
    print(f"❌ Partidos sin xG: {len(teams_with_issues)}\n")
    
    if teams_with_issues:
        print(f"{'='*80}")
        print("EQUIPOS CON DATOS INSUFICIENTES")
        print(f"{'='*80}\n")
        
        # Extraer equipos únicos
        unique_teams = set()
        for match in teams_with_issues:
            unique_teams.add(match['home'])
            unique_teams.add(match['away'])
        
        print(f"Total de equipos únicos con problemas: {len(unique_teams)}\n")
        
        for team in sorted(unique_teams):
            # Contar partidos históricos
            async with db._get_session() as session:
                count_query = text("""
                    SELECT COUNT(*) 
                    FROM matches 
                    WHERE (home_team = :team OR away_team = :team)
                    AND status = 'FT'
                    AND home_goals IS NOT NULL
                """)
                
                result = await session.execute(count_query, {'team': team})
                count = result.scalar()
            
            print(f"  - {team}: {count} partidos históricos")
        
        print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_teams())
