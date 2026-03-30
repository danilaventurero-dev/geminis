#!/usr/bin/env python3
"""Debug para entender por qué no se guardan los partidos."""

import asyncio
import os
import uuid
from datetime import datetime
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text

load_dotenv()

async def debug_insert():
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
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )
    
    db = DatabaseManager(db_config)
    api_client = APIClient(api_config)
    
    try:
        await db.initialize()
        
        # Obtener un fixture de Libertadores
        response = await api_client.get_fixtures(league_id=13, season=2024)
        
        if response.success and response.data:
            fixtures = response.data.get('response', [])
            if fixtures:
                fixture = fixtures[0]  # Tomar el primero
                
                print("\n=== FIXTURE DE PRUEBA ===")
                print(f"External ID: {fixture.get('fixture', {}).get('id')}")
                print(f"Home: {fixture.get('teams', {}).get('home', {}).get('name')}")
                print(f"Away: {fixture.get('teams', {}).get('away', {}).get('name')}")
                print(f"Date: {fixture.get('fixture', {}).get('date')}")
                
                # Verificar si existe
                async with db._get_session() as session:
                    check_query = text("""
                        SELECT id, external_id FROM matches 
                        WHERE external_id = :external_id
                    """)
                    result = await session.execute(check_query, {
                        'external_id': fixture.get('fixture', {}).get('id')
                    })
                    existing = result.fetchone()
                    
                    if existing:
                        print(f"\n✓ YA EXISTE en la DB:")
                        print(f"  ID: {existing[0]}")
                        print(f"  External ID: {existing[1]}")
                    else:
                        print(f"\n✗ NO EXISTE en la DB")
                        
                        # Intentar insertar
                        league_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, 'league.13.libertadores')
                        fixture_data = fixture.get('fixture', {})
                        teams_data = fixture.get('teams', {})
                        goals_data = fixture.get('goals', {})
                        league_data = fixture.get('league', {})
                        
                        fecha_str = fixture_data.get('date', '')
                        fecha = datetime.fromisoformat(fecha_str.replace('Z', '+00:00'))
                        
                        print(f"\nIntentando insertar con:")
                        print(f"  league_id (UUID): {league_uuid}")
                        print(f"  league_name: {league_data.get('name')}")
                        
                        try:
                            insert_query = text("""
                                INSERT INTO matches (
                                    id, external_id, league_id, league_name,
                                    fecha, home_team, away_team, status,
                                    home_goals, away_goals
                                ) VALUES (
                                    gen_random_uuid(), :external_id, :league_id, :league_name,
                                    :fecha, :home_team, :away_team, :status,
                                    :home_goals, :away_goals
                                )
                            """)
                            
                            await session.execute(insert_query, {
                                'external_id': fixture_data.get('id'),
                                'league_id': str(league_uuid),
                                'league_name': league_data.get('name', 'Copa Libertadores'),
                                'fecha': fecha,
                                'home_team': teams_data.get('home', {}).get('name', ''),
                                'away_team': teams_data.get('away', {}).get('name', ''),
                                'status': fixture_data.get('status', {}).get('short', 'NS'),
                                'home_goals': goals_data.get('home'),
                                'away_goals': goals_data.get('away')
                            })
                            
                            await session.commit()
                            print("\n✓ INSERTADO EXITOSAMENTE")
                            
                        except Exception as e:
                            print(f"\n✗ ERROR AL INSERTAR:")
                            print(f"  {type(e).__name__}: {e}")
                            await session.rollback()
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(debug_insert())
