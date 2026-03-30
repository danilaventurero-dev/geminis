"""
Script para debuggear qué eventos devuelve The Odds API.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.the_odds_api_client import TheOddsAPIClient


async def main():
    api_key = "2c4c3aa7d4c514d6d4c64b6ed1f9c83c"
    
    print("\n" + "="*80)
    print("DEBUG: EVENTOS DE THE ODDS API")
    print("="*80 + "\n")
    
    client = TheOddsAPIClient(api_key)
    
    try:
        events = await client.get_odds(sport="soccer_spain_la_liga", markets="totals")
        
        print(f"Total eventos: {len(events)}\n")
        
        for i, event in enumerate(events, 1):
            print(f"{i}. {event['home_team']} vs {event['away_team']}")
            print(f"   ID: {event['id']}")
            print(f"   Fecha: {event['commence_time']}")
            
            # Verificar si tiene Over/Under 2.5
            odds = client.extract_over_under_odds(event)
            if odds:
                print(f"   ✓ Over 2.5: {odds['odds_over_25']}")
                print(f"   ✓ Under 2.5: {odds['odds_under_25']}")
                print(f"   ✓ Bookmaker: {odds['bookmaker']}")
            else:
                print(f"   ✗ No tiene Over/Under 2.5")
            
            # Mostrar bookmakers disponibles
            bookmakers = event.get('bookmakers', [])
            print(f"   Bookmakers: {len(bookmakers)}")
            for bookie in bookmakers[:2]:  # Primeros 2
                print(f"     - {bookie['title']}")
                markets = bookie.get('markets', [])
                for market in markets:
                    print(f"       Market: {market['key']}")
            
            print()
        
        # Mostrar cuota
        quota = client.get_quota_info()
        print("="*80)
        print(f"Requests usados: {quota['requests_used']}")
        print(f"Requests restantes: {quota['requests_remaining']}")
        print("="*80 + "\n")
        
    finally:
        await client.close()


if __name__ == '__main__':
    asyncio.run(main())
