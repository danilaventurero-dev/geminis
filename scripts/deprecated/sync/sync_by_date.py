#!/usr/bin/env python3
"""Sincronizar partidos por fecha específica."""

import asyncio
import os
import uuid
from datetime import datetime, timedelta
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text

load_dotenv()

async def sync_by_date():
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
        
        print(f"\n{'='*80}")
        print("SINCRONIZACIÓN POR FECHA - COPA LIBERTADORES")
        print(f"{'='*80}\n")
        
        # Buscar partidos de hoy de Copa Libertadores
        today = datetime.now().strftime('%Y-%m-%d')
        
        print(f"Buscando partidos de Copa Libertadores para: {today}\n")
        
        # Intentar con league_id 13 (Copa Libertadores) temporada 2026
        response = await api_client.get_fixtures(
            league_id=13,
            season=2026,
            from_date=today,
            to_date=today
        )
        
        if response.success and response.data:
            fixtures = response.data.get('response', [])
            
            if fixtures:
                print(f"✓ {len(fixtures)} partidos encontrados\n")
                
                for fixture in fixtures:
                    fixture_data = fixture.get('fixture', {})
                    teams_data = fixture.get('teams', {})
                    league_data = fixture.get('league', {})
                    
                    print(f"  • {teams_data.get('home', {}).get('name')} vs {teams_data.get('away', {}).get('name')}")
                    print(f"    Liga: {league_data.get('name')}")
                    print(f"    Fecha: {fixture_data.get('date')}")
                    print(f"    Status: {fixture_data.get('status', {}).get('long')}")
                    print()
                
                # Intentar guardar
                print("Intentando guardar en la base de datos...")
                
                async with db._get_session() as session:
                    # Asegurar que la liga existe
                    league_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, f'league.13.2026')
                    
                    check_league = text("""
                        SELECT id FROM leagues 
                        WHERE external_id = 13 AND season = 2026
                    """)
                    result = await session.execute(check_league)
                    existing_league = result.fetchone()
                    
                    if not existing_league:
                        insert_league = text("""
                            INSERT INTO leagues (id, external_id, name, country, season)
                            VALUES (:id, :external_id, :name, :country, :season)
                        """)
                        await session.execute(insert_league, {
                            'id': str(league_uuid),
                            'external_id': 13,
                            'name': 'Copa Libertadores',
                            'country': 'South America',
                            'season': 2026
                        })
                        await session.commit()
                        print("✓ Liga creada")
                    else:
                        league_uuid = existing_league[0]
                        print("✓ Liga ya existe")
                
                saved = 0
                for fixture in fixtures:
                    try:
                        async with db._get_session() as session:
                            fixture_data = fixture.get('fixture', {})
                            teams_data = fixture.get('teams', {})
                            goals_data = fixture.get('goals', {})
                            league_data = fixture.get('league', {})
                            
                            # Verificar si ya existe
                            check_query = text("""
                                SELECT id FROM matches 
                                WHERE external_id = :external_id
                            """)
                            result = await session.execute(check_query, {
                                'external_id': fixture_data.get('id')
                            })
                            
                            if result.fetchone():
                                continue
                            
                            fecha_str = fixture_data.get('date', '')
                            fecha = datetime.fromisoformat(fecha_str.replace('Z', '+00:00'))
                            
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
                            saved += 1
                    except Exception as e:
                        print(f"Error guardando: {e}")
                        continue
                
                print(f"\n✓ {saved} partidos guardados")
            else:
                print("⚠️  No se encontraron partidos para hoy")
        else:
            print("✗ Error en la respuesta de la API")
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(sync_by_date())
