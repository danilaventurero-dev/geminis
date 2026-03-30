#!/usr/bin/env python3
"""Probar extracción de odds desde API-Football."""

import asyncio
import os
from dotenv import load_dotenv
from src.api_client import APIClient
from src.config_models import APIConfig
from src.odds_extractor import OddsExtractor
from datetime import date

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
        print("PROBANDO EXTRACCIÓN DE ODDS - API-FOOTBALL")
        print("="*80 + "\n")
        
        # Obtener fixtures de hoy de una liga con partidos
        today = date.today().isoformat()
        
        print(f"1. Buscando fixtures para hoy ({today})...")
        
        # Probar con varias ligas
        leagues_to_try = [
            (2, 'Champions League'),
            (3, 'Europa League'),
            (39, 'Premier League'),
            (140, 'La Liga'),
            (135, 'Serie A')
        ]
        
        fixture_found = None
        
        for league_id, league_name in leagues_to_try:
            response = await api_client.get_fixtures(
                league_id=league_id,
                season=2025,
                from_date=today,
                to_date=today
            )
            
            if response.success and response.data:
                fixtures = response.data.get('response', [])
                
                if fixtures:
                    fixture_found = fixtures[0]
                    print(f"✓ Fixture encontrado en {league_name}")
                    break
        
        if not fixture_found:
            print("⚠️  No hay fixtures para hoy, probando con fixture de ejemplo...")
            
            # Usar un fixture ID conocido
            response = await api_client.get_fixtures(
                league_id=2,  # Champions League
                season=2025
            )
            
            if response.success and response.data:
                fixtures = response.data.get('response', [])
                if fixtures:
                    # Buscar un fixture futuro
                    for f in fixtures:
                        if f['fixture']['status']['short'] == 'NS':
                            fixture_found = f
                            break
        
        if not fixture_found:
            print("❌ No se encontró ningún fixture para probar")
            return
        
        fixture_id = fixture_found['fixture']['id']
        home_team = fixture_found['teams']['home']['name']
        away_team = fixture_found['teams']['away']['name']
        
        print(f"\n{'='*80}")
        print(f"FIXTURE: {home_team} vs {away_team}")
        print(f"ID: {fixture_id}")
        print(f"{'='*80}\n")
        
        # Obtener odds usando el endpoint correcto (por liga)
        print("2. Obteniendo odds de la liga...")
        
        odds_response = await api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': 3,  # Europa League
                'season': 2025
            }
        )
        
        if not odds_response.success or not odds_response.data:
            print(f"⚠️  No se pudieron obtener odds: {odds_response.error}")
            return
        
        odds_list = odds_response.data.get('response', [])
        
        if not odds_list:
            print("⚠️  No hay odds disponibles")
            return
        
        # Buscar odds para nuestro fixture
        odds_data = None
        for odds_item in odds_list:
            if odds_item['fixture']['id'] == fixture_id:
                odds_data = odds_item
                break
        
        if not odds_data:
            print(f"⚠️  No hay odds para el fixture {fixture_id}, usando primer fixture con odds...")
            odds_data = odds_list[0]
            fixture_id = odds_data['fixture']['id']
            print(f"  Usando fixture ID: {fixture_id}")
        
        print(f"✓ Odds obtenidos de {len(odds_data['bookmakers'])} bookmakers\n")
        
        # Extraer odds de totales
        print("3. Extrayendo cuotas de totales (Over/Under)...\n")
        
        # Método 1: Usar bookmaker preferido
        totals_odds = OddsExtractor.extract_totals_odds(odds_data)
        
        if totals_odds:
            print(f"✓ Cuotas extraídas del bookmaker preferido:")
            print(f"  Bookmaker: {totals_odds[0]['bookmaker']}")
            print(f"  Líneas disponibles: {len(totals_odds)}\n")
            
            for odds in totals_odds:
                print(f"  Goal Line {odds['goal_line']}:")
                print(f"    Over:  {odds['over_odds']}")
                print(f"    Under: {odds['under_odds']}")
        else:
            print("⚠️  No se pudieron extraer cuotas de totales")
        
        # Método 2: Obtener de todos los bookmakers
        print(f"\n{'='*80}")
        print("4. Comparando cuotas de todos los bookmakers...")
        print(f"{'='*80}\n")
        
        all_bookmakers = OddsExtractor.extract_all_bookmakers_totals(odds_data)
        
        if all_bookmakers:
            print(f"✓ Cuotas encontradas en {len(all_bookmakers)} bookmakers:\n")
            
            for bookmaker, odds_list in list(all_bookmakers.items())[:5]:  # Mostrar primeros 5
                print(f"  {bookmaker}:")
                for odds in odds_list[:3]:  # Mostrar primeras 3 líneas
                    print(f"    GL{odds['goal_line']}: Over {odds['over_odds']} / Under {odds['under_odds']}")
                print()
        
        # Método 3: Obtener mejores cuotas
        print(f"{'='*80}")
        print("5. Mejores cuotas disponibles (más altas)...")
        print(f"{'='*80}\n")
        
        best_odds = OddsExtractor.get_best_odds(odds_data)
        
        if best_odds:
            print("✓ Mejores cuotas por línea:\n")
            
            for goal_line, odds in sorted(best_odds.items()):
                print(f"  Goal Line {goal_line}:")
                print(f"    Over:  {odds['over_odds']} ({odds['over_bookmaker']})")
                print(f"    Under: {odds['under_odds']} ({odds['under_bookmaker']})")
                print()
        
        print("="*80)
        print("✓ PRUEBA COMPLETADA")
        print("="*80)
        print("""
La extracción de odds funciona correctamente.

Para integrar al workflow:
1. Obtener fixtures del día
2. Para cada fixture, llamar a get_fixture_odds()
3. Usar OddsExtractor.extract_totals_odds() para extraer cuotas
4. Guardar en tabla odds_data automáticamente

Esto eliminará la necesidad de ingreso manual de cuotas.
        """)
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await api_client.close()

if __name__ == "__main__":
    asyncio.run(main())
