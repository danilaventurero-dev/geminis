#!/usr/bin/env python3
"""Comparar eficiencia: Paginación por liga vs consulta directa por fixture."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig
import time

load_dotenv()


async def test_pagination_approach():
    """Probar consultar todas las páginas de una liga."""
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    league_id = 140
    season = 2025
    target_fixture = 1391089
    
    print("\n" + "="*80)
    print("ENFOQUE 1: PAGINACIÓN POR LIGA")
    print("="*80 + "\n")
    
    start_time = time.time()
    total_fixtures = 0
    found = False
    page = 1
    api_calls = 0
    
    while True:
        print(f"📄 Consultando página {page}...")
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': league_id,
                'season': season,
                'page': page
            }
        )
        
        api_calls += 1
        
        if not response.success or not response.data:
            print(f"❌ Error en página {page}")
            break
        
        paging = response.data.get('paging', {})
        current_page = paging.get('current', 1)
        total_pages = paging.get('total', 1)
        
        odds_list = response.data.get('response', [])
        total_fixtures += len(odds_list)
        
        print(f"   Página {current_page}/{total_pages}")
        print(f"   Fixtures en esta página: {len(odds_list)}")
        
        # Buscar nuestro fixture
        for odds_item in odds_list:
            if odds_item['fixture']['id'] == target_fixture:
                found = True
                print(f"   ✅ ENCONTRADO fixture {target_fixture}!")
                break
        
        if found or current_page >= total_pages:
            break
        
        page += 1
        await asyncio.sleep(0.5)  # Rate limiting
    
    elapsed = time.time() - start_time
    
    print(f"\n📊 Resumen Enfoque 1:")
    print(f"   Llamadas API: {api_calls}")
    print(f"   Total fixtures procesados: {total_fixtures}")
    print(f"   Fixture encontrado: {'✅ Sí' if found else '❌ No'}")
    print(f"   Tiempo: {elapsed:.2f}s")
    
    print("\n" + "="*80)
    print("ENFOQUE 2: CONSULTA DIRECTA POR FIXTURE")
    print("="*80 + "\n")
    
    start_time = time.time()
    
    print(f"🎯 Consultando fixture {target_fixture} directamente...")
    
    response = await api_client.get_fixture_odds(fixture_id=target_fixture)
    
    api_calls_direct = 1
    found_direct = False
    
    if response.success and response.data:
        odds_list = response.data.get('response', [])
        if odds_list:
            found_direct = True
            print(f"   ✅ ENCONTRADO con {len(odds_list[0].get('bookmakers', []))} bookmakers")
    
    elapsed_direct = time.time() - start_time
    
    print(f"\n📊 Resumen Enfoque 2:")
    print(f"   Llamadas API: {api_calls_direct}")
    print(f"   Fixture encontrado: {'✅ Sí' if found_direct else '❌ No'}")
    print(f"   Tiempo: {elapsed_direct:.2f}s")
    
    print("\n" + "="*80)
    print("COMPARACIÓN")
    print("="*80)
    print(f"\nPara obtener odds de 1 fixture:")
    print(f"  Paginación:  {api_calls} llamadas, {elapsed:.2f}s")
    print(f"  Directo:     {api_calls_direct} llamadas, {elapsed_direct:.2f}s")
    print(f"  Ahorro:      {api_calls - api_calls_direct} llamadas, {elapsed - elapsed_direct:.2f}s")
    
    print(f"\nPara obtener odds de 6 fixtures (como hoy):")
    print(f"  Paginación:  {api_calls} llamadas (todas las páginas una vez)")
    print(f"  Directo:     {6 * api_calls_direct} llamadas (1 por fixture)")
    
    if api_calls < 6:
        print(f"\n✅ PAGINACIÓN es más eficiente para múltiples fixtures")
        print(f"   Recomendación: Usar paginación y cachear resultados")
    else:
        print(f"\n✅ CONSULTA DIRECTA es más eficiente")
        print(f"   Recomendación: Consultar cada fixture individualmente")
    
    await api_client.close()


if __name__ == '__main__':
    asyncio.run(test_pagination_approach())
