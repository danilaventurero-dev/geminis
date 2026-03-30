"""
Scraper de Betsson usando requests-html (con soporte JavaScript).

Este scraper usa requests-html que puede ejecutar JavaScript
para obtener las cuotas Over/Under 2.5 de Champions League.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from requests_html import AsyncHTMLSession


async def scrape_betsson_odds():
    """Obtener cuotas de Betsson con JavaScript."""
    
    print("\n" + "="*80)
    print("BETSSON SCRAPER - CON JAVASCRIPT")
    print("="*80 + "\n")
    
    url = "https://www.betsson1001.com/cl/apuestas-deportivas/futbol/champions-league/uefa-champions-league"
    
    session = AsyncHTMLSession()
    
    try:
        print(f"Conectando a: {url}\n")
        print("⏳ Cargando página y ejecutando JavaScript...")
        print("   (Esto puede tardar 10-15 segundos)\n")
        
        response = await session.get(url)
        
        # Ejecutar JavaScript y esperar a que cargue
        await response.html.arender(wait=5, sleep=2)
        
        print("✅ Página cargada con JavaScript\n")
        
        # Buscar cuotas con el selector específico
        odds_elements = response.html.find('span[test-id="odds"]')
        
        print(f"Cuotas encontradas: {len(odds_elements)}\n")
        
        if odds_elements:
            print("Primeras 20 cuotas:")
            print("-" * 40)
            for i, elem in enumerate(odds_elements[:20], 1):
                print(f"{i:2d}. {elem.text}")
            print()
            
            # Intentar encontrar nombres de equipos
            print("\n" + "="*80)
            print("Buscando nombres de equipos...")
            print("="*80 + "\n")
            
            page_text = response.html.text
            
            champions_teams = [
                'Galatasaray', 'Liverpool',
                'Atalanta', 'Bayern', 'München',
                'Newcastle', 'Barcelona',
                'Atlético', 'Atletico', 'Madrid', 'Tottenham'
            ]
            
            found_teams = []
            for team in champions_teams:
                if team.lower() in page_text.lower():
                    found_teams.append(team)
            
            if found_teams:
                print(f"✅ Equipos encontrados: {', '.join(found_teams)}\n")
            else:
                print("⚠️  No se encontraron nombres de equipos\n")
            
            # Guardar HTML renderizado
            with open('betsson_rendered.html', 'w', encoding='utf-8') as f:
                f.write(response.html.html)
            
            print("✓ HTML renderizado guardado en: betsson_rendered.html\n")
            
        else:
            print("❌ No se encontraron cuotas con el selector span[test-id='odds']")
            print("\nProbando selectores alternativos...\n")
            
            # Intentar otros selectores
            all_spans = response.html.find('span')
            print(f"Total de spans en la página: {len(all_spans)}")
            
            # Buscar spans con números
            numeric_spans = [s for s in all_spans if s.text and s.text.replace('.', '').replace(',', '').isdigit()]
            
            if numeric_spans:
                print(f"\nSpans con números encontrados: {len(numeric_spans)}")
                print("Primeros 10:")
                for i, span in enumerate(numeric_spans[:10], 1):
                    classes = span.attrs.get('class', [])
                    print(f"{i}. {span.text} - Classes: {classes}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        print(f"   Tipo: {type(e).__name__}")
        import traceback
        traceback.print_exc()
    
    finally:
        await session.close()


if __name__ == '__main__':
    asyncio.run(scrape_betsson_odds())
