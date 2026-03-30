"""
Scraper para Oddsportal.com - Obtener cuotas Over/Under 2.5.

Este scraper obtiene cuotas de múltiples bookmakers para partidos específicos.
"""

import asyncio
import re
from typing import Optional, Dict, List
from datetime import datetime

import httpx
from bs4 import BeautifulSoup

from src.logging_config import get_logger


logger = get_logger(__name__)


class OddsportalScraper:
    """Scraper para obtener cuotas de Oddsportal.com."""
    
    BASE_URL = "https://www.oddsportal.com"
    
    # Mapeo de ligas a URLs de Oddsportal
    LEAGUE_URLS = {
        'champions_league': '/football/europe/champions-league',
        'la_liga': '/football/spain/laliga',
        'premier_league': '/football/england/premier-league',
        'bundesliga': '/football/germany/bundesliga',
        'serie_a': '/football/italy/serie-a',
        'ligue_1': '/football/france/ligue-1',
    }
    
    def __init__(self):
        """Inicializar scraper."""
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1',
                'Sec-Fetch-Dest': 'document',
                'Sec-Fetch-Mode': 'navigate',
                'Sec-Fetch-Site': 'none',
                'Cache-Control': 'max-age=0',
            },
            follow_redirects=True
        )
        logger.info("OddsportalScraper initialized")
    
    async def close(self):
        """Cerrar cliente HTTP."""
        await self.client.aclose()
    
    def normalize_team_name(self, name: str) -> str:
        """Normalizar nombre de equipo para matching."""
        # Remover caracteres especiales y convertir a minúsculas
        normalized = name.lower().strip()
        
        # Remover sufijos comunes
        suffixes = [' fc', ' cf', ' ud', ' cd', ' sad', ' sc', ' ac', ' afc', ' bfc']
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)].strip()
        
        # Reemplazos específicos
        replacements = {
            'atletico madrid': 'atletico',
            'athletic bilbao': 'athletic',
            'athletic club': 'athletic',
            'real madrid': 'r madrid',
            'real sociedad': 'r sociedad',
            'real betis': 'betis',
            'manchester city': 'man city',
            'manchester united': 'man utd',
            'tottenham hotspur': 'tottenham',
            'newcastle united': 'newcastle',
            'bayern munich': 'bayern',
            'bayern munchen': 'bayern',
            'fc bayern': 'bayern',
        }
        
        for old, new in replacements.items():
            if old in normalized:
                normalized = new
                break
        
        return normalized
    
    def match_teams(self, team1: str, team2: str, home: str, away: str) -> bool:
        """Verificar si dos equipos coinciden."""
        team1_norm = self.normalize_team_name(team1)
        team2_norm = self.normalize_team_name(team2)
        home_norm = self.normalize_team_name(home)
        away_norm = self.normalize_team_name(away)
        
        # Coincidencia exacta
        if (team1_norm == home_norm and team2_norm == away_norm):
            return True
        
        # Coincidencia parcial (contiene)
        if (home_norm in team1_norm or team1_norm in home_norm) and \
           (away_norm in team2_norm or team2_norm in away_norm):
            return True
        
        return False
    
    async def search_match(self, home_team: str, away_team: str, league: str = 'champions_league') -> Optional[str]:
        """
        Buscar URL de un partido específico.
        
        Args:
            home_team: Equipo local
            away_team: Equipo visitante
            league: Liga (champions_league, la_liga, etc.)
        
        Returns:
            URL del partido o None si no se encuentra
        """
        league_url = self.LEAGUE_URLS.get(league)
        if not league_url:
            logger.error(f"Liga no soportada: {league}")
            return None
        
        url = f"{self.BASE_URL}{league_url}"
        
        try:
            logger.info(f"Buscando partido: {home_team} vs {away_team} en {league}")
            response = await self.client.get(url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Buscar todos los partidos en la página
            # Oddsportal usa diferentes estructuras, intentamos varias
            
            # Método 1: Buscar por clase de partido
            matches = soup.find_all('div', class_=re.compile(r'eventRow|match-item|event-item'))
            
            if not matches:
                # Método 2: Buscar por estructura de tabla
                matches = soup.find_all('tr', class_=re.compile(r'odd|even'))
            
            if not matches:
                # Método 3: Buscar enlaces con nombres de equipos
                matches = soup.find_all('a', href=re.compile(r'/football/'))
            
            logger.info(f"Encontrados {len(matches)} elementos de partidos")
            
            for match_elem in matches:
                text = match_elem.get_text(strip=True)
                
                # Buscar patrón "Team1 - Team2" o "Team1 vs Team2"
                if self.match_teams(text, text, home_team, away_team):
                    # Encontrar el enlace
                    link = match_elem.find('a', href=re.compile(r'/football/'))
                    if not link:
                        link = match_elem.find_parent('a')
                    
                    if link and 'href' in link.attrs:
                        match_url = link['href']
                        if not match_url.startswith('http'):
                            match_url = f"{self.BASE_URL}{match_url}"
                        
                        logger.info(f"Partido encontrado: {match_url}")
                        return match_url
            
            logger.warning(f"No se encontró el partido: {home_team} vs {away_team}")
            return None
            
        except Exception as e:
            logger.error(f"Error buscando partido: {e}")
            return None
    
    async def get_over_under_odds(self, match_url: str) -> Optional[Dict]:
        """
        Obtener cuotas Over/Under 2.5 de un partido.
        
        Args:
            match_url: URL del partido en Oddsportal
        
        Returns:
            Dict con cuotas o None si no se encuentran
        """
        try:
            logger.info(f"Obteniendo cuotas de: {match_url}")
            
            # Agregar /over-under/ a la URL si no está
            if '/over-under/' not in match_url:
                match_url = match_url.rstrip('/') + '/over-under/'
            
            response = await self.client.get(match_url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Buscar tabla de cuotas Over/Under 2.5
            # Oddsportal tiene estructura compleja, intentamos varios métodos
            
            odds_data = {
                'odds_over_25': None,
                'odds_under_25': None,
                'bookmaker': 'Average',
                'timestamp': datetime.utcnow()
            }
            
            # Método 1: Buscar por clase de cuota
            odds_cells = soup.find_all('td', class_=re.compile(r'odds|odd-cell'))
            
            # Método 2: Buscar en tabla específica de O/U 2.5
            ou_table = soup.find('div', {'data-bet-type': 'over-under'})
            if ou_table:
                odds_cells = ou_table.find_all('td')
            
            # Extraer cuotas (típicamente las primeras dos son Over y Under)
            odds_values = []
            for cell in odds_cells[:10]:  # Limitar búsqueda
                text = cell.get_text(strip=True)
                # Buscar patrón de cuota (ej: 1.85, 2.00)
                match = re.search(r'(\d+\.\d+)', text)
                if match:
                    odds_values.append(float(match.group(1)))
            
            if len(odds_values) >= 2:
                odds_data['odds_over_25'] = odds_values[0]
                odds_data['odds_under_25'] = odds_values[1]
                
                logger.info(f"Cuotas encontradas: Over {odds_values[0]}, Under {odds_values[1]}")
                return odds_data
            
            logger.warning("No se encontraron cuotas Over/Under 2.5")
            return None
            
        except Exception as e:
            logger.error(f"Error obteniendo cuotas: {e}")
            return None
    
    async def get_match_odds(
        self,
        home_team: str,
        away_team: str,
        league: str = 'champions_league'
    ) -> Optional[Dict]:
        """
        Obtener cuotas Over/Under 2.5 para un partido específico.
        
        Args:
            home_team: Equipo local
            away_team: Equipo visitante
            league: Liga
        
        Returns:
            Dict con cuotas o None
        """
        # Buscar partido
        match_url = await self.search_match(home_team, away_team, league)
        
        if not match_url:
            return None
        
        # Obtener cuotas
        return await self.get_over_under_odds(match_url)


async def test_scraper():
    """Función de prueba."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    
    scraper = OddsportalScraper()
    
    try:
        print("\n" + "="*80)
        print("TEST - ODDSPORTAL SCRAPER")
        print("="*80 + "\n")
        
        # Probar con un partido de Champions
        print("Buscando: Atlético Madrid vs Tottenham (Champions League)\n")
        
        odds = await scraper.get_match_odds(
            home_team="Atlético Madrid",
            away_team="Tottenham",
            league="champions_league"
        )
        
        if odds:
            print("✅ Cuotas encontradas:")
            print(f"   Over 2.5: {odds['odds_over_25']}")
            print(f"   Under 2.5: {odds['odds_under_25']}")
            print(f"   Bookmaker: {odds['bookmaker']}")
        else:
            print("❌ No se encontraron cuotas")
        
        print()
        
    finally:
        await scraper.close()


if __name__ == '__main__':
    asyncio.run(test_scraper())
