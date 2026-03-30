"""
Verificar qué deportes y ligas están disponibles en The Odds API.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.the_odds_api_client import TheOddsAPIClient


THE_ODDS_API_KEY = "2c4c3aa7d4c514d6d4c64b6ed1f9c83c"


async def main():
    """Listar deportes disponibles."""
    
    print("\n" + "="*80)
    print("DEPORTES DISPONIBLES EN THE ODDS API")
    print("="*80 + "\n")
    
    client = TheOddsAPIClient(THE_ODDS_API_KEY)
    
    try:
        # Obtener lista de deportes
        sports = await client.get_sports()
        
        if not sports:
            print("✗ No se pudieron obtener los deportes\n")
            return
        
        print(f"Total de deportes: {len(sports)}\n")
        
        # Filtrar solo fútbol
        soccer_sports = [s for s in sports if 'soccer' in s.get('key', '')]
        
        print(f"LIGAS DE FÚTBOL DISPONIBLES ({len(soccer_sports)}):\n")
        
        for sport in sorted(soccer_sports, key=lambda x: x.get('title', '')):
            key = sport.get('key')
            title = sport.get('title')
            active = sport.get('active', False)
            has_outrights = sport.get('has_outrights', False)
            
            status = "✅" if active else "❌"
            print(f"{status} {title}")
            print(f"   Key: {key}")
            if has_outrights:
                print(f"   Outrights: Sí")
            print()
        
        # Mostrar cuota de API
        quota = client.get_quota_info()
        print("="*80)
        print(f"API Requests: {quota['requests_used']} usados | {quota['requests_remaining']} restantes")
        print("="*80 + "\n")
        
    finally:
        await client.close()


if __name__ == '__main__':
    asyncio.run(main())
