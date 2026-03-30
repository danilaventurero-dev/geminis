#!/usr/bin/env python3
"""
Módulo de sincronización de ligas y competiciones.
Uso: py sync_leagues.py [--league NOMBRE] [--season AÑO] [--list]
"""

import asyncio
import os
import sys
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text
import uuid

load_dotenv()

# Configuración de ligas disponibles en API-Football
AVAILABLE_LEAGUES = {
    'Champions League': {'id': 2, 'name': 'UEFA Champions League'},
    'Europa League': {'id': 3, 'name': 'UEFA Europa League'},
    'Conference League': {'id': 848, 'name': 'UEFA Europa Conference League'},
    'Premier League': {'id': 39, 'name': 'Premier League'},
    'La Liga': {'id': 140, 'name': 'La Liga'},
    'Serie A': {'id': 135, 'name': 'Serie A'},
    'Bundesliga': {'id': 78, 'name': 'Bundesliga'},
    'Ligue 1': {'id': 61, 'name': 'Ligue 1'},
    'Liga Argentina': {'id': 128, 'name': 'Liga Argentina'},
    'Brasileirão': {'id': 71, 'name': 'Brasileirão'},
    'Liga Colombiana': {'id': 239, 'name': 'Liga Colombiana'},
    'Primera División Chile': {'id': 265, 'name': 'Primera División'},
    'Copa Libertadores': {'id': 13, 'name': 'Copa Libertadores'},
    'Copa Sudamericana': {'id': 11, 'name': 'Copa Sudamericana'}
}


def generate_league_uuid(league_id: int, season: int) -> str:
    """Generar UUID determinístico para una liga y temporada."""
    seed = f"api_football_{league_id}_{season}"
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))


async def sync_league(league_key: str, season: int = 2025):
    """
    Sincronizar una liga específica desde API-Football y The Odds API.
    
    Args:
        league_key: Clave de la liga en AVAILABLE_LEAGUES
        season: Temporada a sincronizar (default: 2025)
    """
    from src.api_client import APIClient
    from src.config_models import APIConfig, DatabaseConfig
    from src.database_manager import DatabaseManager
    import httpx
    
    if league_key not in AVAILABLE_LEAGUES:
        print(f"❌ Liga '{league_key}' no encontrada")
        print(f"   Usa --list para ver ligas disponibles")
        return False
    
    league_info = AVAILABLE_LEAGUES[league_key]
    league_id = league_info['id']
    league_name = league_info['name']
    
    print(f"\n{'='*80}")
    print(f"SINCRONIZANDO: {league_name} (Temporada {season})")
    print(f"{'='*80}\n")
    
    # Configurar DB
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
    
    fixtures = []
    source = None
    
    try:
        # FUENTE 1: Intentar con API-Football
        api_key = os.getenv('API_FOOTBALL_KEY')
        if api_key:
            print("Intentando con API-Football...")
            
            api_config = APIConfig(
                api_key=api_key,
                api_url='https://v3.football.api-sports.io',
                rate_limit_per_minute=30,
                timeout=30.0
            )
            
            api_client = APIClient(api_config)
            
            try:
                response = await api_client.get_fixtures(
                    league_id=league_id,
                    season=season
                )
                
                if response.success and response.data:
                    fixtures = response.data.get('response', [])
                    if fixtures:
                        source = 'api_football'
                        print(f"✓ API-Football: {len(fixtures)} partidos encontrados\n")
                    else:
                        print("⚠️  API-Football: No hay partidos para esta temporada\n")
            finally:
                await api_client.close()
        
        
        if not fixtures:
            print(f"❌ No se encontraron partidos en ninguna fuente para {league_name} temporada {season}")
            return False
        
        print(f"✓ Encontrados {len(fixtures)} partidos (fuente: {source})\n")
        
        # Generar UUID para la liga
        league_uuid = generate_league_uuid(league_id, season)
        
        # Insertar o actualizar league_mapping y league
        async with db._get_session() as session:
            # Verificar si la liga ya existe
            check_query = text("""
                SELECT id FROM leagues 
                WHERE external_id = :external_id AND season = :season
            """)
            
            result = await session.execute(check_query, {
                'external_id': league_id,
                'season': season
            })
            
            existing_league = result.fetchone()
            
            if existing_league:
                league_uuid = existing_league[0]
                print(f"✓ Liga ya existe en DB: {league_uuid}")
            else:
                # Insertar en leagues
                league_insert = text("""
                    INSERT INTO leagues (id, external_id, name, country, season)
                    VALUES (:id, :external_id, :name, :country, :season)
                    ON CONFLICT (external_id, season) 
                    DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                """)
                
                result = await session.execute(league_insert, {
                    'id': league_uuid,
                    'external_id': league_id,
                    'name': league_name,
                    'country': 'International' if 'UEFA' in league_name else 'Unknown',
                    'season': season
                })
                
                league_uuid = result.fetchone()[0]
                print(f"✓ Liga creada: {league_uuid}")
            
            # Insertar o actualizar mapping
            mapping_query = text("""
                INSERT INTO league_mapping (league_id, canonical_league_name, season, source)
                VALUES (:league_id, :canonical_name, :season, :source)
                ON CONFLICT (league_id) 
                DO UPDATE SET 
                    canonical_league_name = EXCLUDED.canonical_league_name,
                    season = EXCLUDED.season,
                    source = EXCLUDED.source
            """)
            
            await session.execute(mapping_query, {
                'league_id': league_uuid,
                'canonical_name': league_name,
                'season': season,
                'source': source
            })
            
            await session.commit()
            print(f"✓ Mapping actualizado\n")
        
        # Insertar partidos
        print("Insertando partidos en DB...")
        
        inserted = 0
        updated = 0
        
        async with db._get_session() as session:
            for fixture in fixtures:
                fixture_data = fixture['fixture']
                teams = fixture['teams']
                goals = fixture['goals']
                
                # Preparar datos
                match_id = str(uuid.uuid4())
                external_id = int(abs(fixture_data['id']))  # Convertir a int positivo
                home_team = teams['home']['name']
                away_team = teams['away']['name']
                fecha = datetime.fromisoformat(fixture_data['date'].replace('Z', '+00:00')).replace(tzinfo=None)  # Remover timezone
                status = fixture_data['status']['short']
                
                home_goals = goals['home']
                away_goals = goals['away']
                
                # PASO 1: Verificar si este fixture_id ya tiene mapping en match_external_mappings
                mapping_check = text("""
                    SELECT m.id, m.status FROM match_external_mappings mem
                    JOIN matches m ON m.id = mem.internal_match_id
                    WHERE mem.source = 'api_football' AND mem.external_id = :fixture_id
                """)
                mapping_result = await session.execute(mapping_check, {'fixture_id': external_id})
                existing_by_mapping = mapping_result.fetchone()
                
                if existing_by_mapping:
                    # Ya existe — solo actualizar status y goles
                    if existing_by_mapping[1] != status or status == 'FT':
                        await session.execute(text("""
                            UPDATE matches SET status = :status, home_goals = :hg, away_goals = :ag,
                                               updated_at = CURRENT_TIMESTAMP
                            WHERE id = :id
                        """), {'status': status, 'hg': home_goals, 'ag': away_goals, 'id': existing_by_mapping[0]})
                        updated += 1
                    continue
                
                # PASO 2: Verificar si existe por fecha+liga+equipos (evitar duplicados con distinto fixture_id)
                from src.name_normalizer import normalize_name
                dup_check = text("""
                    SELECT id FROM matches
                    WHERE fecha = :fecha AND league_id = :lid
                    AND (
                        (home_team = :home AND away_team = :away)
                        OR (home_team_normalized = :home_norm AND away_team_normalized = :away_norm)
                    )
                """)
                dup_result = await session.execute(dup_check, {
                    'fecha': fecha, 'lid': league_uuid,
                    'home': home_team, 'away': away_team,
                    'home_norm': normalize_name(home_team),
                    'away_norm': normalize_name(away_team)
                })
                existing_by_name = dup_result.fetchone()
                
                if existing_by_name:
                    # Partido existe pero sin mapping para este fixture_id — crear mapping
                    await session.execute(text("""
                        INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                        VALUES (:mid, 'api_football', :fid)
                        ON CONFLICT (source, external_id) DO NOTHING
                    """), {'mid': existing_by_name[0], 'fid': external_id})
                    # Actualizar datos
                    await session.execute(text("""
                        UPDATE matches SET status = :status, home_goals = :hg, away_goals = :ag,
                                           updated_at = CURRENT_TIMESTAMP
                        WHERE id = :id
                    """), {'status': status, 'hg': home_goals, 'ag': away_goals, 'id': existing_by_name[0]})
                    updated += 1
                    continue
                
                # PASO 3: No existe — insertar nuevo partido
                query = text("""
                    INSERT INTO matches (
                        id, external_id, league_id, league_name,
                        home_team, away_team, fecha, status,
                        home_goals, away_goals
                    ) VALUES (
                        :id, :external_id, :league_id, :league_name,
                        :home_team, :away_team, :fecha, :status,
                        :home_goals, :away_goals
                    )
                    ON CONFLICT (external_id) DO NOTHING
                    RETURNING id
                """)
                
                result = await session.execute(query, {
                    'id': match_id,
                    'external_id': external_id,
                    'league_id': league_uuid,
                    'league_name': league_name,
                    'home_team': home_team,
                    'away_team': away_team,
                    'fecha': fecha,
                    'status': status,
                    'home_goals': home_goals,
                    'away_goals': away_goals
                })
                
                new_row = result.fetchone()
                if new_row:
                    # Crear mapping para el nuevo partido
                    await session.execute(text("""
                        INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                        VALUES (:mid, 'api_football', :fid)
                        ON CONFLICT (source, external_id) DO NOTHING
                    """), {'mid': new_row[0], 'fid': external_id})
                    inserted += 1
            
            await session.commit()
        
        print(f"\n✓ Sincronización completada:")
        print(f"  - Partidos nuevos: {inserted}")
        print(f"  - Partidos actualizados: {updated}")
        print(f"  - Total: {len(fixtures)}\n")
        
        # Actualizar columnas normalizadas
        print("Actualizando columnas normalizadas...")
        
        from src.name_normalizer import normalize_name
        
        async with db._get_session() as session:
            update_query = text("""
                UPDATE matches
                SET home_team_normalized = :home_norm,
                    away_team_normalized = :away_norm,
                    league_name_normalized = :league_norm
                WHERE league_id = :league_id
                AND (home_team_normalized IS NULL OR away_team_normalized IS NULL)
            """)
            
            await session.execute(update_query, {
                'home_norm': None,  # Se actualizará por lote
                'away_norm': None,
                'league_norm': normalize_name(league_name),
                'league_id': league_uuid
            })
            
            # Actualizar por lote
            matches_query = text("""
                SELECT id, home_team, away_team
                FROM matches
                WHERE league_id = :league_id
            """)
            
            result = await session.execute(matches_query, {'league_id': league_uuid})
            matches = result.fetchall()
            
            for match in matches:
                await session.execute(text("""
                    UPDATE matches
                    SET home_team_normalized = :home_norm,
                        away_team_normalized = :away_norm
                    WHERE id = :match_id
                """), {
                    'match_id': match[0],
                    'home_norm': normalize_name(match[1]),
                    'away_norm': normalize_name(match[2])
                })
            
            await session.commit()
        
        print(f"✓ Columnas normalizadas actualizadas\n")
        
        return True
    
    except Exception as e:
        print(f"❌ Error durante sincronización: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        await api_client.close()
        await db.close()


def list_available_leagues():
    """Mostrar ligas disponibles para sincronizar."""
    print("\n" + "="*80)
    print("LIGAS DISPONIBLES PARA SINCRONIZAR")
    print("="*80 + "\n")
    
    for key, info in AVAILABLE_LEAGUES.items():
        print(f"  {key}")
        print(f"    Nombre: {info['name']}")
        print(f"    ID API-Football: {info['id']}")
        print()


async def discover_all_leagues():
    """Descubrir todas las ligas disponibles en API-Football."""
    from src.api_client import APIClient
    from src.config_models import APIConfig
    
    api_key = os.getenv('API_FOOTBALL_KEY')
    if not api_key:
        print("❌ API_FOOTBALL_KEY no configurada en .env")
        return
    
    print("\n" + "="*80)
    print("DESCUBRIENDO TODAS LAS LIGAS EN API-FOOTBALL")
    print("="*80 + "\n")
    
    api_config = APIConfig(
        api_key=api_key,
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        print("Consultando API-Football...")
        
        # Obtener todas las ligas
        response = await api_client._make_request(
            method="GET",
            endpoint='/leagues',
            params={}
        )
        
        if not response.success or not response.data:
            print(f"❌ Error: {response.error}")
            return
        
        leagues = response.data.get('response', [])
        
        if not leagues:
            print("❌ No se encontraron ligas")
            return
        
        print(f"✓ Encontradas {len(leagues)} ligas\n")
        
        # Agrupar por país
        leagues_by_country = {}
        for item in leagues:
            league = item['league']
            country = item['country']
            
            country_name = country['name']
            if country_name not in leagues_by_country:
                leagues_by_country[country_name] = []
            
            leagues_by_country[country_name].append({
                'id': league['id'],
                'name': league['name'],
                'type': league['type']
            })
        
        # Mostrar por país
        print("="*80)
        print("LIGAS POR PAÍS")
        print("="*80 + "\n")
        
        for country in sorted(leagues_by_country.keys()):
            country_leagues = leagues_by_country[country]
            print(f"\n{country} ({len(country_leagues)} ligas):")
            
            for league in country_leagues:
                print(f"  - {league['name']} (ID: {league['id']}, Tipo: {league['type']})")
        
        # Resumen
        print("\n" + "="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        
        total_countries = len(leagues_by_country)
        total_leagues = len(leagues)
        
        # Contar por tipo
        types = {}
        for item in leagues:
            league_type = item['league']['type']
            types[league_type] = types.get(league_type, 0) + 1
        
        print(f"Total países: {total_countries}")
        print(f"Total ligas: {total_leagues}")
        print(f"\nPor tipo:")
        for league_type, count in sorted(types.items()):
            print(f"  - {league_type}: {count}")
        
        print()
    
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await api_client.close()


async def main():
    """Punto de entrada principal."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Sincronizar ligas desde API-Football',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  py sync_leagues.py --list
  py sync_leagues.py --discover
  py sync_leagues.py --league "Europa League"
  py sync_leagues.py --league "Conference League" --season 2025
  py sync_leagues.py --league "Liga Colombiana" --season 2025
        """
    )
    
    parser.add_argument('--list', action='store_true', help='Listar ligas pre-configuradas')
    parser.add_argument('--discover', action='store_true', help='Descubrir todas las ligas en API-Football')
    parser.add_argument('--league', type=str, help='Nombre de la liga a sincronizar')
    parser.add_argument('--season', type=int, default=2025, help='Temporada (default: 2025)')
    
    args = parser.parse_args()
    
    if args.list:
        list_available_leagues()
        return
    
    if args.discover:
        await discover_all_leagues()
        return
    
    if not args.league:
        print("\n❌ Debes especificar una liga con --league, usar --list o --discover")
        parser.print_help()
        return
    
    success = await sync_league(args.league, args.season)
    
    if success:
        print("="*80)
        print("✓ SINCRONIZACIÓN EXITOSA")
        print("="*80 + "\n")
    else:
        print("="*80)
        print("❌ SINCRONIZACIÓN FALLIDA")
        print("="*80 + "\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
