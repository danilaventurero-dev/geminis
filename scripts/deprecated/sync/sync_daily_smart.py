#!/usr/bin/env python3
"""
Sincronización inteligente diaria - Solo 2-3 requests por día.

Este script:
1. Sincroniza fixtures del día (1 request)
2. Actualiza resultados de partidos recientes (1-2 requests)
3. Guarda todo en la base de datos para uso offline
"""

import asyncio
import os
from datetime import date, datetime, timedelta
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.api_client import APIClient
from sqlalchemy import text

load_dotenv()

async def sync_daily_smart():
    """Sincronización inteligente diaria."""
    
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
    
    # Configurar API client
    from src.config_models import APIConfig
    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )
    api_client = APIClient(api_config)
    
    try:
        await db.initialize()
        
        print(f"\n{'='*80}")
        print(f"SINCRONIZACIÓN INTELIGENTE DIARIA - {date.today()}")
        print(f"{'='*80}\n")
        
        request_count = 0
        
        # PASO 1: Sincronizar fixtures de hoy
        print("1. Sincronizando fixtures de hoy...")
        
        today = date.today()
        leagues = [
            'La Liga',
            'Premier League', 
            'Bundesliga',
            'Serie A',
            'UEFA Champions League'
        ]
        
        # Obtener league IDs de la base de datos
        async with db._get_session() as session:
            league_ids = []
            for league_name in leagues:
                query = text("""
                    SELECT DISTINCT league_id 
                    FROM matches 
                    WHERE league_name = :league_name 
                    LIMIT 1
                """)
                result = await session.execute(query, {'league_name': league_name})
                row = result.fetchone()
                if row:
                    league_ids.append(str(row[0]))
        
        # Sincronizar fixtures de hoy para cada liga
        new_matches = 0
        for league_id in league_ids:
            try:
                # Usar get_fixtures con fecha de hoy
                response = await api_client.get_fixtures(
                    league_id=int(league_id),
                    date=today.strftime('%Y-%m-%d')
                )
                
                if response.success and response.data:
                    request_count += 1
                    fixtures = response.data.get('response', [])
                    
                    if fixtures:
                        # Guardar en DB
                        async with db._get_session() as session:
                            for fixture in fixtures:
                                # Verificar si ya existe
                                check_query = text("""
                                    SELECT id FROM matches 
                                    WHERE external_id = :external_id
                                """)
                                result = await session.execute(check_query, {
                                    'external_id': fixture.get('fixture', {}).get('id')
                                })
                                
                                if not result.fetchone():
                                    # Insertar nuevo partido
                                    insert_query = text("""
                                        INSERT INTO matches (
                                            id, external_id, league_id, league_name,
                                            fecha, home_team, away_team, status
                                        ) VALUES (
                                            gen_random_uuid(), :external_id, :league_id, :league_name,
                                            :fecha, :home_team, :away_team, :status
                                        )
                                    """)
                                    
                                    await session.execute(insert_query, {
                                        'external_id': fixture.get('fixture', {}).get('id'),
                                        'league_id': league_id,
                                        'league_name': fixture.get('league', {}).get('name'),
                                        'fecha': datetime.fromisoformat(fixture.get('fixture', {}).get('date').replace('Z', '+00:00')),
                                        'home_team': fixture.get('teams', {}).get('home', {}).get('name'),
                                        'away_team': fixture.get('teams', {}).get('away', {}).get('name'),
                                        'status': fixture.get('fixture', {}).get('status', {}).get('short', 'NS')
                                    })
                                    new_matches += 1
                            
                            await session.commit()
                        
                        print(f"   ✓ Liga {league_id}: {len(fixtures)} fixtures")
            
            except Exception as e:
                print(f"   ✗ Error en liga {league_id}: {e}")
                continue
        
        print(f"   Total: {new_matches} partidos nuevos sincronizados")
        print()
        
        # PASO 2: Actualizar resultados de ayer y anteayer
        print("2. Actualizando resultados de partidos recientes...")
        
        yesterday = today - timedelta(days=1)
        day_before = today - timedelta(days=2)
        
        async with db._get_session() as session:
            # Obtener partidos sin resultado de los últimos 2 días
            query = text("""
                SELECT DISTINCT league_id, DATE(fecha) as match_date
                FROM matches
                WHERE DATE(fecha) IN (:yesterday, :day_before)
                AND status IN ('NS', 'TBD', '1H', '2H', 'HT', 'ET', 'P', 'LIVE')
                ORDER BY match_date DESC
            """)
            
            result = await session.execute(query, {
                'yesterday': yesterday,
                'day_before': day_before
            })
            
            dates_to_update = result.fetchall()
        
        updated_matches = 0
        for league_id, match_date in dates_to_update:
            try:
                # Request para obtener resultados
                response = await api_client.get_fixtures(
                    league_id=int(league_id),
                    date=match_date.strftime('%Y-%m-%d')
                )
                
                if response.success and response.data:
                    request_count += 1
                    fixtures = response.data.get('response', [])
                    
                    # Actualizar resultados en DB
                    async with db._get_session() as session:
                        for fixture in fixtures:
                            if fixture.get('fixture', {}).get('status', {}).get('short') == 'FT':
                                update_query = text("""
                                    UPDATE matches
                                    SET 
                                        status = :status,
                                        home_goals = :home_goals,
                                        away_goals = :away_goals,
                                        updated_at = CURRENT_TIMESTAMP
                                    WHERE external_id = :external_id
                                """)
                                
                                await session.execute(update_query, {
                                    'status': 'FT',
                                    'home_goals': fixture.get('goals', {}).get('home'),
                                    'away_goals': fixture.get('goals', {}).get('away'),
                                    'external_id': fixture.get('fixture', {}).get('id')
                                })
                                updated_matches += 1
                        
                        await session.commit()
                
            except Exception as e:
                print(f"   ✗ Error actualizando {match_date}: {e}")
                continue
        
        print(f"   ✓ {updated_matches} resultados actualizados")
        print()
        
        # RESUMEN
        print(f"{'='*80}")
        print(f"SINCRONIZACIÓN COMPLETADA")
        print(f"{'='*80}")
        print(f"Requests utilizados: {request_count}")
        print(f"Partidos nuevos: {new_matches}")
        print(f"Resultados actualizados: {updated_matches}")
        print(f"\n✓ Base de datos actualizada y lista para uso offline\n")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    print("\n🔄 SINCRONIZACIÓN INTELIGENTE")
    print("Este script usa solo 2-3 requests por día\n")
    
    asyncio.run(sync_daily_smart())
