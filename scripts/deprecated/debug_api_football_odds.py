"""
Debug: Ver exactamente qué datos devuelve API-Football para las cuotas.
"""

import asyncio
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.api_client import APIClient
from src.configuration_manager import ConfigurationManager
from src.logging_config import setup_logging


async def main():
    """Debug de respuesta de API-Football."""
    
    print("\n" + "="*80)
    print("DEBUG - API-FOOTBALL ODDS RESPONSE")
    print("="*80 + "\n")
    
    # Cargar configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    api_client = APIClient(config.api)
    
    try:
        # Probar con un fixture de mañana
        fixture_id = 552073  # Atlético vs Tottenham
        
        print(f"Obteniendo cuotas para fixture {fixture_id}...\n")
        
        response = await api_client.get_fixture_odds(fixture_id)
        
        if response.success:
            print("✅ Respuesta exitosa\n")
            print("="*80)
            print("ESTRUCTURA DE LA RESPUESTA:")
            print("="*80 + "\n")
            
            data = response.data
            
            # Mostrar estructura completa
            print(json.dumps(data, indent=2, ensure_ascii=False))
            
            print("\n" + "="*80)
            print("ANÁLISIS:")
            print("="*80 + "\n")
            
            if 'response' in data:
                print(f"• Número de bookmakers: {len(data['response'])}")
                
                if data['response']:
                    first_bookmaker = data['response'][0]
                    print(f"• Primer bookmaker: {first_bookmaker.get('bookmaker', {}).get('name', 'N/A')}")
                    
                    if 'bets' in first_bookmaker:
                        print(f"• Tipos de apuestas disponibles: {len(first_bookmaker['bets'])}")
                        print("\n  Tipos:")
                        for bet in first_bookmaker['bets']:
                            bet_name = bet.get('name', 'N/A')
                            values_count = len(bet.get('values', []))
                            print(f"    - {bet_name} ({values_count} valores)")
                            
                            # Mostrar valores si es Over/Under
                            if 'over' in bet_name.lower() or 'under' in bet_name.lower():
                                print(f"      Valores:")
                                for value in bet.get('values', []):
                                    print(f"        • {value.get('value', 'N/A')}: {value.get('odd', 'N/A')}")
                else:
                    print("⚠️  No hay bookmakers en la respuesta")
            else:
                print("⚠️  No hay campo 'response' en los datos")
            
        else:
            print(f"❌ Error: {response.error}")
            print(f"   Status code: {response.status_code}")
        
    finally:
        await api_client.close()


if __name__ == '__main__':
    asyncio.run(main())
