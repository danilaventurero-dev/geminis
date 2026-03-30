#!/usr/bin/env python3
"""
Corregir external_ids de ligas y re-sincronizar fixtures.
"""

import asyncio
import os
import uuid
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient

load_dotenv()

async def fix_league_ids():
    """Corregir external_ids de ligas incorrectos."""
    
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
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    db = DatabaseManager(db_config)
    api_client = APIClient(api_config)
    
    try:
        await db.initialize()
        
        print(f"\n{'='*80}")
        print("CORRIGIENDO EXTERNAL IDs DE LIGAS")
        print(f"{'='*80}\n")
        
        # Mapeo de correcciones
        corrections = {
            'Liga Argentina': {
                'old_id': 999,
                'new_id': 128,
                'country': 'Argentina',
                'season': 2026
            },
            'Brasileirão': {
                'old_id': 180846529,
                'new_id': 71,
                'country': 'Brazil',
                'season': 2026
            }
        }
        
        async with db._get_session() as session:
            for league_name, correction in corrections.items():
                print(f"Corrigiendo {league_name}...")
                print(f"   Old ID: {correction['old_id']} → New ID: {correction['new_id']}")
                
                # Actualizar external_id de la liga
                update_query = text("""
                    UPDATE leagues 
                    SET external_id = :new_id
                    WHERE name = :league_name
                """)
                
                await session.execute(update_query, {
                    'new_id': correction['new_id'],
                    'league_name': league_name
                })
                
                print(f"   ✓ External ID actualizado\n")
            
            await session.commit()
        
        print(f"{'='*80}")
        print("RE-SINCRONIZANDO FIXTURES")
        print(f"{'='*80}\n")
        
        for league_name, correction in corrections.items():
            print(f"\nSincronizando {league_name} (ID: {correction['new_id']}, Season: {correction['season']})...")
            
            # Obtener fixtures de la API
            response = await api_client._make_request(
                method="GET",
                endpoint='/fixtures',
                params={
                    'league': correction['new_id'],
                    'season': correction['season']
                }
            )
            
            if not response.success:
                print(f"   ❌ Error: {response.error}")
                continue
            
            fixtures = response.data.get('response', [])
            print(f"   Fixtures encontrados: {len(fixtures)}")
            
            if not fixtures:
                print(f"   ⚠️  No hay fixtures disponibles")
                continue
            
            # Obtener league_id de la base de datos
            async with db._get_session() as session:
                league_query = text("""
                    SELECT id FROM leagues WHERE name = :league_name
                """)
                result = await session.execute(league_query, {'league_name': league_name})
                league_row = result.fetchone()
                
                if not league_row:
                    print(f"   ❌ Liga no encontrada en DB")
                    continue
                
                league_id = league_row[0]
                
                # Insertar/actualizar fixtures
                inserted = 0
                updated = 0
                
                for fixture in fixtures:
                    fixture_id = fixture['fixture']['id']
                    home_team = fixture['teams']['home']['name'].upper()
                    away_team = fixture['teams']['away']['name'].upper()
                    # Convertir a UTC naive (sin timezone info)
                    match_date = datetime.fromisoformat(fixture['fixture']['date'].replace('Z', '+00:00')).replace(tzinfo=None)
                    status = fixture['fixture']['status']['short']
                    
                    # Verificar si el fixture ya existe
                    check_query = text("""
                        SELECT id FROM matches 
                        WHERE external_id = :external_id
                    """)
                    result = await session.execute(check_query, {'external_id': fixture_id})
                    existing = result.fetchone()
                    
                    if existing:
                        # Actualizar
                        update_query = text("""
                            UPDATE matches 
                            SET home_team = :home_team,
                                away_team = :away_team,
                                fecha = :fecha,
                                status = :status,
                                league_id = :league_id,
                                league_name = :league_name
                            WHERE external_id = :external_id
                        """)
                        
                        await session.execute(update_query, {
                            'home_team': home_team,
                            'away_team': away_team,
                            'fecha': match_date,
                            'status': status,
                            'league_id': str(league_id),
                            'league_name': league_name,
                            'external_id': fixture_id
                        })
                        updated += 1
                    else:
                        # Insertar con UUID generado
                        match_id = str(uuid.uuid4())
                        insert_query = text("""
                            INSERT INTO matches (
                                id, external_id, home_team, away_team, fecha, 
                                status, league_id, league_name
                            ) VALUES (
                                :id, :external_id, :home_team, :away_team, :fecha,
                                :status, :league_id, :league_name
                            )
                        """)
                        
                        await session.execute(insert_query, {
                            'id': match_id,
                            'external_id': fixture_id,
                            'home_team': home_team,
                            'away_team': away_team,
                            'fecha': match_date,
                            'status': status,
                            'league_id': str(league_id),
                            'league_name': league_name
                        })
                        inserted += 1
                
                await session.commit()
                
                print(f"   ✓ Fixtures insertados: {inserted}")
                print(f"   ✓ Fixtures actualizados: {updated}")
        
        print(f"\n{'='*80}")
        print("VERIFICANDO PARTIDOS DE HOY")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    league_name,
                    home_team,
                    away_team,
                    external_id,
                    fecha
                FROM matches 
                WHERE status = 'NS' 
                AND DATE(fecha AT TIME ZONE 'UTC' AT TIME ZONE 'America/Santiago') = CURRENT_DATE
                AND league_name IN ('Liga Argentina', 'Brasileirão')
                ORDER BY league_name, fecha
            """)
            
            result = await session.execute(query)
            matches = result.fetchall()
            
            if matches:
                print(f"Partidos de hoy con nuevos IDs:\n")
                for match in matches:
                    print(f"{match[0]}:")
                    print(f"   {match[1]} vs {match[2]}")
                    print(f"   External ID: {match[3]}")
                    print(f"   Fecha: {match[4]}")
                    print()
            else:
                print("⚠️  No hay partidos de hoy para estas ligas")
        
        print(f"{'='*80}")
        print("✅ CORRECCIÓN COMPLETADA")
        print(f"{'='*80}\n")
        print("Ahora puedes ejecutar: py cli.py predict")
        print()
    
    finally:
        await api_client.close()
        await db.close()

if __name__ == '__main__':
    asyncio.run(fix_league_ids())
