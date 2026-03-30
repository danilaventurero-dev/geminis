"""
Script para probar acceso a datos históricos de temporadas anteriores.

Prueba:
1. API-Football: temporadas 2021-2023
2. Football-Data.org: temporadas disponibles
"""

import asyncio
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

import aiohttp


async def test_api_football_historical():
    """Test API-Football access to historical seasons."""
    
    print("\n" + "="*100)
    print("TEST 1: API-FOOTBALL - ACCESO A DATOS HISTÓRICOS")
    print("="*100 + "\n")
    
    api_key = os.getenv('API_KEY')
    if not api_key:
        print("✗ API_KEY no encontrada en .env")
        return
    
    # La Liga ID en API-Football
    league_id = 140
    seasons_to_test = [2023, 2022, 2021]
    
    print(f"Liga: La Liga (ID: {league_id})")
    print(f"Temporadas a probar: {seasons_to_test}\n")
    
    base_url = "https://v3.football.api-sports.io"
    headers = {
        'x-apisports-key': api_key
    }
    
    async with aiohttp.ClientSession() as session:
        for season in seasons_to_test:
            print(f"Probando temporada {season}...")
            
            try:
                url = f"{base_url}/fixtures"
                params = {
                    'league': league_id,
                    'season': season
                }
                
                async with session.get(url, headers=headers, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        fixtures = data.get('response', [])
                        
                        if fixtures:
                            print(f"  ✓ Temporada {season}: {len(fixtures)} partidos disponibles")
                            
                            # Mostrar ejemplo
                            if len(fixtures) > 0:
                                first = fixtures[0]
                                home = first.get('teams', {}).get('home', {}).get('name', 'N/A')
                                away = first.get('teams', {}).get('away', {}).get('name', 'N/A')
                                print(f"    Ejemplo: {home} vs {away}")
                        else:
                            print(f"  ✗ Temporada {season}: Sin datos (posible limitación de tier gratuito)")
                    else:
                        print(f"  ✗ Temporada {season}: HTTP {response.status}")
                        
            except Exception as e:
                print(f"  ✗ Temporada {season}: Error - {e}")
            
            print()


async def test_football_data_historical():
    """Test Football-Data.org access to historical seasons."""
    
    print("\n" + "="*100)
    print("TEST 2: FOOTBALL-DATA.ORG - ACCESO A DATOS HISTÓRICOS")
    print("="*100 + "\n")
    
    api_key = os.getenv('FOOTBALL_DATA_API_KEY')
    if not api_key:
        print("✗ FOOTBALL_DATA_API_KEY no encontrada en .env")
        return
    
    # La Liga code en Football-Data.org
    competition_code = 'PD'  # Primera División
    
    print(f"Liga: La Liga (Code: {competition_code})")
    print(f"Probando acceso a temporadas disponibles...\n")
    
    base_url = "https://api.football-data.org/v4"
    headers = {
        'X-Auth-Token': api_key
    }
    
    async with aiohttp.ClientSession() as session:
        try:
            # Obtener información de la competición
            url = f"{base_url}/competitions/{competition_code}"
            
            async with session.get(url, headers=headers) as response:
                if response.status == 200:
                    competition_info = await response.json()
                    
                    print(f"✓ Competición encontrada: {competition_info.get('name')}")
                    
                    # Verificar temporadas disponibles
                    current_season = competition_info.get('currentSeason', {})
                    print(f"\nTemporada actual:")
                    print(f"  ID: {current_season.get('id')}")
                    print(f"  Inicio: {current_season.get('startDate')}")
                    print(f"  Fin: {current_season.get('endDate')}")
                    print(f"  Jornada actual: {current_season.get('currentMatchday')}")
                    
                    # Intentar obtener partidos
                    print(f"\nProbando acceso a partidos...")
                    
                    matches_url = f"{base_url}/competitions/{competition_code}/matches"
                    
                    async with session.get(matches_url, headers=headers) as matches_response:
                        if matches_response.status == 200:
                            matches_data = await matches_response.json()
                            matches = matches_data.get('matches', [])
                            
                            if matches:
                                print(f"  ✓ Temporada actual: {len(matches)} partidos disponibles")
                                
                                # Analizar estados
                                statuses = {}
                                for match in matches:
                                    status = match.get('status')
                                    statuses[status] = statuses.get(status, 0) + 1
                                
                                print(f"    Estados: {statuses}")
                            else:
                                print(f"  ✗ Sin partidos disponibles")
                        else:
                            print(f"  ✗ Error obteniendo partidos: HTTP {matches_response.status}")
                    
                    # Nota sobre limitaciones
                    print(f"\n⚠️  NOTA IMPORTANTE:")
                    print(f"  Football-Data.org tier gratuito típicamente solo permite:")
                    print(f"  - Temporada actual completa")
                    print(f"  - Últimos 10 partidos de temporadas anteriores")
                    print(f"  - Para datos históricos completos se requiere plan de pago")
                    
                else:
                    print(f"✗ Error: HTTP {response.status}")
                    
        except Exception as e:
            print(f"✗ Error: {e}")


async def main():
    print("\n" + "="*100)
    print("EVALUACIÓN DE ACCESO A DATOS HISTÓRICOS")
    print("="*100)
    
    # Test API-Football
    await test_api_football_historical()
    
    # Test Football-Data.org
    await test_football_data_historical()
    
    # Resumen y recomendaciones
    print("\n" + "="*100)
    print("RESUMEN Y RECOMENDACIONES")
    print("="*100 + "\n")
    
    print("Opciones para obtener más datos:\n")
    
    print("1️⃣ API-Football (tier gratuito)")
    print("   - Limitación: típicamente solo temporada actual")
    print("   - Solución: upgrade a plan de pago (~$10-30/mes)")
    print("   - Ventaja: datos completos de múltiples temporadas\n")
    
    print("2️⃣ Football-Data.org (tier gratuito)")
    print("   - Limitación: solo últimos 10 partidos de temporadas pasadas")
    print("   - Solución: upgrade a plan de pago (~€18/mes)")
    print("   - Ventaja: datos históricos completos\n")
    
    print("3️⃣ Fuentes alternativas gratuitas")
    print("   - Scraping de sitios públicos (ej: FBref, Understat)")
    print("   - Datasets públicos (ej: Kaggle, GitHub)")
    print("   - Limitación: requiere más trabajo de integración\n")
    
    print("4️⃣ Continuar con datos actuales")
    print("   - Esperar a acumular más jornadas de la temporada 2024-2025")
    print("   - Validar el modelo en producción con datos nuevos")
    print("   - Ventaja: sin costo adicional, validación en tiempo real\n")
    
    print("Recomendación:")
    print("  Si el objetivo es validar rápidamente: opción 1 o 2 (upgrade API)")
    print("  Si el objetivo es aprender sin costo: opción 4 (esperar más jornadas)")
    print()


if __name__ == '__main__':
    asyncio.run(main())
