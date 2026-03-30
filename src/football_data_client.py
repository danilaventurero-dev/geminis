"""
Cliente para Football-Data.org API.

Este cliente complementa API-Football obteniendo datos de la temporada actual
cuando la API principal no tiene acceso.

API Docs: https://www.football-data.org/documentation/quickstart
"""

import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta

import httpx

from src.models import Match, League
from src.logging_config import get_logger
from uuid import uuid4


logger = get_logger(__name__)


class FootballDataClient:
    """
    Cliente para Football-Data.org API.
    
    Límites gratuitos:
    - 10 llamadas por minuto
    - Competiciones limitadas
    """
    
    BASE_URL = "https://api.football-data.org/v4"
    
    # IDs de competiciones en Football-Data.org
    COMPETITION_IDS = {
        "la_liga": 2014,  # Primera División
        "premier_league": 2021,
        "bundesliga": 2002,
        "serie_a": 2019,
        "ligue_1": 2015,
        "champions_league": 2001,  # UEFA Champions League
        "europa_league": 2146,  # UEFA Europa League
    }
    
    def __init__(self, api_key: str):
        """
        Inicializar cliente.
        
        Args:
            api_key: API key de Football-Data.org (gratis en su web)
        """
        self.api_key = api_key
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                'X-Auth-Token': api_key
            }
        )
        logger.info("FootballDataClient initialized")
    
    async def close(self):
        """Cerrar cliente HTTP."""
        await self.client.aclose()
    
    async def get_competition_matches(
        self,
        competition: str = "la_liga",
        season: Optional[int] = None,
        matchday: Optional[int] = None,
        status: str = "FINISHED"
    ) -> List[Dict[str, Any]]:
        """
        Obtener partidos de una competición.
        
        Args:
            competition: Nombre de la competición
            season: Año de la temporada (ej: 2025 para 2025-2026)
            matchday: Número de jornada específica
            status: Estado de los partidos (FINISHED, SCHEDULED, LIVE, etc.)
        
        Returns:
            Lista de partidos en formato Football-Data.org
        """
        comp_id = self.COMPETITION_IDS.get(competition)
        if not comp_id:
            logger.error(f"Competición no soportada: {competition}")
            return []
        
        # Construir URL
        url = f"{self.BASE_URL}/competitions/{comp_id}/matches"
        
        # Parámetros
        params = {}
        if season:
            params['season'] = season
        if matchday:
            params['matchday'] = matchday
        if status:
            params['status'] = status
        
        try:
            logger.info(
                "Fetching matches from Football-Data.org",
                competition=competition,
                season=season,
                matchday=matchday,
                status=status
            )
            
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            
            data = response.json()
            matches = data.get('matches', [])
            
            logger.info(f"Fetched {len(matches)} matches from Football-Data.org")
            return matches
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 403:
                logger.error("API key inválida o sin permisos para esta competición")
            elif e.response.status_code == 429:
                logger.error("Rate limit excedido (10 llamadas/minuto)")
            else:
                logger.error(f"HTTP error: {e}")
            return []
        except Exception as e:
            logger.error(f"Error fetching matches: {e}", exc_info=True)
            return []
    
    async def get_current_matchday(
        self,
        competition: str = "la_liga",
        season: Optional[int] = None
    ) -> Optional[int]:
        """
        Obtener el número de jornada actual.
        
        Args:
            competition: Nombre de la competición
            season: Año de la temporada
        
        Returns:
            Número de jornada actual o None
        """
        comp_id = self.COMPETITION_IDS.get(competition)
        if not comp_id:
            return None
        
        url = f"{self.BASE_URL}/competitions/{comp_id}"
        
        params = {}
        if season:
            params['season'] = season
        
        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            
            data = response.json()
            current_season = data.get('currentSeason', {})
            current_matchday = current_season.get('currentMatchday')
            
            logger.info(f"Current matchday: {current_matchday}")
            return current_matchday
            
        except Exception as e:
            logger.error(f"Error getting current matchday: {e}")
            return None
    
    def convert_to_match(
        self,
        fd_match: Dict[str, Any],
        league_id: str
    ) -> Optional[Match]:
        """
        Convertir un partido de Football-Data.org a nuestro modelo Match.
        
        Args:
            fd_match: Partido en formato Football-Data.org
            league_id: UUID de la liga en nuestra BD
        
        Returns:
            Match o None si no se puede convertir
        """
        try:
            # Extraer datos básicos
            match_id = fd_match.get('id')
            utc_date = fd_match.get('utcDate')
            status_map = {
                'FINISHED': 'FT',
                'SCHEDULED': 'NS',
                'LIVE': 'LIVE',
                'IN_PLAY': 'LIVE',
                'PAUSED': 'HT',
                'POSTPONED': 'POSTP',
                'CANCELLED': 'CANC',
                'SUSPENDED': 'SUSP'
            }
            status = status_map.get(fd_match.get('status'), 'NS')
            
            # Equipos
            home_team = fd_match.get('homeTeam', {}).get('name', 'Unknown')
            away_team = fd_match.get('awayTeam', {}).get('name', 'Unknown')
            
            # Resultado
            score = fd_match.get('score', {})
            full_time = score.get('fullTime', {})
            home_goals = full_time.get('home')
            away_goals = full_time.get('away')
            
            # Jornada
            matchday = fd_match.get('matchday')
            
            # Fecha
            fecha = datetime.fromisoformat(utc_date.replace('Z', '+00:00'))
            
            # Competición
            competition = fd_match.get('competition', {})
            league_name = competition.get('name', 'Unknown League')
            
            return Match(
                id=uuid4(),
                external_id=match_id,
                league_id=uuid4() if not league_id else league_id,
                league_name=league_name,
                fecha=fecha,
                home_team=home_team,
                away_team=away_team,
                status=status,
                round=matchday,
                home_goals=home_goals,
                away_goals=away_goals,
                home_xg=None,  # Football-Data.org no proporciona xG
                away_xg=None,
                odds_over_25=None,
                odds_under_25=None,
                odds_timestamp=None,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
        except Exception as e:
            logger.error(f"Error converting match: {e}")
            return None
    
    async def get_standings(
        self,
        competition: str = "la_liga",
        season: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Obtener tabla de posiciones.
        
        Args:
            competition: Nombre de la competición
            season: Año de la temporada
        
        Returns:
            Lista de equipos con sus estadísticas
        """
        comp_id = self.COMPETITION_IDS.get(competition)
        if not comp_id:
            return []
        
        url = f"{self.BASE_URL}/competitions/{comp_id}/standings"
        
        params = {}
        if season:
            params['season'] = season
        
        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            
            data = response.json()
            standings = data.get('standings', [])
            
            if standings:
                # Obtener la tabla principal (standings[0])
                table = standings[0].get('table', [])
                logger.info(f"Fetched standings for {len(table)} teams")
                return table
            
            return []
            
        except Exception as e:
            logger.error(f"Error fetching standings: {e}")
            return []


async def main():
    """Función de prueba."""
    print("\n=== Football-Data.org Client Test ===\n")
    print("NOTA: Necesitas una API key gratuita de https://www.football-data.org/client/register\n")
    
    # Solicitar API key
    api_key = input("Ingresa tu API key de Football-Data.org (o presiona Enter para saltar): ").strip()
    
    if not api_key:
        print("\n⚠️  Sin API key. Visita https://www.football-data.org/client/register para obtener una gratis.\n")
        return
    
    client = FootballDataClient(api_key)
    
    try:
        # Obtener jornada actual
        print("1. Obteniendo jornada actual de La Liga...")
        current_matchday = await client.get_current_matchday("la_liga", 2024)
        print(f"   ✓ Jornada actual: {current_matchday}\n")
        
        # Obtener partidos de la jornada actual
        if current_matchday:
            print(f"2. Obteniendo partidos de la jornada {current_matchday}...")
            matches = await client.get_competition_matches(
                competition="la_liga",
                season=2024,
                matchday=current_matchday,
                status="FINISHED"
            )
            
            print(f"   ✓ Encontrados {len(matches)} partidos\n")
            
            # Mostrar algunos partidos
            for i, match in enumerate(matches[:5], 1):
                home = match['homeTeam']['name']
                away = match['awayTeam']['name']
                score = match['score']['fullTime']
                print(f"   {i}. {home} {score['home']}-{score['away']} {away}")
            print()
        
        # Obtener tabla de posiciones
        print("3. Obteniendo tabla de posiciones...")
        standings = await client.get_standings("la_liga", 2024)
        
        print(f"   ✓ Tabla con {len(standings)} equipos\n")
        
        # Mostrar top 5
        for i, team in enumerate(standings[:5], 1):
            print(f"   {i}. {team['team']['name']}")
            print(f"      PJ: {team['playedGames']}, "
                  f"Pts: {team['points']}, "
                  f"GF: {team['goalsFor']}, "
                  f"GC: {team['goalsAgainst']}")
        print()
        
    finally:
        await client.close()


if __name__ == '__main__':
    asyncio.run(main())
