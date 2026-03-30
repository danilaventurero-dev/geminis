#!/usr/bin/env python3
"""
Test rápido de xG para Atlético Tucuman.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

async def test():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.team_statistics_service import TeamStatisticsService
    from src.league_statistics_service import LeagueStatisticsService
    from src.rating_calculator import RatingCalculator
    from src.expected_goals_calculator import ExpectedGoalsCalculator
    from src.prediction_models import MatchPredictionRequest
    from uuid import UUID
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('TEST XG PARA ATLÉTICO TUCUMAN')
    print('='*80 + '\n')
    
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
    
    # Datos del partido
    home_team = 'Atlético Tucuman'  # Con acento (The Odds API)
    away_team = 'Aldosivi Mar del Plata'
    league_id = UUID('edb7d0a4-1bca-572b-bc9f-ed0adf21eb59')  # Liga Argentina
    reference_date = datetime.utcnow()
    
    print(f"Partido: {home_team} vs {away_team}")
    print(f"League ID: {league_id}\n")
    
    try:
        request = MatchPredictionRequest(
            match_id=UUID('00000000-0000-0000-0000-000000000000'),
            home_team=home_team,
            away_team=away_team,
            league_id=league_id,
            reference_date=reference_date
        )
        
        xg_result = await xg_engine.calculate_expected_goals(request)
        
        if xg_result.expected_home_goals is None or xg_result.expected_away_goals is None:
            print(f"❌ No se pudo calcular xG")
            print(f"   Home xG: {xg_result.expected_home_goals}")
            print(f"   Away xG: {xg_result.expected_away_goals}")
        else:
            print(f"✓ xG calculado exitosamente")
            print(f"   Home xG: {xg_result.expected_home_goals:.2f}")
            print(f"   Away xG: {xg_result.expected_away_goals:.2f}")
    
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(test())
