#!/usr/bin/env python3
"""Debug para ver qué nombres están en DB vs API."""

import asyncio
import os
from datetime import date
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text

load_dotenv()

async def debug_names():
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
        connection_timeout=5,
        read_timeout=30,
        rate_limit_per_minute=100
    )
    
    db = DatabaseManager(db_config)
    api = APIClient(api_config)
    
    await db.initialize()
    
    # Obtener picks pendientes de Europa League
    async with db._get_session() as session:
        query = text("""
            SELECT DISTINCT
                vp.home_team,
                vp.away_team,
                vp.competition,
                m.external_id,
                m.status,
                m.home_goals,
                m.away_goals,
                m.fecha
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.result IS NULL
            AND vp.competition IN ('UEFA Europa League', 'UEFA Europa Conference League')
            ORDER BY m.fecha
            LIMIT 5
        """)
        
        result = await session.execute(query)
        picks = result.fetchall()
        
        print(f"\n{'='*80}")
        print("PICKS PENDIENTES EN DB")
        print(f"{'='*80}\n")
        
        for pick in picks:
            print(f"DB: {pick[0]} vs {pick[1]}")
            print(f"    Liga: {pick[2]}")
            print(f"    External ID: {pick[3]}")
            print(f"    Status: {pick[4]}")
            print(f"    Fecha: {pick[7]}")
            print()
    
    # Consultar API-Football por Europa League
    print(f"{'='*80}")
    print("CONSULTANDO API-FOOTBALL - UEFA Europa League")
    print(f"{'='*80}\n")
    
    response = await api.get_fixtures(
        league_id=3,  # Europa League
        season=2025,
        from_date='2026-03-12',
        to_date='2026-03-12'
    )
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        print(f"Encontrados {len(fixtures)} partidos\n")
        
        for fixture in fixtures[:5]:
            home = fixture['teams']['home']['name']
            away = fixture['teams']['away']['name']
            status = fixture['fixture']['status']['short']
            home_goals = fixture['goals']['home']
            away_goals = fixture['goals']['away']
            fixture_id = fixture['fixture']['id']
            
            print(f"API: {home} vs {away}")
            print(f"    Fixture ID: {fixture_id}")
            print(f"    Status: {status}")
            if home_goals is not None:
                print(f"    Resultado: {home_goals}-{away_goals}")
            print()
    else:
        print("Sin datos de API")
    
    # Consultar por fixture ID específico
    print(f"{'='*80}")
    print("CONSULTANDO POR FIXTURE ID ESPECÍFICO")
    print(f"{'='*80}\n")
    
    # Obtener un external_id de la DB
    async with db._get_session() as session:
        query = text("""
            SELECT m.external_id, m.home_team, m.away_team
            FROM matches m
            JOIN value_picks vp ON vp.match_id = m.id
            WHERE vp.result IS NULL
            AND vp.competition = 'UEFA Europa League'
            LIMIT 1
        """)
        
        result = await session.execute(query)
        row = result.fetchone()
        
        if row:
            external_id = row[0]
            print(f"Buscando fixture {external_id} ({row[1]} vs {row[2]})\n")
            
            response = await api._make_request(
                method="GET",
                endpoint='/fixtures',
                params={'id': external_id}
            )
            
            if response.success and response.data:
                fixtures = response.data.get('response', [])
                if fixtures:
                    fixture = fixtures[0]
                    home = fixture['teams']['home']['name']
                    away = fixture['teams']['away']['name']
                    status = fixture['fixture']['status']['short']
                    home_goals = fixture['goals']['home']
                    away_goals = fixture['goals']['away']
                    
                    print(f"✓ Encontrado en API:")
                    print(f"  {home} vs {away}")
                    print(f"  Status: {status}")
                    if home_goals is not None:
                        print(f"  Resultado: {home_goals}-{away_goals}")
                    print()
                    
                    # Comparar nombres
                    print(f"Comparación de nombres:")
                    print(f"  DB Home: '{row[1]}'")
                    print(f"  API Home: '{home}'")
                    print(f"  Match: {row[1] == home}")
                    print()
                    print(f"  DB Away: '{row[2]}'")
                    print(f"  API Away: '{away}'")
                    print(f"  Match: {row[2] == away}")
                else:
                    print("✗ No encontrado en API")
            else:
                print(f"✗ Error: {response.error}")
    
    await api.close()
    await db.close()

if __name__ == '__main__':
    asyncio.run(debug_names())
