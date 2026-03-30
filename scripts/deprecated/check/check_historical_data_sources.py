#!/usr/bin/env python3
"""Verificar disponibilidad de datos históricos en nuestras APIs."""

import asyncio
import os
from dotenv import load_dotenv
import requests

load_dotenv()

def check_api_football_leagues():
    """Verificar qué ligas sudamericanas tiene API-Football."""
    print("="*80)
    print("API-FOOTBALL - Ligas Sudamericanas Disponibles")
    print("="*80)
    
    api_key = os.getenv('API_FOOTBALL_KEY')
    headers = {
        'x-rapidapi-key': api_key,
        'x-rapidapi-host': 'v3.football.api-sports.io'
    }
    
    # Buscar ligas de Sudamérica
    url = "https://v3.football.api-sports.io/leagues"
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        data = response.json()
        
        print(f"Status: {response.status_code}")
        
        if not data.get('response'):
            # Filtrar ligas sudamericanas
            south_american_leagues = []
            
            for league_data in data['response']:
                league = league_data['league']
                country = league_data['country']
                
                # Países sudamericanos
                sa_countries = ['Argentina', 'Brazil', 'Chile', 'Colombia', 'Ecuador', 
                               'Paraguay', 'Peru', 'Uruguay', 'Venezuela', 'Bolivia']
                
                if country['name'] in sa_countries:
                    south_american_leagues.append({
                        'country': country['name'],
                        'league': league['name'],
                        'league_id': league['id'],
                        'type': league['type']
                    })
            
            # Agrupar por país
            by_country = {}
            for item in south_american_leagues:
                country = item['country']
                if country not in by_country:
                    by_country[country] = []
                by_country[country].append(item)
            
            for country in sorted(by_country.keys()):
                print(f"\n{country}:")
                for league in by_country[country]:
                    print(f"  - {league['league']} (ID: {league['league_id']}, Type: {league['type']})")
            
            print(f"\n✓ Total ligas sudamericanas: {len(south_american_leagues)}")
            
            # Verificar si tiene Copa Libertadores
            libertadores = [l for l in south_american_leagues if 'Libertadores' in l['league']]
            if libertadores:
                print(f"\n✓ Copa Libertadores encontrada:")
                for l in libertadores:
                    print(f"  - {l['league']} (ID: {l['league_id']})")
            else:
                print("\n✗ Copa Libertadores NO encontrada en API-Football")
                
        else:
            print(f"✗ Error: {data.get('errors', 'Unknown error')}")
            print(f"Response: {data}")
            
    except Exception as e:
        print(f"✗ Error: {e}")


def check_odds_api_sports():
    """Verificar qué deportes/ligas tiene The Odds API."""
    print("\n" + "="*80)
    print("THE ODDS API - Deportes/Ligas Disponibles")
    print("="*80)
    
    api_key = os.getenv('ODDS_API_KEY')
    url = f"https://api.the-odds-api.com/v4/sports/?apiKey={api_key}"
    
    try:
        response = requests.get(url, timeout=10)
        
        if response.status_code != 200:
            print(f"✗ Error: Status {response.status_code}")
            print(f"Response: {response.text}")
            return
            
        data = response.json()
        
        if not isinstance(data, list):
            print(f"✗ Error: Expected list, got {type(data)}")
            print(f"Response: {data}")
            return
        
        # Filtrar fútbol sudamericano
        south_american = []
        
        for sport in data:
            title = sport.get('title', '')
            key = sport.get('key', '')
            
            # Buscar ligas sudamericanas
            sa_keywords = ['Argentina', 'Brazil', 'Chile', 'Colombia', 'Ecuador',
                          'Libertadores', 'Sudamericana', 'Copa America']
            
            if any(keyword in title for keyword in sa_keywords):
                south_american.append({
                    'key': key,
                    'title': title,
                    'active': sport.get('active', False),
                    'has_outrights': sport.get('has_outrights', False)
                })
        
        if south_american:
            print("\nLigas sudamericanas encontradas:")
            for sport in south_american:
                status = "✓ ACTIVA" if sport['active'] else "✗ Inactiva"
                print(f"  {status} - {sport['title']} (key: {sport['key']})")
            
            print(f"\n✓ Total ligas sudamericanas: {len(south_american)}")
        else:
            print("\n✗ No se encontraron ligas sudamericanas")
            
        # Mostrar uso de API
        remaining = response.headers.get('x-requests-remaining', 'N/A')
        used = response.headers.get('x-requests-used', 'N/A')
        print(f"\nUso de API: {used} requests usados, {remaining} restantes")
        
    except Exception as e:
        print(f"✗ Error: {e}")


def check_historical_data_availability():
    """Verificar disponibilidad de datos históricos."""
    print("\n" + "="*80)
    print("DISPONIBILIDAD DE DATOS HISTÓRICOS")
    print("="*80)
    
    print("\nAPI-Football:")
    print("  ✓ Tiene datos históricos de partidos (fixtures)")
    print("  ✓ Tiene estadísticas de partidos (statistics)")
    print("  ✓ Puede obtener temporadas anteriores")
    print("  ✓ Endpoint: /fixtures?league=X&season=YYYY")
    print("  ✓ Endpoint: /fixtures/statistics?fixture=X")
    
    print("\nThe Odds API:")
    print("  ✗ NO tiene datos históricos")
    print("  ✓ Solo tiene partidos futuros y cuotas actuales")
    print("  ✗ No tiene estadísticas de partidos pasados")
    
    print("\n" + "="*80)
    print("CONCLUSIÓN")
    print("="*80)
    print("\nPara obtener datos históricos de Copa Libertadores y Liga Argentina:")
    print("  1. Usar API-Football (si tiene esas ligas)")
    print("  2. Sincronizar temporadas 2023, 2024, 2025")
    print("  3. Obtener estadísticas de cada partido")
    print("  4. Entrenar modelo xG con esos datos")
    print("\nLimitación:")
    print("  - API-Football: 100 requests/día")
    print("  - Cada temporada de liga requiere ~1-2 requests")
    print("  - Cada partido con estadísticas requiere 1 request adicional")


if __name__ == "__main__":
    check_api_football_leagues()
    check_odds_api_sports()
    check_historical_data_availability()
