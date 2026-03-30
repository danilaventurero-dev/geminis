#!/usr/bin/env python3
"""Probar endpoint de odds de API-Football."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig
import json

load_dotenv()

async def main():
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    api_client = APIClient(api_config)
    
    try:
        print("\n" + "="*80)
        print("PROBANDO ENDPOINT DE ODDS - API-FOOTBALL")
        print("="*80 + "\n")
        
        # Probar con un partido de hoy (Champions League por ejemplo)
        # Primero obtener un fixture de hoy
        print("1. Obteniendo fixtures de hoy...")
        
        from datetime import date
        today = date.today().isoformat()
        
        response = await api_client._make_request(
            method="GET",
            endpoint='/fixtures',
            params={
                'date': today,
                'league': 2,  # Champions League
                'season': 2025
            }
        )
        
        if response.success and response.data:
            fixtures = response.data.get('response', [])
            
            if fixtures:
                fixture_id = fixtures[0]['fixture']['id']
                home_team = fixtures[0]['teams']['home']['name']
                away_team = fixtures[0]['teams']['away']['name']
                
                print(f"✓ Fixture encontrado: {home_team} vs {away_team} (ID: {fixture_id})\n")
                
                # Ahora obtener odds para este fixture
                print("2. Obteniendo odds del fixture...")
                
                odds_response = await api_client._make_request(
                    method="GET",
                    endpoint='/odds',
                    params={
                        'fixture': fixture_id
                    }
                )
                
                if odds_response.success and odds_response.data:
                    odds_data = odds_response.data.get('response', [])
                    
                    if odds_data:
                        print(f"✓ Odds encontrados: {len(odds_data)} bookmakers\n")
                        
                        # Mostrar estructura de datos
                        print("="*80)
                        print("ESTRUCTURA DE DATOS DE ODDS")
                        print("="*80 + "\n")
                        
                        # Buscar mercado de totales (Over/Under)
                        for bookmaker_data in odds_data[:3]:  # Mostrar primeros 3 bookmakers
                            bookmaker = bookmaker_data['bookmaker']['name']
                            print(f"\nBookmaker: {bookmaker}")
                            
                            for bet in bookmaker_data['bets']:
                                bet_name = bet['name']
                                
                                # Buscar mercado de totales
                                if 'Goals Over/Under' in bet_name or 'Totals' in bet_name:
                                    print(f"  Mercado: {bet_name}")
                                    
                                    for value in bet['values'][:3]:  # Mostrar primeras 3 líneas
                                        print(f"    {value['value']}: {value['odd']}")
                        
                        # Guardar ejemplo completo en archivo
                        with open('odds_example.json', 'w', encoding='utf-8') as f:
                            json.dump(odds_data[0], f, indent=2, ensure_ascii=False)
                        
                        print("\n✓ Ejemplo completo guardado en 'odds_example.json'")
                    else:
                        print("⚠️  No hay odds disponibles para este fixture")
                else:
                    print(f"⚠️  Error obteniendo odds: {odds_response.error}")
            else:
                print("⚠️  No hay fixtures de Champions League para hoy")
                print("\n3. Probando con fixture específico conocido...")
                
                # Probar con un fixture ID conocido que tenga odds
                test_fixture_id = 1035090  # Ejemplo de fixture
                
                odds_response = await api_client._make_request(
                    method="GET",
                    endpoint='/odds',
                    params={
                        'fixture': test_fixture_id
                    }
                )
                
                if odds_response.success and odds_response.data:
                    odds_data = odds_response.data.get('response', [])
                    
                    if odds_data:
                        print(f"✓ Odds encontrados para fixture {test_fixture_id}")
                        print(f"  Bookmakers disponibles: {len(odds_data)}")
                        
                        # Mostrar mercados disponibles
                        if odds_data:
                            print("\n  Mercados disponibles:")
                            for bet in odds_data[0]['bets']:
                                print(f"    - {bet['name']}")
                        
                        # Guardar ejemplo
                        with open('odds_example.json', 'w', encoding='utf-8') as f:
                            json.dump(odds_data[0], f, indent=2, ensure_ascii=False)
                        
                        print("\n✓ Ejemplo guardado en 'odds_example.json'")
                    else:
                        print("⚠️  No hay odds para este fixture")
        else:
            print(f"⚠️  Error: {response.error}")
        
        print("\n" + "="*80)
        print("INFORMACIÓN SOBRE ENDPOINT DE ODDS")
        print("="*80)
        print("""
API-Football proporciona odds de múltiples bookmakers para cada partido.

Endpoint: /odds
Parámetros:
  - fixture: ID del partido
  - league: ID de la liga
  - season: Temporada
  - date: Fecha específica
  - bookmaker: ID del bookmaker específico
  - bet: ID del tipo de apuesta

Mercados comunes:
  - Match Winner (1X2)
  - Goals Over/Under (Totales)
  - Both Teams Score
  - Asian Handicap
  - Y muchos más...

Para integrar al workflow:
1. Obtener fixtures del día
2. Para cada fixture, obtener odds del mercado "Goals Over/Under"
3. Extraer líneas de goles (2.5, 3.5, etc.) con sus cuotas
4. Guardar en tabla odds_data automáticamente
        """)
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await api_client.close()

if __name__ == "__main__":
    asyncio.run(main())
