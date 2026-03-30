#!/usr/bin/env python3
"""Test xG calculation for Libertadores match."""

import asyncio
import os
from dotenv import load_dotenv
from uuid import UUID

load_dotenv()

async def test_libertadores():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.prediction_models import MatchPredictionRequest
    from sqlalchemy import text
    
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
    
    # Obtener el partido de Libertadores
    async with db._get_session() as session:
        query = text("""
            SELECT id, home_team, away_team, league_id, league_name
            FROM matches
            WHERE league_name = 'Copa Libertadores'
            AND fecha::date = '2026-03-10'
        """)
        result = await session.execute(query)
        match = result.fetchone()
        
        if not match:
            print("No se encontró el partido de Libertadores")
            await db.close()
            return
        
        print(f"Partido: {match[1]} vs {match[2]}")
        print(f"League ID: {match[3]}")
        print(f"League Name: {match[4]}")
        
        # Verificar mapeo
        mapping_query = text("""
            SELECT canonical_league_name, season, source
            FROM league_mapping
            WHERE league_id = :league_id
        """)
        mapping_result = await session.execute(mapping_query, {'league_id': match[3]})
        mapping = mapping_result.fetchone()
        
        if mapping:
            print(f"\nMapeo encontrado:")
            print(f"  Canonical: {mapping[0]}")
            print(f"  Season: {mapping[1]}")
            print(f"  Source: {mapping[2]}")
            
            # Buscar league_ids relacionados
            related_query = text("""
                SELECT league_id, season, source
                FROM league_mapping
                WHERE canonical_league_name = :canonical
            """)
            related_result = await session.execute(related_query, {'canonical': mapping[0]})
            print(f"\nLeague IDs relacionados:")
            for row in related_result.fetchall():
                print(f"  - {row[0]} (season {row[1]}, {row[2]})")
                
                # Contar partidos
                count_query = text("""
                    SELECT COUNT(*) 
                    FROM matches 
                    WHERE league_id = :league_id AND status = 'FT'
                """)
                count_result = await session.execute(count_query, {'league_id': row[0]})
                count = count_result.scalar()
                print(f"    Partidos finalizados: {count}")
        else:
            print("\n✗ No se encontró mapeo para este league_id")
    
    # Intentar calcular xG
    print("\n" + "="*80)
    print("Intentando calcular xG...")
    print("="*80)
    
    try:
        from src.league_statistics_service import LeagueStatisticsService
        from src.team_statistics_service import TeamStatisticsService
        from src.rating_calculator import RatingCalculator
        from src.expected_goals_calculator import ExpectedGoalsCalculator
        
        league_stats = LeagueStatisticsService(db)
        team_stats = TeamStatisticsService(db)
        rating_calc = RatingCalculator()
        xg_calc = ExpectedGoalsCalculator()
        
        engine = ExpectedGoalsEngine(team_stats, league_stats, rating_calc, xg_calc)
        
        from datetime import datetime
        
        request = MatchPredictionRequest(
            match_id=match[0],
            home_team=match[1],
            away_team=match[2],
            league_id=match[3],
            reference_date=datetime.now()
        )
        
        result = await engine.calculate_expected_goals(request)
        
        print(f"\n✓ xG calculados:")
        print(f"  Home: {result.expected_home_goals}")
        print(f"  Away: {result.expected_away_goals}")
        
        if result.error_message:
            print(f"  Error: {result.error_message}")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(test_libertadores())
