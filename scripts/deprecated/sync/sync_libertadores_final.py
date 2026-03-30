#!/usr/bin/env python3
"""
Sincronización completa de Copa Libertadores y ligas sudamericanas.
Versión final que primero crea las ligas y luego los partidos.
"""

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

# IDs de ligas en API-Football con UUIDs generados de forma determinística
LEAGUES_TO_SYNC = {
    'Copa Libertadores': {
        'api_id': 13,
        'uuid': uuid.uuid5(uuid.NAMESPACE_DNS, 'league.13.libertadores'),
        'country': 'South America'
    },
    'Brasileirão Serie A': {
        'api_id': 71,
        'uuid': uuid.uuid5(uuid.NAMESPACE_DNS, 'league.71.brasileirao'),
        'country': 'Brazil'
    },
    'Liga Profesional Argentina': {
        'api_id': 128,
        'uuid': uuid.uuid5(uuid.NAMESPACE_DNS, 'league.128.argentina'),
        'country': 'Argentina'
    },
    'Primera División Chile': {
        'api_id': 265,
        'uuid': uuid.uuid5(uuid.NAMESPACE_DNS, 'league.265.chile'),
        'country': 'Chile'
    }
}

SEASONS = [2023, 2024, 2025]

async def ensure_league_exists(session, league_name, league_info, season):
    """Asegurar que la liga existe en la tabla leagues."""
    
    # Verificar si ya existe
    check_query = text("""
        SELECT id FROM leagues 
        WHERE external_id = :external_id AND season = :season
    """)
    result = await session.execute(check_query, {
        'external_id': league_info['api_id'],
        'season': season
    })
    
    existing = result.fetchone()
    if existing:
        return existing[0]  # Retornar el UUID existente
    
    # Generar UUID único para esta liga+temporada
    league_season_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, f'league.{league_info["api_id"]}.{season}')
    
    # Insertar la liga
    insert_query = text("""
        INSERT INTO leagues (
            id, external_id, name, country, season
        ) VALUES (
            :id, :external_id, :name, :country, :season
        )
        RETURNING id
    """)
    
    result = await session.execute(insert_query, {
        'id': str(league_season_uuid),
        'external_id': league_info['api_id'],
        'name': league_name,
        'country': league_info['country'],
        'season': season
    })
    
    await session.commit()
    return result.fetchone()[0]

async def sync_libertadores():
    """Sincronizar Copa Libertadores y ligas sudamericanas."""
    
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
        print("SINCRONIZACIÓN COPA LIBERTADORES Y LIGAS SUDAMERICANAS")
        print(f"{'='*80}\n")
        
        request_count = 0
        total_matches = 0
        
        for league_name, league_info in LEAGUES_TO_SYNC.items():
            api_id = league_info['api_id']
            
            print(f"\n{'='*80}")
            print(f"Sincronizando: {league_name} (API ID: {api_id})")
            print(f"{'='*80}\n")
            
            for season in SEASONS:
                print(f"  Temporada {season}...")
                
                try:
                    # Asegurar que la liga existe
                    async with db._get_session() as session:
                        league_uuid = await ensure_league_exists(session, league_name, league_info, season)
                    
                    # Hacer request a la API
                    response = await api_client.get_fixtures(
                        league_id=api_id,
                        season=season
                    )
                    
                    request_count += 1
                    
                    if not response.success or not response.data:
                        print(f"    ⚠️  No hay datos para {season}")
                        continue
                    
                    fixtures = response.data.get('response', [])
                    
                    if not fixtures:
                        print(f"    ⚠️  No hay fixtures para {season}")
                        continue
                    
                    print(f"    ✓ {len(fixtures)} fixtures obtenidos")
                    
                    # Guardar en base de datos - cada fixture en su propia transacción
                    saved_count = 0
                    for fixture in fixtures:
                        try:
                            async with db._get_session() as session:
                                # Verificar si ya existe
                                check_query = text("""
                                    SELECT id FROM matches 
                                    WHERE external_id = :external_id
                                """)
                                result = await session.execute(check_query, {
                                    'external_id': fixture.get('fixture', {}).get('id')
                                })
                                
                                if result.fetchone():
                                    continue  # Ya existe
                                
                                # Extraer datos del fixture
                                fixture_data = fixture.get('fixture', {})
                                teams_data = fixture.get('teams', {})
                                goals_data = fixture.get('goals', {})
                                league_data = fixture.get('league', {})
                                
                                # Parsear fecha
                                fecha_str = fixture_data.get('date', '')
                                if not fecha_str:
                                    continue
                                
                                fecha = datetime.fromisoformat(fecha_str.replace('Z', '+00:00'))
                                
                                # Insertar partido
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
                                    'league_name': league_data.get('name', league_name),
                                    'fecha': fecha,
                                    'home_team': teams_data.get('home', {}).get('name', ''),
                                    'away_team': teams_data.get('away', {}).get('name', ''),
                                    'status': fixture_data.get('status', {}).get('short', 'NS'),
                                    'home_goals': goals_data.get('home'),
                                    'away_goals': goals_data.get('away')
                                })
                                
                                await session.commit()
                                saved_count += 1
                                
                        except Exception as e:
                            # Silenciar errores individuales
                            continue
                    
                    print(f"    ✓ {saved_count} partidos guardados")
                    total_matches += saved_count
                    
                    # Pequeña pausa para no saturar la API
                    await asyncio.sleep(1)
                    
                except Exception as e:
                    print(f"    ✗ Error en temporada {season}: {e}")
                    continue
        
        # Resumen final
        print(f"\n{'='*80}")
        print("SINCRONIZACIÓN COMPLETADA")
        print(f"{'='*80}")
        print(f"Requests utilizados: {request_count}")
        print(f"Partidos guardados: {total_matches}")
        print(f"Requests restantes hoy: ~{100 - request_count}")
        print(f"\n✓ Base de datos actualizada\n")
        
        # Verificar partidos de hoy
        print(f"{'='*80}")
        print("VERIFICANDO PARTIDOS DE HOY")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    league_name,
                    home_team,
                    away_team,
                    fecha,
                    status
                FROM matches
                WHERE league_name IN ('Copa Libertadores', 'CONMEBOL Libertadores')
                AND DATE(fecha) = CURRENT_DATE
                ORDER BY fecha
            """)
            
            result = await session.execute(query)
            today_matches = result.fetchall()
            
            if today_matches:
                print(f"✓ {len(today_matches)} partidos de Libertadores hoy:\n")
                for match in today_matches:
                    print(f"  • {match[1]} vs {match[2]}")
                    print(f"    Hora: {match[3].strftime('%H:%M')} - Status: {match[4]}\n")
            else:
                print("⚠️  No hay partidos de Libertadores hoy\n")
                print("Verificando próximos partidos de Libertadores...\n")
                
                query2 = text("""
                    SELECT 
                        league_name,
                        home_team,
                        away_team,
                        fecha,
                        status
                    FROM matches
                    WHERE league_name IN ('Copa Libertadores', 'CONMEBOL Libertadores')
                    AND fecha > CURRENT_DATE
                    ORDER BY fecha
                    LIMIT 5
                """)
                
                result2 = await session.execute(query2)
                upcoming = result2.fetchall()
                
                if upcoming:
                    print(f"Próximos {len(upcoming)} partidos de Libertadores:\n")
                    for match in upcoming:
                        print(f"  • {match[1]} vs {match[2]}")
                        print(f"    Fecha: {match[3].strftime('%Y-%m-%d %H:%M')} - Status: {match[4]}\n")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    print("\n🌎 SINCRONIZACIÓN SUDAMÉRICA")
    print("Este script sincronizará:")
    print("  - Copa Libertadores (2023-2025)")
    print("  - Brasileirão Serie A (2023-2025)")
    print("  - Liga Profesional Argentina (2023-2025)")
    print("  - Primera División Chile (2023-2025)")
    print("\nEsto usará aproximadamente 10-15 requests de API")
    print("Ya se usaron 13 requests, quedan ~87 disponibles hoy\n")
    
    input("Presiona Enter para continuar...")
    
    asyncio.run(sync_libertadores())
