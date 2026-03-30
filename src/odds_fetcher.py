"""
Fetcher de cuotas desde API-Football para múltiples fixtures.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
import structlog
from src.api_client import APIClient
from src.odds_extractor import OddsExtractor

logger = structlog.get_logger()


class OddsFetcher:
    """Obtiene cuotas desde API-Football para múltiples fixtures."""
    
    def __init__(self, api_client: APIClient):
        """
        Inicializar fetcher.
        
        Args:
            api_client: Cliente de API-Football configurado
        """
        self.api_client = api_client
    
    async def fetch_odds_for_league(self, league_id: int, season: int) -> Dict[int, Dict[str, Any]]:
        """
        Obtener odds de todos los fixtures de una liga.
        
        Args:
            league_id: ID de la liga en API-Football
            season: Temporada
            
        Returns:
            Diccionario con fixture_id como key y datos de odds como value
        """
        logger.info("Fetching odds for league", league_id=league_id, season=season)
        
        response = await self.api_client._make_request(
            method="GET",
            endpoint='/odds',
            params={
                'league': league_id,
                'season': season
            }
        )
        
        if not response.success or not response.data:
            logger.warning("Failed to fetch odds", 
                         league_id=league_id, 
                         error=response.error)
            return {}
        
        odds_list = response.data.get('response', [])
        
        if not odds_list:
            logger.warning("No odds available for league", league_id=league_id)
            return {}
        
        # Organizar por fixture_id
        odds_by_fixture = {}
        for odds_data in odds_list:
            fixture_id = odds_data['fixture']['id']
            odds_by_fixture[fixture_id] = odds_data
        
        logger.info("Odds fetched successfully", 
                   league_id=league_id, 
                   fixtures_count=len(odds_by_fixture))
        
        return odds_by_fixture
    
    async def fetch_odds_for_fixtures(self, fixture_ids: List[int]) -> Dict[int, Dict[str, Any]]:
        """
        Obtener odds para fixtures específicos.
        
        Args:
            fixture_ids: Lista de IDs de fixtures
            
        Returns:
            Diccionario con fixture_id como key y datos de odds como value
        """
        logger.info("Fetching odds for fixtures", count=len(fixture_ids))
        
        odds_by_fixture = {}
        
        for fixture_id in fixture_ids:
            response = await self.api_client.get_fixture_odds(fixture_id)
            
            if response.success and response.data:
                odds_data = response.data.get('response', [])
                
                if odds_data:
                    # La respuesta es una lista con un solo elemento
                    odds_by_fixture[fixture_id] = odds_data[0] if isinstance(odds_data, list) else odds_data
        
        logger.info("Odds fetched for fixtures", 
                   requested=len(fixture_ids), 
                   found=len(odds_by_fixture))
        
        return odds_by_fixture
    
    def extract_totals_from_odds(self, 
                                 odds_data: Dict[str, Any], 
                                 preferred_bookmaker: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Extraer cuotas de totales desde datos de odds.
        
        Args:
            odds_data: Datos de odds de un fixture
            preferred_bookmaker: Bookmaker preferido (opcional)
            
        Returns:
            Lista de cuotas de totales
        """
        return OddsExtractor.extract_totals_odds(odds_data, preferred_bookmaker)
    
    def get_best_totals_odds(self, odds_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Obtener las mejores cuotas de totales disponibles.
        
        Args:
            odds_data: Datos de odds de un fixture
            
        Returns:
            Diccionario con las mejores cuotas por línea
        """
        return OddsExtractor.get_best_odds(odds_data)
