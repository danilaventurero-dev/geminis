"""
FBref Web Scraper para obtener datos de partidos y estadísticas xG.

Este módulo extrae datos de FBref.com incluyendo:
- Resultados de partidos
- Expected Goals (xG)
- Estadísticas de equipos
"""

import asyncio
import re
from datetime import datetime
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from src.logging_config import get_logger


logger = get_logger(__name__)


@dataclass
class FBrefMatch:
    """Datos de un partido extraídos de FBref."""
    date: datetime
    home_team: str
    away_team: str
    home_goals: int
    away_goals: int
    home_xg: Optional[float]
    away_xg: Optional[float]
    round: Optional[int]
    match_url: Optional[str] = None


class FBrefScraper:
    """
    Scraper para extraer datos de FBref.com.
    
    FBref proporciona estadísticas avanzadas de fútbol incluyendo xG.
    """
    
    BASE_URL = "https://fbref.com"
    
    # IDs de ligas en FBref
    LEAGUE_IDS = {
        "la_liga": "12",  # La Liga
        "premier_league": "9",
        "bundesliga": "20",
        "serie_a": "11",
        "ligue_1": "13"
    }
    
    def __init__(self, rate_limit_delay: float = 3.0):
        """
        Inicializar el scraper.
        
        Args:
            rate_limit_delay: Segundos de espera entre requests (respetar el servidor)
        """
        self.rate_limit_delay = rate_limit_delay
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
        )
        logger.info("FBrefScraper initialized", rate_limit_delay=rate_limit_delay)
    
    async def close(self):
        """Cerrar el cliente HTTP."""
        await self.client.aclose()
    
    async def _rate_limit(self):
        """Esperar para respetar rate limiting."""
        await asyncio.sleep(self.rate_limit_delay)
    
    async def get_league_season_url(self, league: str, season: str) -> Optional[str]:
        """
        Obtener la URL de una temporada de liga.
        
        Args:
            league: Nombre de la liga (ej: "la_liga")
            season: Temporada en formato "2024-2025"
        
        Returns:
            URL de la temporada o None si no se encuentra
        """
        league_id = self.LEAGUE_IDS.get(league)
        if not league_id:
            logger.error(f"Liga no soportada: {league}")
            return None
        
        # FBref usa formato: /en/comps/12/2024-2025/2024-2025-La-Liga-Stats
        season_slug = season.replace("-", "-")
        league_name = league.replace("_", "-").title()
        
        url = f"{self.BASE_URL}/en/comps/{league_id}/{season}/{season}-{league_name}-Stats"
        
        logger.info(f"League season URL: {url}")
        return url
    
    async def get_schedule_url(self, league: str, season: str) -> Optional[str]:
        """
        Obtener la URL del calendario de partidos.
        
        Args:
            league: Nombre de la liga
            season: Temporada en formato "2024-2025"
        
        Returns:
            URL del calendario
        """
        league_id = self.LEAGUE_IDS.get(league)
        if not league_id:
            return None
        
        # URL del calendario: /en/comps/12/schedule/La-Liga-Scores-and-Fixtures
        league_name = league.replace("_", "-").title()
        url = f"{self.BASE_URL}/en/comps/{league_id}/schedule/{league_name}-Scores-and-Fixtures"
        
        return url
    
    async def scrape_matches(
        self,
        league: str = "la_liga",
        season: str = "2024-2025",
        round_number: Optional[int] = None
    ) -> List[FBrefMatch]:
        """
        Extraer partidos de una liga y temporada.
        
        Args:
            league: Nombre de la liga
            season: Temporada
            round_number: Número de jornada específica (opcional)
        
        Returns:
            Lista de partidos extraídos
        """
        logger.info(
            "Starting match scraping",
            league=league,
            season=season,
            round=round_number
        )
        
        schedule_url = await self.get_schedule_url(league, season)
        if not schedule_url:
            logger.error("Could not generate schedule URL")
            return []
        
        try:
            # Obtener la página del calendario
            response = await self.client.get(schedule_url)
            response.raise_for_status()
            
            await self._rate_limit()
            
            # Parsear HTML
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Buscar la tabla de partidos
            matches_table = soup.find('table', {'id': 'sched_all'})
            if not matches_table:
                # Intentar con otro ID común
                matches_table = soup.find('table', class_='stats_table')
            
            if not matches_table:
                logger.error("Could not find matches table")
                return []
            
            matches = []
            tbody = matches_table.find('tbody')
            
            if not tbody:
                logger.error("Could not find table body")
                return []
            
            for row in tbody.find_all('tr'):
                # Saltar filas de encabezado
                if row.get('class') and 'thead' in row.get('class'):
                    continue
                
                try:
                    match = self._parse_match_row(row)
                    if match:
                        # Filtrar por jornada si se especifica
                        if round_number is None or match.round == round_number:
                            matches.append(match)
                except Exception as e:
                    logger.warning(f"Error parsing match row: {e}")
                    continue
            
            logger.info(f"Scraped {len(matches)} matches")
            return matches
            
        except httpx.HTTPError as e:
            logger.error(f"HTTP error scraping matches: {e}")
            return []
        except Exception as e:
            logger.error(f"Error scraping matches: {e}", exc_info=True)
            return []
    
    def _parse_match_row(self, row) -> Optional[FBrefMatch]:
        """
        Parsear una fila de la tabla de partidos.
        
        Args:
            row: Elemento BeautifulSoup de la fila
        
        Returns:
            FBrefMatch o None si no se puede parsear
        """
        cells = row.find_all(['td', 'th'])
        
        if len(cells) < 8:
            return None
        
        try:
            # Extraer datos de las celdas
            # Estructura típica: Wk | Day | Date | Time | Home | xG | Score | xG | Away | Attendance | Venue | Referee | Match Report | Notes
            
            # Jornada (Wk)
            round_cell = cells[0]
            round_text = round_cell.get_text(strip=True)
            round_num = None
            if round_text and round_text.isdigit():
                round_num = int(round_text)
            
            # Fecha
            date_cell = cells[2]
            date_text = date_cell.get_text(strip=True)
            
            # Intentar parsear fecha (formato: YYYY-MM-DD)
            try:
                match_date = datetime.strptime(date_text, '%Y-%m-%d')
            except:
                # Si falla, usar fecha actual como placeholder
                match_date = datetime.now()
            
            # Equipo local
            home_cell = cells[4]
            home_team = home_cell.get_text(strip=True)
            
            # xG local
            home_xg_cell = cells[5]
            home_xg_text = home_xg_cell.get_text(strip=True)
            home_xg = float(home_xg_text) if home_xg_text and home_xg_text != '' else None
            
            # Resultado
            score_cell = cells[6]
            score_text = score_cell.get_text(strip=True)
            
            # Parsear resultado (formato: "2–1" o "2-1")
            if '–' in score_text:
                home_goals, away_goals = score_text.split('–')
            elif '-' in score_text and score_text.count('-') == 1:
                home_goals, away_goals = score_text.split('-')
            else:
                # Partido no jugado aún
                return None
            
            home_goals = int(home_goals.strip())
            away_goals = int(away_goals.strip())
            
            # xG visitante
            away_xg_cell = cells[7]
            away_xg_text = away_xg_cell.get_text(strip=True)
            away_xg = float(away_xg_text) if away_xg_text and away_xg_text != '' else None
            
            # Equipo visitante
            away_cell = cells[8]
            away_team = away_cell.get_text(strip=True)
            
            # URL del partido (si existe)
            match_url = None
            match_report_link = score_cell.find('a')
            if match_report_link and match_report_link.get('href'):
                match_url = self.BASE_URL + match_report_link['href']
            
            return FBrefMatch(
                date=match_date,
                home_team=home_team,
                away_team=away_team,
                home_goals=home_goals,
                away_goals=away_goals,
                home_xg=home_xg,
                away_xg=away_xg,
                round=round_num,
                match_url=match_url
            )
            
        except Exception as e:
            logger.debug(f"Could not parse match row: {e}")
            return None
    
    async def get_team_stats(
        self,
        league: str = "la_liga",
        season: str = "2024-2025"
    ) -> Dict[str, Dict[str, Any]]:
        """
        Obtener estadísticas de equipos de una liga.
        
        Args:
            league: Nombre de la liga
            season: Temporada
        
        Returns:
            Diccionario con estadísticas por equipo
        """
        logger.info("Scraping team stats", league=league, season=season)
        
        league_url = await self.get_league_season_url(league, season)
        if not league_url:
            return {}
        
        try:
            response = await self.client.get(league_url)
            response.raise_for_status()
            
            await self._rate_limit()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Buscar tabla de estadísticas de equipos
            stats_table = soup.find('table', {'id': 'stats_squads_standard_for'})
            
            if not stats_table:
                logger.warning("Could not find team stats table")
                return {}
            
            team_stats = {}
            tbody = stats_table.find('tbody')
            
            for row in tbody.find_all('tr'):
                try:
                    team_cell = row.find('th', {'data-stat': 'team'})
                    if not team_cell:
                        continue
                    
                    team_name = team_cell.get_text(strip=True)
                    
                    # Extraer estadísticas básicas
                    stats = {
                        'matches_played': self._get_cell_value(row, 'games'),
                        'wins': self._get_cell_value(row, 'wins'),
                        'draws': self._get_cell_value(row, 'ties'),
                        'losses': self._get_cell_value(row, 'losses'),
                        'goals_for': self._get_cell_value(row, 'goals_for'),
                        'goals_against': self._get_cell_value(row, 'goals_against'),
                        'xg_for': self._get_cell_value(row, 'xg_for', float),
                        'xg_against': self._get_cell_value(row, 'xg_against', float),
                    }
                    
                    team_stats[team_name] = stats
                    
                except Exception as e:
                    logger.debug(f"Error parsing team stats row: {e}")
                    continue
            
            logger.info(f"Scraped stats for {len(team_stats)} teams")
            return team_stats
            
        except Exception as e:
            logger.error(f"Error scraping team stats: {e}", exc_info=True)
            return {}
    
    def _get_cell_value(self, row, data_stat: str, value_type=int):
        """Extraer valor de una celda por data-stat."""
        cell = row.find('td', {'data-stat': data_stat})
        if not cell:
            return None
        
        text = cell.get_text(strip=True)
        if not text or text == '':
            return None
        
        try:
            return value_type(text)
        except:
            return None


async def main():
    """Función de prueba del scraper."""
    scraper = FBrefScraper()
    
    try:
        print("\n=== Probando FBref Scraper ===\n")
        
        # Obtener partidos de La Liga
        print("Obteniendo partidos de La Liga 2024-2025...")
        matches = await scraper.scrape_matches(
            league="la_liga",
            season="2024-2025",
            round_number=None  # Todas las jornadas
        )
        
        print(f"\n✓ Encontrados {len(matches)} partidos\n")
        
        # Mostrar algunos partidos
        for i, match in enumerate(matches[:5], 1):
            print(f"{i}. {match.date.strftime('%Y-%m-%d')} | Jornada {match.round}")
            print(f"   {match.home_team} {match.home_goals}-{match.away_goals} {match.away_team}")
            if match.home_xg and match.away_xg:
                print(f"   xG: {match.home_xg:.2f} - {match.away_xg:.2f}")
            print()
        
        # Obtener estadísticas de equipos
        print("\nObteniendo estadísticas de equipos...")
        team_stats = await scraper.get_team_stats(
            league="la_liga",
            season="2024-2025"
        )
        
        print(f"\n✓ Estadísticas de {len(team_stats)} equipos\n")
        
        # Mostrar algunos equipos
        for i, (team, stats) in enumerate(list(team_stats.items())[:3], 1):
            print(f"{i}. {team}")
            print(f"   PJ: {stats.get('matches_played')}, "
                  f"G: {stats.get('wins')}, "
                  f"E: {stats.get('draws')}, "
                  f"P: {stats.get('losses')}")
            print(f"   GF: {stats.get('goals_for')}, "
                  f"GC: {stats.get('goals_against')}")
            if stats.get('xg_for') and stats.get('xg_against'):
                print(f"   xG: {stats['xg_for']:.1f} - {stats['xg_against']:.1f}")
            print()
        
    finally:
        await scraper.close()


if __name__ == '__main__':
    asyncio.run(main())
