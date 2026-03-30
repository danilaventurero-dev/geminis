#!/usr/bin/env python3
"""Debuggear por qué no encuentra odds para partidos de hoy."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc, format_chile_datetime
from sqlalchemy import text
load_dotenv()

async def debug():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    print(f"\n{'='*80}")
    print(f"DEBUG: PARTIDOS DE HOY ({today_chile})")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Obtener partidos de hoy
        query = text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.fecha, m.external_id,
                   mem.external_id as mapped_id
            FROM matches m
            LEFT JOIN match_external_mappings mem ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            AND m.status = 'NS'
            ORDER BY m.league_name, m.fecha
        """)
        result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
        matches = result.fetchall()
        
        print(f"Total partidos: {len(matches)}\n")
        
        for m in matches:
            match_id, home, away, league, fecha, external_id, mapped_id = m
            fecha_chile = format_chile_datetime(fecha)
            
            print(f"{home} vs {away}")
            print(f"  Liga: {league}")
            print(f"  Fecha Chile: {fecha_chile}")
            print(f"  external_id en matches: {external_id}")
            print(f"  external_id en mappings: {mapped_id}")
            
            if external_id != mapped_id:
                if mapped_id is None:
                    print(f"  ⚠️  NO TIENE MAPEO!")
                else:
                    print(f"  ⚠️  IDs NO COINCIDEN!")
            else:
                print(f"  ✓ Mapeo correcto")
            
            print()
    
    # Ahora verificar si API-Football tiene odds para estos partidos
    print(f"\n{'='*80}")
    print("VERIFICANDO ODDS EN API-FOOTBALL")
    print(f"{'='*80}\n")
    
    from src.api_client import APIClient
    from src.config_models import APIConfig
    
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit=30
    )
    api = APIClient(api_config)
    
    # Verificar La Liga (140)
    print("Consultando odds de La Liga (140, season 2025)...")
    response = await api._make_request(
        method="GET",
        endpoint='/odds',
        params={'league': 140, 'season': 2025}
    )
    
    if response.success and response.data:
        odds_list = response.data.get('response', [])
        print(f"  Total fixtures con odds: {len(odds_list)}\n")
        
        # Ver qué fixtures tienen odds hoy
        print(f"  Fixtures con odds para hoy (2026-03-13):\n")
        found_today = False
        
        for odds_item in odds_list:
            fixture_id = odds_item['fixture']['id']
            fixture_date = odds_item['fixture']['date']
            
            # Solo mostrar partidos de hoy
            if '2026-03-13' in fixture_date:
                found_today = True
                league = odds_item.get('league', {})
                home_team = league.get('name', 'N/A')
                has_bookmakers = len(odds_item.get('bookmakers', [])) > 0
                
                print(f"  Fixture {fixture_id}:")
                print(f"    Fecha: {fixture_date}")
                print(f"    Bookmakers: {len(odds_item.get('bookmakers', []))}")
                print()
        
        if not found_today:
            print(f"  ⚠️  No hay fixtures con odds para hoy en La Liga\n")
            print(f"  Mostrando todos los fixtures disponibles:\n")
            for odds_item in odds_list[:5]:  # Solo primeros 5
                fixture_id = odds_item['fixture']['id']
                fixture_date = odds_item['fixture']['date']
                print(f"  Fixture {fixture_id}: {fixture_date}")
            print()
    else:
        print(f"  Error: {response.error}\n")
    
    await api.close()
    await db.close()

asyncio.run(debug())
