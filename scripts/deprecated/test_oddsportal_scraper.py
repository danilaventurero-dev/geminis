"""
Test del scraper de Oddsportal.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.oddsportal_scraper import OddsportalScraper


async def main():
    """Probar scraper."""
    
    scraper = OddsportalScraper()
    
    try:
        print("\n" + "="*80)
        print("TEST - ODDSPORTAL SCRAPER")
        print("="*80 + "\n")
        
        # Probar con partidos de Champions de mañana
        test_matches = [
            ("Atlético Madrid", "Tottenham", "champions_league"),
            ("Newcastle", "Barcelona", "champions_league"),
            ("Atalanta", "Bayern München", "champions_league"),
        ]
        
        for home, away, league in test_matches:
            print(f"Buscando: {home} vs {away}\n")
            
            odds = await scraper.get_match_odds(
                home_team=home,
                away_team=away,
                league=league
            )
            
            if odds:
                print("✅ Cuotas encontradas:")
                print(f"   Over 2.5: {odds['odds_over_25']}")
                print(f"   Under 2.5: {odds['odds_under_25']}")
                print(f"   Bookmaker: {odds['bookmaker']}")
            else:
                print("❌ No se encontraron cuotas")
            
            print()
            await asyncio.sleep(2)  # Rate limiting
        
    finally:
        await scraper.close()


if __name__ == '__main__':
    asyncio.run(main())
