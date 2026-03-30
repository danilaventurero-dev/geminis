"""
Verificar si API-Football tiene cuotas para la temporada actual.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.api_client import APIClient
from src.configuration_manager import ConfigurationManager


async def main():
    """Verificar disponibilidad de cuotas en API-Football."""
    
    print("\n" + "="*80)
    print("VERIFICACIÓN - API-FOOTBALL CUOTAS")
    print("="*80 + "\n")
    
    # Configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    api_client = APIClient(config.api)
    
    try:
        # 1. Verificar si la API funciona
        print("1. Verificando credenciales...")
        is_valid = await api_client.validate_credentials()
        
        if not is_valid:
            print("✗ API key no válida o sin acceso\n")
            return
        
        print("✓ API key válida\n")
        
        # 2. Obtener partidos de La Liga temporada actual
        print("2. Obteniendo partidos de La Liga 2025-2026...")
        fixtures_response = await api_client.get_fixtures(
            league_id=140,  # La Liga
            season=2025,
            status="NS"  # Not Started
        )
        
        if fixtures_response.status_code != 200:
            print(f"✗ Error obteniendo fixtures: {fixtures_response.status_code}")
            print(f"   Mensaje: {fixtures_response.data}\n")
            return
        
        fixtures = fixtures_response.data.get('response', [])
        print(f"✓ {len(fixtures)} partidos próximos encontrados\n")
        
        if not fixtures:
            print("⚠️  No hay partidos próximos en API-Football\n")
            return
        
        # 3. Intentar obtener cuotas para el primer partido
        first_fixture = fixtures[0]
        fixture_id = first_fixture['fixture']['id']
        home_team = first_fixture['teams']['home']['name']
        away_team = first_fixture['teams']['away']['name']
        date = first_fixture['fixture']['date']
        
        print(f"3. Probando cuotas para partido de ejemplo:")
        print(f"   {home_team} vs {away_team}")
        print(f"   Fecha: {date}")
        print(f"   Fixture ID: {fixture_id}\n")
        
        odds_response = await api_client.get_fixture_odds(fixture_id)
        
        if odds_response.status_code != 200:
            print(f"✗ Error obteniendo cuotas: {odds_response.status_code}")
            print(f"   Mensaje: {odds_response.data}\n")
            return
        
        odds_data = odds_response.data.get('response', [])
        
        if not odds_data:
            print("❌ No hay cuotas disponibles para este partido")
            print("   API-Football probablemente no tiene cuotas para temporada 2025-2026\n")
            return
        
        print(f"✅ ¡Cuotas encontradas! ({len(odds_data)} bookmakers)\n")
        
        # 4. Verificar si tiene Over/Under 2.5
        print("4. Verificando disponibilidad de Over/Under 2.5...\n")
        
        has_ou25 = False
        for bookmaker_data in odds_data:
            bookmaker_name = bookmaker_data.get('bookmaker', {}).get('name')
            bets = bookmaker_data.get('bets', [])
            
            for bet in bets:
                bet_name = bet.get('name')
                if 'Over/Under' in bet_name or 'Goals' in bet_name:
                    values = bet.get('values', [])
                    for value in values:
                        if value.get('value') == '2.5':
                            has_ou25 = True
                            print(f"✅ {bookmaker_name}:")
                            print(f"   Bet: {bet_name}")
                            print(f"   Over 2.5: {value.get('odd')}")
                            # Buscar Under 2.5
                            for v in values:
                                if v.get('value') == '2.5' and 'Under' in str(v):
                                    print(f"   Under 2.5: {v.get('odd')}")
                            print()
        
        if not has_ou25:
            print("❌ No se encontraron cuotas Over/Under 2.5")
            print("   Bookmakers disponibles:")
            for bookmaker_data in odds_data[:3]:
                bookmaker_name = bookmaker_data.get('bookmaker', {}).get('name')
                bets = bookmaker_data.get('bets', [])
                bet_names = [b.get('name') for b in bets]
                print(f"   • {bookmaker_name}: {', '.join(bet_names)}")
            print()
        
        # 5. Probar con Champions League
        print("\n5. Probando con Champions League...")
        fixtures_response = await api_client.get_fixtures(
            league_id=2,  # Champions League
            season=2025,
            status="NS"
        )
        
        if fixtures_response.status_code == 200:
            cl_fixtures = fixtures_response.data.get('response', [])
            print(f"✓ {len(cl_fixtures)} partidos de Champions encontrados")
            
            if cl_fixtures:
                cl_fixture = cl_fixtures[0]
                cl_fixture_id = cl_fixture['fixture']['id']
                cl_home = cl_fixture['teams']['home']['name']
                cl_away = cl_fixture['teams']['away']['name']
                
                print(f"   Ejemplo: {cl_home} vs {cl_away}")
                
                cl_odds_response = await api_client.get_fixture_odds(cl_fixture_id)
                if cl_odds_response.status_code == 200:
                    cl_odds = cl_odds_response.data.get('response', [])
                    if cl_odds:
                        print(f"   ✅ Tiene cuotas ({len(cl_odds)} bookmakers)")
                    else:
                        print(f"   ❌ Sin cuotas disponibles")
                else:
                    print(f"   ❌ Error obteniendo cuotas")
        else:
            print(f"✗ No se pudo obtener partidos de Champions")
        
        print()
        
        # Resumen
        print("="*80)
        print("CONCLUSIÓN")
        print("="*80 + "\n")
        
        if has_ou25:
            print("✅ API-Football TIENE cuotas Over/Under 2.5 para temporada actual")
            print("   Podemos usarla como fuente alternativa")
        else:
            print("❌ API-Football NO tiene cuotas Over/Under 2.5 disponibles")
            print("   Opciones:")
            print("   1. Esperar a que The Odds API publique las cuotas (12-24h)")
            print("   2. Implementar scraping de Oddsportal")
            print("   3. Usar otra API (Betfair, Pinnacle)")
        print()
        
    finally:
        await api_client.close()


if __name__ == '__main__':
    asyncio.run(main())
