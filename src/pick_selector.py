"""
Selector de picks óptimos - elige el mejor pick por partido.
"""

from typing import List, Dict, Any
import structlog

logger = structlog.get_logger()


class PickSelector:
    """Selecciona el mejor pick por partido basado en filtros y valor esperado."""
    
    # Filtros de calidad
    MIN_EDGE = 0.10  # 10% mínimo
    MIN_EV = 0  # EV positivo
    MIN_ODDS = 1.50
    MAX_ODDS = 3.50
    MIN_PROBABILITY = 0.45  # 45% mínimo
    
    # Líneas estándar preferidas (en orden de preferencia)
    STANDARD_LINES = [2.5, 1.5, 3.5, 0.5, 4.5]
    
    @staticmethod
    def calculate_expected_value(model_prob: float, odds: float, stake: float) -> float:
        """
        Calcular valor esperado (EV) de una apuesta.
        
        EV = (Prob_Ganar × Ganancia) - (Prob_Perder × Pérdida)
        
        Args:
            model_prob: Probabilidad según el modelo (0-1)
            odds: Cuota decimal
            stake: Monto apostado
            
        Returns:
            Valor esperado en unidades monetarias
        """
        prob_win = model_prob
        prob_lose = 1 - model_prob
        
        potential_profit = stake * (odds - 1)  # Ganancia si gana
        potential_loss = stake  # Pérdida si pierde
        
        ev = (prob_win * potential_profit) - (prob_lose * potential_loss)
        
        return ev
    
    @staticmethod
    def is_valid_pick(pick: Dict[str, Any]) -> bool:
        """
        Verificar si un pick cumple con los filtros de calidad.
        
        Filtros:
        - Edge >= 5%
        - EV > 0
        - Odds entre 1.50 y 3.50
        - Probabilidad del modelo >= 45%
        
        Args:
            pick: Diccionario con información del pick
            
        Returns:
            True si el pick es válido
        """
        # Calcular EV si no existe
        if 'expected_value' not in pick:
            pick['expected_value'] = PickSelector.calculate_expected_value(
                pick['model_prob'],
                pick['odds'],
                pick['stake']
            )
        
        # Aplicar filtros
        if pick['edge'] < PickSelector.MIN_EDGE:
            return False
        
        if pick['expected_value'] <= PickSelector.MIN_EV:
            return False
        
        if pick['odds'] < PickSelector.MIN_ODDS or pick['odds'] > PickSelector.MAX_ODDS:
            return False
        
        if pick['model_prob'] < PickSelector.MIN_PROBABILITY:
            return False
        
        return True
    
    @staticmethod
    def get_line_preference_score(goal_line: float) -> int:
        """
        Obtener score de preferencia para una línea de gol.
        Líneas más estándar tienen mayor score.
        
        Args:
            goal_line: Línea de gol
            
        Returns:
            Score de preferencia (mayor = más preferido)
        """
        try:
            # Índice invertido: primera línea tiene mayor score
            index = PickSelector.STANDARD_LINES.index(goal_line)
            return len(PickSelector.STANDARD_LINES) - index
        except ValueError:
            # Línea no estándar, score bajo
            return 0
    
    @staticmethod
    def select_best_pick_per_match(value_bets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Seleccionar el mejor pick por partido basado en filtros y EV.
        
        Regla operativa:
        1. Filtrar picks con edge >= 5%, EV > 0, odds 1.50-3.50, prob >= 45%
        2. Elegir el pick con mayor EV
        3. Si dos picks están muy cerca en EV (diferencia < 5%), priorizar:
           - Mayor edge
           - Mayor probabilidad
           - Línea más estándar
        
        Args:
            value_bets: Lista de todos los value bets detectados
            
        Returns:
            Lista con solo el mejor pick por partido
        """
        if not value_bets:
            return []
        
        # Calcular EV para todos los picks
        for bet in value_bets:
            if 'expected_value' not in bet:
                bet['expected_value'] = PickSelector.calculate_expected_value(
                    bet['model_prob'],
                    bet['odds'],
                    bet['stake']
                )
        
        # Agrupar picks por partido
        picks_by_match = {}
        for bet in value_bets:
            match_key = bet['match']
            if match_key not in picks_by_match:
                picks_by_match[match_key] = []
            picks_by_match[match_key].append(bet)
        
        # Seleccionar el mejor pick de cada partido
        best_picks = []
        
        for match, picks in picks_by_match.items():
            # Filtrar picks válidos
            valid_picks = [p for p in picks if PickSelector.is_valid_pick(p)]
            
            if not valid_picks:
                logger.warning(
                    "No valid picks after filtering",
                    match=match,
                    total_picks=len(picks),
                    filtered_out=len(picks)
                )
                continue
            
            # Ordenar por EV (mayor a menor)
            valid_picks.sort(key=lambda x: x['expected_value'], reverse=True)
            
            # Tomar el mejor
            best_pick = valid_picks[0]
            
            # Si hay empate técnico en EV (diferencia < 5%), aplicar desempate
            if len(valid_picks) > 1:
                second_best = valid_picks[1]
                ev_diff_pct = abs(best_pick['expected_value'] - second_best['expected_value']) / abs(best_pick['expected_value'])
                
                if ev_diff_pct < 0.05:  # Diferencia menor a 5%
                    # Desempate por edge
                    if second_best['edge'] > best_pick['edge']:
                        best_pick = second_best
                    # Si edge también es similar, desempate por probabilidad
                    elif abs(second_best['edge'] - best_pick['edge']) < 0.02:
                        if second_best['model_prob'] > best_pick['model_prob']:
                            best_pick = second_best
                        # Si probabilidad también es similar, desempate por línea estándar
                        elif abs(second_best['model_prob'] - best_pick['model_prob']) < 0.05:
                            if PickSelector.get_line_preference_score(second_best['goal_line']) > \
                               PickSelector.get_line_preference_score(best_pick['goal_line']):
                                best_pick = second_best
            
            logger.info(
                "Selected best pick for match",
                match=match,
                goal_line=best_pick['goal_line'],
                bet_type=best_pick['bet_type'],
                odds=best_pick['odds'],
                edge=f"{best_pick['edge']:.1%}",
                probability=f"{best_pick['model_prob']:.1%}",
                ev=f"{best_pick['expected_value']:,.0f}",
                total_valid_picks=len(valid_picks),
                total_picks=len(picks)
            )
            
            best_picks.append(best_pick)
        
        return best_picks
    
    @staticmethod
    def select_by_criteria(
        value_bets: List[Dict[str, Any]], 
        criteria: str = 'ev'
    ) -> List[Dict[str, Any]]:
        """
        Seleccionar el mejor pick por partido según criterio específico.
        
        DEPRECATED: Usar select_best_pick_per_match() que implementa la regla operativa.
        
        Args:
            value_bets: Lista de value bets
            criteria: Criterio de selección
                - 'ev': Valor esperado (recomendado)
                - 'edge': Mayor edge
                - 'odds': Mayor cuota
                - 'prob': Mayor probabilidad (más seguro)
                
        Returns:
            Lista con el mejor pick por partido
        """
        logger.warning("select_by_criteria is deprecated, use select_best_pick_per_match instead")
        return PickSelector.select_best_pick_per_match(value_bets)
