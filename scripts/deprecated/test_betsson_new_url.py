"""
Test del scraper de Betsson con la URL y selectores correctos.

URL: https://www.betsson1001.com/cl/apuestas-deportivas/futbol/champions-league/uefa-champions-league
Selector: span[test-id="odds"] con clase obg-numeric-change-container-odds-value
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx
from bs4 import BeautifulSoup


async def test_betsson_access():
    """Probar acceso a Betsson con la URL correcta."""
    
    print("\n" + "="*80)
    print("TEST - BETSSON SCRAPER (URL CORRECTA)")
    print("="*80 + "\n")
    
    url = "https://www.betsson1001.com/cl/apuestas-deportivas/futbol/champions-league/uefa-champions-league"
    
    client = httpx.AsyncClient(
        timeout=30.0,
        headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'es-ES,es;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
        },
        follow_redirects=True
    )
    
    try:
        print(f"Conectando a: {url}\n")
        
        response = await client.get(url)
        response.raise_for_status()
        
        print(f"✅ Conexión exitosa!")
        print(f"   Status: {response.status_code}")
        print(f"   Content-Length: {len(response.text)} bytes\n")
        
        # Parsear HTML
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Buscar cuotas con el selector específico
        print("Buscando cuotas con selector: span[test-id='odds']\n")
        
        odds_elements = soup.find_all('span', {'test-id': 'odds'})
        
        print(f"✓ Encontrados {len(odds_elements)} elementos de cuotas\n")
        
        if odds_elements:
            print("Primeras 20 cuotas encontradas:")
            print("-" * 40)
            for i, elem in enumerate(odds_elements[:20], 1):
                odds_value = elem.get_text(strip=True)
                print(f"{i:2d}. {odds_value}")
            print()
        else:
            print("❌ No se encontraron cuotas con ese selector")
            print("\nBuscando alternativas...")
            
            # Buscar cualquier span con números decimales
            all_spans = soup.find_all('span')
            numeric_spans = [s for s in all_spans if s.get_text(strip=True).replace('.', '').isdigit()]
            
            print(f"Encontrados {len(numeric_spans)} spans con números")
            if numeric_spans:
                print("Primeros 10:")
                for i, span in enumerate(numeric_spans[:10], 1):
                    print(f"{i}. {span.get_text(strip=True)} - Classes: {span.get('class', [])}")
        
        # Buscar nombres de equipos
        print("\n" + "="*80)
        print("Buscando nombres de equipos...")
        print("="*80 + "\n")
        
        # Buscar patrones comunes de nombres de equipos
        text_content = soup.get_text()
        
        champions_teams = [
            'Galatasaray', 'Liverpool',
            'Atalanta', 'Bayern', 'München',
            'Newcastle', 'Barcelona',
            'Atlético', 'Atletico', 'Madrid', 'Tottenham'
        ]
        
        found_teams = []
        for team in champions_teams:
            if team.lower() in text_content.lower():
                found_teams.append(team)
        
        if found_teams:
            print(f"✅ Equipos encontrados en la página: {', '.join(found_teams)}")
        else:
            print("❌ No se encontraron nombres de equipos conocidos")
            print("   La página puede cargar contenido con JavaScript")
        
        # Guardar HTML para inspección
        print("\n" + "="*80)
        print("Guardando HTML para inspección...")
        print("="*80 + "\n")
        
        with open('betsson_page.html', 'w', encoding='utf-8') as f:
            f.write(response.text)
        
        print("✓ HTML guardado en: betsson_page.html")
        print("  Puedes abrirlo para ver la estructura completa\n")
        
    except httpx.HTTPStatusError as e:
        print(f"❌ Error HTTP: {e.response.status_code}")
        print(f"   {e}")
    except Exception as e:
        print(f"❌ Error: {e}")
        print(f"   Tipo: {type(e).__name__}")
    finally:
        await client.aclose()


if __name__ == '__main__':
    asyncio.run(test_betsson_access())
