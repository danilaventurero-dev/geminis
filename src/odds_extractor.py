"""
Extractor de cuotas de totales (Over/Under) desde API-Football.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
import structlog

logger = structlog.get_logger()


class OddsExtractor:
    """Extrae cuotas de totales desde datos de API-Football."""
    
    # Bookmakers preferidos (en orden de prioridad)
    PREFERRED_BOOKMAKERS = [
        'Bet365',
        '1xBet',
        'Betfair',
        'William Hill',
        'Pinnacle',
        'Unibet'
    ]
    
    @staticmethod
    def extract_totals_odds(odds_data: Dict[str, Any], 
                           preferred_bookmaker: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Extraer cuotas de totales (Over/Under) desde datos de API-Football.
        
        Args:
            odds_data: Diccionario con datos de odds desde API-Football (un fixture)
                      Estructura: {'league': {...}, 'fixture': {...}, 'bookmakers': [...]}
            preferred_bookmaker: Nombre del bookmaker preferido (opcional)
            
        Returns:
            Lista de diccionarios con goal_line, over_odds, under_odds, bookmaker
            
        Example:
            [
                {
                    'goal_line': 2.5,
                    'over_odds': 1.85,
                    'under_odds': 1.95,
                    'bookmaker': 'Bet365'
                },
                ...
            ]
        """
        if not odds_data or 'bookmakers' not in odds_data:
            logger.warning("No odds data provided or invalid structure")
            return []
        
        bookmakers = odds_data['bookmakers']
        
        if not bookmakers:
            logger.warning("No bookmakers in odds data")
            return []
        
        # Seleccionar bookmaker
        selected_bookmaker_data = None
        
        if preferred_bookmaker:
            # Buscar bookmaker específico
            for bookmaker_data in bookmakers:
                if bookmaker_data['name'] == preferred_bookmaker:
                    selected_bookmaker_data = bookmaker_data
                    break
        
        if not selected_bookmaker_data:
            # Buscar bookmaker preferido de la lista
            for preferred in OddsExtractor.PREFERRED_BOOKMAKERS:
                for bookmaker_data in bookmakers:
                    if bookmaker_data['name'] == preferred:
                        selected_bookmaker_data = bookmaker_data
                        break
                if selected_bookmaker_data:
                    break
        
        if not selected_bookmaker_data:
            # Usar el primero disponible
            selected_bookmaker_data = bookmakers[0]
        
        bookmaker_name = selected_bookmaker_data['name']
        logger.info("Selected bookmaker for odds", bookmaker=bookmaker_name)
        
        # Buscar mercado de totales
        totals_odds = []
        
        for bet in selected_bookmaker_data['bets']:
            bet_name = bet['name']
            bet_id = bet['id']
            
            # Identificar mercado de totales (ID 5 = Goals Over/Under)
            if bet_id == 5 or 'Goals Over/Under' in bet_name:
                logger.debug("Found totals market", market=bet_name)
                
                # Agrupar Over/Under por línea
                lines_dict = {}
                
                for value in bet['values']:
                    try:
                        line_str = value['value']
                        odd_value = float(value['odd'])
                        
                        # Formato: "Over 2.5" o "Under 2.5"
                        if 'Over' in line_str:
                            parts = line_str.split()
                            if len(parts) >= 2:
                                goal_line = float(parts[1])
                                
                                if goal_line not in lines_dict:
                                    lines_dict[goal_line] = {}
                                
                                lines_dict[goal_line]['over'] = odd_value
                        
                        elif 'Under' in line_str:
                            parts = line_str.split()
                            if len(parts) >= 2:
                                goal_line = float(parts[1])
                                
                                if goal_line not in lines_dict:
                                    lines_dict[goal_line] = {}
                                
                                lines_dict[goal_line]['under'] = odd_value
                        
                    except (ValueError, KeyError, IndexError) as e:
                        logger.warning("Error parsing odds value", 
                                     value=value, 
                                     error=str(e))
                        continue
                
                # Crear lista de odds solo para líneas completas (con Over y Under)
                for goal_line, odds in lines_dict.items():
                    if 'over' in odds and 'under' in odds:
                        totals_odds.append({
                            'goal_line': goal_line,
                            'over_odds': odds['over'],
                            'under_odds': odds['under'],
                            'bookmaker': bookmaker_name
                        })
                
                # Si encontramos el mercado, no seguir buscando
                if totals_odds:
                    break
        
        if not totals_odds:
            logger.warning("No totals odds found", bookmaker=bookmaker_name)
        else:
            logger.info("Extracted totals odds", 
                       count=len(totals_odds), 
                       bookmaker=bookmaker_name)
        
        return totals_odds
    
    @staticmethod
    def extract_all_bookmakers_totals(odds_data: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Extraer cuotas de totales de todos los bookmakers disponibles.
        
        Args:
            odds_data: Diccionario con datos de odds desde API-Football
            
        Returns:
            Diccionario con bookmaker como key y lista de odds como value
        """
        if not odds_data or 'bookmakers' not in odds_data:
            return {}
        
        all_odds = {}
        
        for bookmaker_data in odds_data['bookmakers']:
            bookmaker_name = bookmaker_data['name']
            
            # Crear estructura temporal para este bookmaker
            temp_odds_data = {
                'bookmakers': [bookmaker_data]
            }
            
            odds = OddsExtractor.extract_totals_odds(temp_odds_data)
            
            if odds:
                all_odds[bookmaker_name] = odds
        
        return all_odds
    
    @staticmethod
    def get_best_odds(odds_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Obtener las mejores cuotas disponibles (más altas) para cada línea.
        
        Args:
            odds_data: Diccionario con datos de odds desde API-Football
            
        Returns:
            Diccionario con las mejores cuotas por línea
        """
        all_bookmakers = OddsExtractor.extract_all_bookmakers_totals(odds_data)
        
        if not all_bookmakers:
            return None
        
        # Agrupar por goal_line y encontrar mejores cuotas
        best_odds_by_line = {}
        
        for bookmaker, odds_list in all_bookmakers.items():
            for odds in odds_list:
                goal_line = odds['goal_line']
                
                if goal_line not in best_odds_by_line:
                    best_odds_by_line[goal_line] = {
                        'goal_line': goal_line,
                        'over_odds': odds['over_odds'],
                        'under_odds': odds['under_odds'],
                        'over_bookmaker': bookmaker,
                        'under_bookmaker': bookmaker
                    }
                else:
                    # Actualizar si encontramos mejores cuotas
                    if odds['over_odds'] > best_odds_by_line[goal_line]['over_odds']:
                        best_odds_by_line[goal_line]['over_odds'] = odds['over_odds']
                        best_odds_by_line[goal_line]['over_bookmaker'] = bookmaker
                    
                    if odds['under_odds'] > best_odds_by_line[goal_line]['under_odds']:
                        best_odds_by_line[goal_line]['under_odds'] = odds['under_odds']
                        best_odds_by_line[goal_line]['under_bookmaker'] = bookmaker
        
        return best_odds_by_line
