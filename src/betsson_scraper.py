"""
Scraper para Betsson.com - Obtener cuotas Over/Under 2.5.

Betsson tiene las cuotas publicadas antes que otros agregadores.
"""

import asyncio
import re
from typing import Optional, Dict
from datetime import datetime

import httpx
from bs4 import BeautifulSoup

from src.logging_config import get_logger


logger = get_logger(__name__)


class BetssonScraper:
    """Scraper para obtener cuotas de Betsson.com."""
    
    BASE_URL = "https://www.betsson1001.com"
    
    def __init__(self):
        """Inicializar scraper."""
        self.client = httpx.AsyncClient(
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
        logger.info("BetssonScraper initialized")
    
    async def close(self):
        """Cerrar cliente HTTP."""
        await self.client.aclose()
    
    def normalize_team_name(self, name: str) -> str:
        """Normalizar nombre de equipo."""
        normalized = name.lower().strip()
        
        # Remover sufijos
        suffixes = [' fc', ' cf', ' ud', ' cd', ' sad', ' sc', ' ac']
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)].strip()
        
        # Reemplazos
        replacements = {
            'atletico madrid': 'atletico',
            'atlético madrid': 'atletico',
            'athletic bilbao': 'athletic',
            'athletic club': 'athletic',
            'real madrid': 'real madrid',
            'bayern munich': 'bayern',
            'bayern münchen': 'bayern',
            'fc bayern': 'bayern',
            'manchester city': 'man city',
            'tottenham hotspur': 'tottenham',
            'newcastle united': 'newcastle',
        }
        
        for old, new in replacements.items():
            if old in normalized:
                return new
        
        return normalized
    
    async def get_champions_league_matches(self) -> list:
        """
        Obtener lista de partidos de Champions League.
        
        Returns:
            Lista de partidos con cuotas
        """
        # URL de Champions League en Betsson (Chile)
        url = f"{self.BASE_URL}/cl/apuestas-deportivas/futbol/champions-league/uefa-champions-league"
        
        try:
            logger.info("Obteniendo partidos de Champions League de Betsson")
            response = await self.client.get(url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            matches = []
            
            # Buscar todas las cuotas usando el selector específico
            odds_elements = soup.find_all('span', {'test-id': 'odds', 'class': 'obg-numeric-change-container-odds-value'})
            
            logger.info(f"Encontrados {len(odds_elements)} elementos de cuotas")
            
            # Buscar elementos de partidos
            # Intentamos encontrar contenedores de eventos/partidos
            match_containers = soup.find_all(['div', 'article', 'section'], class_=re.compile(r'event|match|game|fixture', re.I))
            
            if not match_containers:
                # Fallback: buscar por estructura
                match_containers = soup.find_all('div', recursive=True)
            
            logger.info(f"Encontrados {len(match_containers)} contenedores potenciales")
            
            for container in match_containers:
                # Buscar nombres de equipos
                text = container.get_text(strip=True)
                
                # Buscar patrón "Team1 - Team2" o "Team1 vs Team2"
                match_pattern = re.search(r'(.+?)\s*[-vs]\s*(.+?)(?:\d|$)', text)
                if match_pattern:
                    home = match_pattern.group(1).strip()
                    away = match_pattern.group(2).strip()
                    
                    # Buscar cuotas dentro de este contenedor
                    container_odds = container.find_all('span', {'test-id': 'odds'})
                    
                    if len(container_odds) >= 2:
                        matches.append({
                            'home_team': home,
                            'away_team': away,
                            'odds_elements': container_odds,
                            'container': container
                        })
            
            logger.info(f"Partidos parseados: {len(matches)}")
            return matches$'))
                    
                    if len(odds_elements) >= 2:
                        matches.append({
                            'home_team': home,
                            'away_team': away,
                            'odds_over_25': None,
                            'odds_under_25': None,
                            'element': elem
                        })
            
            logger.info(f"Partidos parseados: {len(matches)}")
            return matches
            
        except Exception as e:
            logger.error(f"Error obteniendo partidos: {e}")
            return []
    
    async def get_match_odds(
        self,
        home_team: str,
        away_team: str
    ) -> Optional[Dict]:
        """
        Obtener cuotas Over/Under 2.5 para un partido específico.
        
        Args:
            home_team: Equipo local
            away_team: Equipo visitante
        
        Returns:
            Dict con cuotas o None
        """
        matches = await self.get_champions_league_matches()
        
        home_norm = self.normalize_team_name(home_team)
        away_norm = self.normalize_team_name(away_team)
        
        logger.info(f"Buscando: {home_norm} vs {away_norm}")
        
        for match in matches:
            match_home_norm = self.normalize_team_name(match['home_team'])
            match_away_norm = self.normalize_team_name(match['away_team'])
            
            # Coincidencia
            if (home_norm in match_home_norm or match_home_norm in home_norm) and \
               (away_norm in match_away_norm or match_away_norm in away_norm):
                
                logger.info(f"Partido encontrado: {match['home_team']} vs {match['away_team']}")
                
                # Intentar extraer cuotas del elemento
                elem = match['element']
                
                # Buscar todas las cuotas numéricas
                odds_texts = elem.find_all(text=re.compile(r'^\d+\.\d+$'))
                odds_values = [float(o.strip()) for o in odds_texts if o.strip()]
                
                # Buscar específicamente Over/Under
                ou_section = elem.find(text=re.compile(r'Over|Under|Más|Menos', re.I))
                if ou_section:
                    parent = ou_section.find_parent()
                    if parent:
                        ou_odds = parent.find_all(text=re.compile(r'^\d+\.\d+$'))
                        if len(ou_odds) >= 2:
                            return {
                                'odds_over_25': float(ou_odds[0]),
                                'odds_under_25': float(ou_odds[1]),
                                'bookmaker': 'Betsson',
                                'timestamp': datetime.utcnow()
                            }
                
                # Si no encontramos O/U específico, usar las primeras cuotas después de 1X2
                if len(odds_values) >= 5:  # 3 para 1X2 + 2 para O/U
                    return {
                        'odds_over_25': odds_values[3],
                        'odds_under_25': odds_values[4],
                        'bookmaker': 'Betsson',
                        'timestamp': datetime.utcnow()
                    }
                
                logger.warning(f"Partido encontrado pero sin cuotas O/U 2.5")
                return None
        
        logger.warning(f"No se encontró el partido: {home_team} vs {away_team}")
        return None


async def test_scraper():
    """Función de prueba."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    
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
        
        # Probar con partidos específicos
        test_matches = [
            ("Atlético Madrid", "Tottenham"),
            ("Newcastle", "Barcelona"),
            ("Atalanta", "Bayern München"),
        ]
        
        for home, away in test_matches:
            print(f"Buscando cuotas: {home} vs {away}")
            
            odds = await scraper.get_match_odds(home, away)
            
            if odds:
                print(f"✅ Over 2.5: {odds['odds_over_25']} | Under 2.5: {odds['odds_under_25']}")
            else:
                print("❌ No se encontraron cuotas")
            
            print()
            await asyncio.sleep(1)
        
    finally:
        await scraper.close()


if __name__ == '__main__':
    asyncio.run(test_scraper())
