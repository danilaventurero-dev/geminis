"""
Test del scraper de Betsson.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.betsson_scraper import BetssonScraper


async def main():
    """Probar scraper de Betsson."""
    
    scraper = BetssonScraper()
    
    try:
        print("\n" + "="*80)
        print("TEST - BETSSON SCRAPER")
        print("="*80 + "\n")
        
        # Primero listar todos los partidos disponibles
        print("Obteniendo todos los partidos de Champions League...\n")
        matches = await scraper.get_champions_league_matches()
        
        if matches:
            print(f"✓ {len(matches)} partidos encontrados:\n")
            for i, match in enumerate(matches[:10], 1):
                print(f"{i}. {match['home_team']} vs {match['away_team']}")
            print()
        else:
            print("✗ No se encontraron partidos\n")
            print("Esto puede ser porque:")
            print("  1. Betsson requiere JavaScript para cargar contenido")
            print("  2. La URL cambió")
            print("  3. Necesitamos usar Selenium/Playwright\n")
        
        # Probar con partidos específicos de mañana
        test_matches = [
            ("Atlético Madrid", "Tottenham"),
            ("Newcastle", "Barcelona"),
            ("Atalanta", "Bayern München"),
        ]
        
        print("Buscando cuotas para partidos de mañana:\n")
        
        for home, away in test_matches:
            print(f"• {home} vs {away}")
            
            odds = await scraper.get_match_odds(home, away)
            
            if odds:
                print(f"  ✅ Over 2.5: {odds['odds_over_25']} | Under 2.5: {odds['odds_under_25']}")
            else:
                print(f"  ❌ No se encontraron cuotas")
            
            print()
            await asyncio.sleep(1)
        
    finally:
        await scraper.close()


if __name__ == '__main__':
    asyncio.run(main())
