#!/usr/bin/env python3
"""
Sincronizar calendarios de competiciones desde APIs.
Obtiene fixtures futuros y los almacena en la DB.
"""

import asyncio
import os
from datetime import date, timedelta
from dotenv import load_dotenv
from sqlalchemy import text
import requests

load_dotenv()

async def sync_calendars():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.api_client import APIClient
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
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
    api = APIClient(api_config)
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('SINCRONIZACIÓN DE CALENDARIOS')
    print('='*80 + '\n')
    
    today = date.today()
    # Sincronizar próximos 30 días
    end_date = today + timedelta(days=30)
    
    print(f"Sincronizando fixtures desde {today} hasta {end_date}\n")
    
    # Configuración de ligas
    leagues_config = {
        'API-Football': {
            'UEFA Champions League': {'id': 2, 'season': 2025},
            'La Liga': {'id': 140, 'season': 2025},
            'Premier League': {'id': 39, 'season': 2025},
            'Bundesliga': {'id': 78, 'season': 2025},
            'Serie A': {'id': 135, 'season': 2025},
            # Competiciones internacionales de selecciones
            'WC Qualification South America': {'id': 34, 'season': 2026},
            'WC Qualification Europe': {'id': 32, 'season': 2024},
            'UEFA Nations League': {'id': 5, 'season': 2024},
            'Copa America': {'id': 9, 'season': 2024},
        }
    }
    
    total_new = 0
    total_updated = 0
    
    # PASO 1: API-Football
    print('='*80)
    print('SINCRONIZANDO DESDE API-FOOTBALL')
    print('='*80 + '\n')
    
    for league_name, config in leagues_config['API-Football'].items():
        print(f"{league_name}...")
        
        try:
            response = await api.get_fixtures(
                league_id=config['id'],
                season=config['season'],
                from_date=str(today),
                to_date=str(end_date)
            )
            
            if not response.success or not response.data:
                print(f"  ⏳ Sin datos\n")
                continue
            
            fixtures = response.data.get('response', [])
            
            if not fixtures:
                print(f"  ⏳ No hay fixtures programados\n")
                continue
            
            print(f"  ✓ {len(fixtures)} fixtures encontrados")
            
            new_count = 0
            updated_count = 0
            
            async with db._get_session() as session:
                for fixture in fixtures:
                    fixture_id = fixture['fixture']['id']
                    home_team = fixture['teams']['home']['name']
                    away_team = fixture['teams']['away']['name']
                    fecha_str = fixture['fixture']['date']
                    status = fixture['fixture']['status']['short']
                    venue = fixture['fixture']['venue']['name'] if fixture['fixture']['venue'] else None
                    
                    # Validar que el fixture pertenece a la temporada correcta
                    fixture_season = fixture['league']['season']
                    if fixture_season != config['season']:
                        print(f"    ⚠️  Fixture {fixture_id} ignorado: temporada {fixture_season} != {config['season']} ({home_team} vs {away_team})")
                        continue
                    
                    # Validar que la liga del fixture coincide con la esperada
                    fixture_league_id = fixture['league']['id']
                    if fixture_league_id != config['id']:
                        print(f"    ⚠️  Fixture {fixture_id} ignorado: liga {fixture_league_id} != {config['id']} ({home_team} vs {away_team})")
                        continue
                    
                    # Convertir fecha a UTC (viene en formato ISO con timezone)
                    from datetime import datetime
                    fecha_utc = datetime.fromisoformat(fecha_str.replace('Z', '+00:00')).replace(tzinfo=None)
                    
                    # PASO 1: Verificar si este fixture_id ya tiene mapping
                    mapping_check = text("""
                        SELECT m.id, m.status FROM match_external_mappings mem
                        JOIN matches m ON m.id = mem.internal_match_id
                        WHERE mem.source = 'api_football' AND mem.external_id = :fixture_id
                    """)
                    mapping_result = await session.execute(mapping_check, {'fixture_id': fixture_id})
                    existing = mapping_result.fetchone()
                    
                    # PASO 2: Si no hay mapping, buscar por fecha+liga+equipos similares
                    # para evitar duplicados cuando los nombres cambian entre temporadas
                    if not existing:
                        check_query = text("""
                            SELECT id, status FROM matches 
                            WHERE fecha = :fecha
                            AND league_name = :league_name
                            AND (
                                (home_team = :home_team AND away_team = :away_team)
                                OR (home_team_normalized = :home_norm AND away_team_normalized = :away_norm)
                            )
                        """)
                        from src.name_normalizer import normalize_name
                        result = await session.execute(check_query, {
                            'home_team': home_team,
                            'away_team': away_team,
                            'fecha': fecha_utc,
                            'league_name': league_name,
                            'home_norm': normalize_name(home_team),
                            'away_norm': normalize_name(away_team)
                        })
                        existing = result.fetchone()
                        
                        # Si encontramos por nombre, crear el mapping que faltaba
                        if existing:
                            await session.execute(text("""
                                INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                                VALUES (:mid, 'api_football', :fid)
                                ON CONFLICT (source, external_id) DO NOTHING
                            """), {'mid': existing[0], 'fid': fixture_id})
                    
                    if existing:
                        # Actualizar solo si cambió el status
                        if existing[1] != status:
                            update_query = text("""
                                UPDATE matches 
                                SET status = :status,
                                    updated_at = CURRENT_TIMESTAMP
                                WHERE id = :id
                            """)
                            await session.execute(update_query, {
                                'status': status,
                                'id': existing[0]
                            })
                            updated_count += 1
                    else:
                        # Insertar nuevo fixture
                        # Obtener league_id de la DB
                        league_query = text("""
                            SELECT id FROM leagues 
                            WHERE name = :name 
                            LIMIT 1
                        """)
                        league_result = await session.execute(league_query, {'name': league_name})
                        league_row = league_result.fetchone()
                        
                        if not league_row:
                            # Crear liga si no existe
                            # Clasificar contexto competitivo
                            from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                            league_type_api = fixture['league'].get('type', 'League')
                            league_country = fixture['league'].get('country', 'Unknown')
                            ctx = CompetitiveContextClassifier.classify(config['id'], league_type_api, league_country)
                            
                            insert_league = text("""
                                INSERT INTO leagues (id, external_id, name, country, season,
                                    league_type, team_type, competition_type, importance)
                                VALUES (gen_random_uuid(), :external_id, :name, :country, :season,
                                    :league_type, :team_type, :competition_type, :importance)
                                RETURNING id
                            """)
                            league_result = await session.execute(insert_league, {
                                'external_id': config['id'],
                                'name': league_name,
                                'country': fixture['league']['country'],
                                'season': config['season'],
                                'league_type': league_type_api,
                                'team_type': ctx.team_type,
                                'competition_type': ctx.competition_type,
                                'importance': ctx.importance,
                            })
                            league_id = league_result.scalar()
                        else:
                            league_id = league_row[0]
                            # Lazy backfill: si la liga no tiene contexto, clasificarla
                            ctx_check = await session.execute(text(
                                "SELECT competition_type FROM leagues WHERE id = :lid"
                            ), {'lid': league_id})
                            if not ctx_check.scalar():
                                from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                                league_type_api = fixture['league'].get('type', 'League')
                                league_country = fixture['league'].get('country', 'Unknown')
                                ctx = CompetitiveContextClassifier.classify(config['id'], league_type_api, league_country)
                                await session.execute(text("""
                                    UPDATE leagues SET league_type = :lt, team_type = :tt,
                                        competition_type = :ct, importance = :imp
                                    WHERE id = :lid
                                """), {'lt': league_type_api, 'tt': ctx.team_type,
                                       'ct': ctx.competition_type, 'imp': ctx.importance, 'lid': league_id})
                        
                        # Insertar partido
                        insert_query = text("""
                            INSERT INTO matches (
                                id, external_id, league_id, league_name, home_team, away_team, 
                                fecha, status
                            ) VALUES (
                                gen_random_uuid(), :external_id, :league_id, :league_name, :home_team, :away_team,
                                :fecha, :status
                            )
                            RETURNING id
                        """)
                        
                        result = await session.execute(insert_query, {
                            'external_id': fixture_id,
                            'league_id': league_id,
                            'league_name': league_name,
                            'home_team': home_team,
                            'away_team': away_team,
                            'fecha': fecha_utc,
                            'status': status
                        })
                        new_match_id = result.scalar()
                        
                        # Crear mapeo para el nuevo partido
                        mapping_query = text("""
                            INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                            VALUES (:internal_match_id, :source, :external_id)
                            ON CONFLICT (source, external_id) DO NOTHING
                        """)
                        await session.execute(mapping_query, {
                            'internal_match_id': new_match_id,
                            'source': 'api_football',
                            'external_id': fixture_id
                        })
                        
                        new_count += 1
                
                await session.commit()
            
            print(f"    Nuevos: {new_count}, Actualizados: {updated_count}\n")
            total_new += new_count
            total_updated += updated_count
            
        except Exception as e:
            print(f"  ✗ Error: {e}\n")
            continue
    
    # The Odds API ELIMINADA - solo API-Football como fuente de datos
    
    await db.close()
    
    print('='*80)
    print('RESUMEN')
    print('='*80)
    print(f"Fixtures nuevos: {total_new}")
    print(f"Fixtures actualizados: {total_updated}")
    print(f"Total procesados: {total_new + total_updated}")
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(sync_calendars())
