#!/usr/bin/env python3
"""Verificar nombres del partido de Porto."""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from sqlalchemy import text

load_dotenv()

def normalize_name(name: str) -> str:
    """Normalizar nombre a mayúsculas sin acentos."""
    import unicodedata
    # Remover acentos
    name = ''.join(
        c for c in unicodedata.normalize('NFD', name)
        if unicodedata.category(c) != 'Mn'
    )
    # Convertir a mayúsculas
    return name.upper()

async def check_names():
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
    
    print(f"\n{'='*80}")
    print("PARTIDO DE PORTO EN BASE DE DATOS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                m.home_team,
                m.away_team,
                m.league_name,
                m.status,
                m.fecha,
                m.external_id
            FROM matches m
            WHERE (m.home_team ILIKE '%porto%' OR m.away_team ILIKE '%porto%')
            AND m.fecha::date = '2026-03-12'
            AND m.league_name = 'UEFA Europa League'
        """)
        
        result = await session.execute(query)
        matches = result.fetchall()
        
        for match in matches:
            print(f"Home: '{match[0]}'")
            print(f"Away: '{match[1]}'")
            print(f"Liga: {match[2]}")
            print(f"Status: {match[3]}")
            print(f"Fecha: {match[4]}")
            print(f"External ID: {match[5]}")
            print()
            print(f"Home normalizado: '{normalize_name(match[0])}'")
            print(f"Away normalizado: '{normalize_name(match[1])}'")
            print()
    
    print(f"{'='*80}")
    print("PARTIDO DE PORTO EN API-FOOTBALL")
    print(f"{'='*80}\n")
    
    response = await api.get_fixtures(
        league_id=3,  # Europa League
        season=2025,
        from_date='2026-03-12',
        to_date='2026-03-12'
    )
    
    if response.success and response.data:
        fixtures = response.data.get('response', [])
        
        for fixture in fixtures:
            home = fixture['teams']['home']['name']
            away = fixture['teams']['away']['name']
            
            if 'Porto' in home or 'Porto' in away:
                status = fixture['fixture']['status']['short']
                home_goals = fixture['goals']['home']
                away_goals = fixture['goals']['away']
                fixture_id = fixture['fixture']['id']
                
                print(f"Home: '{home}'")
                print(f"Away: '{away}'")
                print(f"Status: {status}")
                print(f"Resultado: {home_goals}-{away_goals}")
                print(f"Fixture ID: {fixture_id}")
                print()
                print(f"Home normalizado: '{normalize_name(home)}'")
                print(f"Away normalizado: '{normalize_name(away)}'")
                print()
    
    print(f"{'='*80}")
    print("COMPARACIÓN")
    print(f"{'='*80}\n")
    
    # Obtener nombres de DB
    async with db._get_session() as session:
        query = text("""
            SELECT home_team, away_team
            FROM matches
            WHERE (home_team ILIKE '%porto%' OR away_team ILIKE '%porto%')
            AND fecha::date = '2026-03-12'
            AND league_name = 'UEFA Europa League'
            LIMIT 1
        """)
        
        result = await session.execute(query)
        db_match = result.fetchone()
    
    if db_match and response.success:
        db_home_norm = normalize_name(db_match[0])
        db_away_norm = normalize_name(db_match[1])
        
        fixtures = response.data.get('response', [])
        for fixture in fixtures:
            home = fixture['teams']['home']['name']
            away = fixture['teams']['away']['name']
            
            if 'Porto' in home or 'Porto' in away:
                api_home_norm = normalize_name(home)
                api_away_norm = normalize_name(away)
                
                print(f"DB Home: '{db_match[0]}' -> '{db_home_norm}'")
                print(f"API Home: '{home}' -> '{api_home_norm}'")
                print(f"Match: {db_home_norm == api_home_norm}")
                print()
                print(f"DB Away: '{db_match[1]}' -> '{db_away_norm}'")
                print(f"API Away: '{away}' -> '{api_away_norm}'")
                print(f"Match: {db_away_norm == api_away_norm}")
                print()
                
                if db_home_norm != api_home_norm:
                    print(f"❌ HOME NO COINCIDE:")
                    print(f"   DB: '{db_home_norm}'")
                    print(f"   API: '{api_home_norm}'")
                    print(f"   Diferencia: {set(db_home_norm) - set(api_home_norm)}")
                
                if db_away_norm != api_away_norm:
                    print(f"❌ AWAY NO COINCIDE:")
                    print(f"   DB: '{db_away_norm}'")
                    print(f"   API: '{api_away_norm}'")
                    print(f"   Diferencia: {set(db_away_norm) - set(api_away_norm)}")
    
    await api.close()
    await db.close()

if __name__ == '__main__':
    asyncio.run(check_names())
