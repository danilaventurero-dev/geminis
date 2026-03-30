"""
Data models for the Match Simulation Engine.

This module defines dataclasses for goal distributions, score matrices,
market probabilities, and simulation results used in the Poisson-based
match simulation system.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID


@dataclass
class GoalDistribution:
    """Distribución de probabilidad de goles (0-6)."""
    expected_goals: float
    probabilities: List[float]  # 7 elementos: P(0), P(1), ..., P(6)
    is_normalized: bool  # True si se aplicó normalización


@dataclass
class ScoreMatrix:
    """Matriz de probabilidades de marcadores."""
    probabilities: Dict[str, float]  # {"0-0": 0.0234, "1-0": 0.0456, ...}
    total_probability: float  # Debe ser ≈ 1.0
    most_likely_scores: List[tuple[str, float]]  # Top 10 scorelines


@dataclass
class MarketProbabilities:
    """Probabilidades de todos los mercados de apuestas."""
    # 1X2 Market
    prob_home_win: float
    prob_draw: float
    prob_away_win: float
    # Over/Under Market
    prob_over_25: float
    prob_under_25: float
    # BTTS Market
    prob_btts_yes: float
    prob_btts_no: float


@dataclass
class SimulationResult:
    """Resultado completo de simulación de un partido."""
    match_id: Optional[UUID]
    expected_home_goals: float
    expected_away_goals: float
    # Market probabilities
    prob_home_win: float
    prob_draw: float
    prob_away_win: float
    prob_over_25: float
    prob_under_25: float
    prob_btts_yes: float
    prob_btts_no: float
    # Score matrix
    score_matrix: Dict[str, float]
    top_10_scores: List[tuple[str, float]]
    # Metadata
    simulation_timestamp: datetime
    error_message: Optional[str] = None
