"""
Modelo de probabilidad Over/Under basado en distribución de Poisson bivariada.

Calcula probabilidades usando una matriz de resultados combinados
a partir de los xG esperados de cada equipo (distribuciones independientes).
"""

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass
class PoissonResult:
    """Resultado del cálculo Poisson para una línea de goles."""
    goal_line: float
    prob_under: float
    prob_over: float


@dataclass
class PoissonMarketResult:
    """Resultado completo incluyendo comparación con mercado."""
    goal_line: float
    prob_under: float
    prob_over: float
    prob_market: float  # Probabilidad implícita del mercado (para el lado con edge)
    edge: float
    ev: float
    bet_type: str  # 'OVER' o 'UNDER'


class PoissonModel:
    """
    Modelo Poisson bivariado para mercados de goles.
    
    Cada equipo sigue una distribución de Poisson independiente.
    La matriz de resultados combina ambas distribuciones para
    obtener probabilidades exactas de Over/Under.
    """

    MAX_GOALS = 8  # Calcular probabilidades de 0 a 8 goles por equipo

    @staticmethod
    def _poisson_pmf(k: int, lam: float) -> float:
        """Probabilidad de exactamente k goles con media lambda."""
        lam = float(lam)
        if lam <= 0:
            return 1.0 if k == 0 else 0.0
        return (math.exp(-lam) * (lam ** k)) / math.factorial(k)

    @classmethod
    def goal_probabilities(cls, lam: float) -> List[float]:
        """Distribución de probabilidad de goles para un equipo."""
        probs = [cls._poisson_pmf(k, lam) for k in range(cls.MAX_GOALS + 1)]
        return probs

    @classmethod
    def score_matrix(cls, home_xg: float, away_xg: float, rho: float = 0.0) -> List[List[float]]:
        """
        Construir matriz de probabilidades de resultados.

        matrix[i][j] = P(home=i, away=j)

        Si rho != 0, aplica corrección Dixon-Coles para ajustar
        correlación en resultados de pocos goles.
        """
        home_probs = cls.goal_probabilities(home_xg)
        away_probs = cls.goal_probabilities(away_xg)

        matrix = []
        for i in range(cls.MAX_GOALS + 1):
            row = []
            for j in range(cls.MAX_GOALS + 1):
                row.append(home_probs[i] * away_probs[j])
            matrix.append(row)

        if rho != 0.0:
            from src.domain.services.dixon_coles import DixonColesCorrector
            matrix = DixonColesCorrector.apply_correction(matrix, home_xg, away_xg, rho)

        return matrix


    @classmethod
    def calculate_over_under(
        cls, home_xg: float, away_xg: float, goal_line: float,
        rho: float = 0.0,
    ) -> PoissonResult:
        """
        Calcular probabilidad Over/Under para una línea de goles.
        
        Args:
            home_xg: Expected goals del equipo local
            away_xg: Expected goals del equipo visitante
            goal_line: Línea de goles (1.5, 2.5, 3.5, etc.)
            rho: Parámetro Dixon-Coles (0.0 = sin corrección)
        
        Returns:
            PoissonResult con prob_under y prob_over
        """
        matrix = cls.score_matrix(home_xg, away_xg, rho=rho)
        threshold = int(goal_line)  # 2.5 -> 2 (under = total <= 2)

        prob_under = 0.0
        for i in range(cls.MAX_GOALS + 1):
            for j in range(cls.MAX_GOALS + 1):
                if i + j <= threshold:
                    prob_under += matrix[i][j]

        prob_over = 1.0 - prob_under
        return PoissonResult(
            goal_line=goal_line,
            prob_under=prob_under,
            prob_over=prob_over,
        )

    @classmethod
    def calculate_all_lines(
        cls, home_xg: float, away_xg: float,
        lines: List[float] = None,
        rho: float = 0.0,
    ) -> List[PoissonResult]:
        """Calcular Over/Under para múltiples líneas."""
        if lines is None:
            lines = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5]

        # Construir matriz una sola vez
        matrix = cls.score_matrix(home_xg, away_xg, rho=rho)
        results = []

        for line in lines:
            threshold = int(line)
            prob_under = 0.0
            for i in range(cls.MAX_GOALS + 1):
                for j in range(cls.MAX_GOALS + 1):
                    if i + j <= threshold:
                        prob_under += matrix[i][j]
            prob_over = 1.0 - prob_under
            results.append(PoissonResult(
                goal_line=line,
                prob_under=prob_under,
                prob_over=prob_over,
            ))

        return results

    @classmethod
    def calculate_with_market(
        cls, home_xg: float, away_xg: float,
        goal_line: float, over_odds: float, under_odds: float,
        rho: float = 0.0,
    ) -> PoissonMarketResult:
        """
        Calcular probabilidad Poisson y comparar con cuotas del mercado.
        
        Returns:
            PoissonMarketResult con edge y EV para el lado con mayor ventaja
        """
        result = cls.calculate_over_under(home_xg, away_xg, goal_line, rho=rho)

        # Probabilidad implícita del mercado (sin remover margen)
        market_prob_over = 1.0 / over_odds if over_odds > 0 else 0
        market_prob_under = 1.0 / under_odds if under_odds > 0 else 0

        # Edge para cada lado
        edge_over = result.prob_over - market_prob_over
        edge_under = result.prob_under - market_prob_under

        # EV = (prob * odds) - 1
        ev_over = (result.prob_over * over_odds) - 1
        ev_under = (result.prob_under * under_odds) - 1

        # Elegir el lado con mayor edge
        if edge_over >= edge_under:
            return PoissonMarketResult(
                goal_line=goal_line,
                prob_under=result.prob_under,
                prob_over=result.prob_over,
                prob_market=market_prob_over,
                edge=edge_over,
                ev=ev_over,
                bet_type='OVER',
            )
        else:
            return PoissonMarketResult(
                goal_line=goal_line,
                prob_under=result.prob_under,
                prob_over=result.prob_over,
                prob_market=market_prob_under,
                edge=edge_under,
                ev=ev_under,
                bet_type='UNDER',
            )
