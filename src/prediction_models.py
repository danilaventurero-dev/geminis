"""
Data models for the Goals Prediction Engine.

This module defines dataclasses for statistics, ratings, and prediction results
used in the Expected Goals (xG) calculation system.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass
class TeamSeasonStatistics:
    """Estadísticas de temporada completa de un equipo."""
    team_name: str
    league_id: UUID
    # Home statistics
    avg_home_goals_scored: Optional[float]
    avg_home_goals_conceded: Optional[float]
    avg_home_xg: Optional[float]
    avg_home_xga: Optional[float]
    home_matches_count: int
    # Away statistics
    avg_away_goals_scored: Optional[float]
    avg_away_goals_conceded: Optional[float]
    avg_away_xg: Optional[float]
    avg_away_xga: Optional[float]
    away_matches_count: int


@dataclass
class TeamRecentForm:
    """Estadísticas de forma reciente (últimos 5 partidos)."""
    team_name: str
    last5_goals_scored: Optional[float]
    last5_goals_conceded: Optional[float]
    last5_xg: Optional[float]
    last5_xga: Optional[float]
    matches_count: int  # Puede ser < 5 si el equipo es nuevo
    # Split local/visita para xG reciente
    last5_home_xg_for: Optional[float] = None
    last5_home_xga: Optional[float] = None
    last5_away_xg_for: Optional[float] = None
    last5_away_xga: Optional[float] = None
    home_matches_count: int = 0
    away_matches_count: int = 0


@dataclass
class LeagueAverages:
    """Promedios de liga para normalización."""
    league_id: UUID
    season: int
    league_avg_home_goals: Optional[float]
    league_avg_away_goals: Optional[float]
    league_avg_home_xg: Optional[float]
    league_avg_away_xg: Optional[float]
    matches_count: int


@dataclass
class TeamRatings:
    """Ratings de ataque y defensa de un equipo."""
    team_name: str
    attack_rating: Optional[float]
    defense_rating: Optional[float]
    is_home: bool  # Indica si los ratings son para contexto de local


@dataclass
class ExpectedGoalsResult:
    """Resultado del cálculo de goles esperados."""
    match_id: Optional[UUID]
    expected_home_goals: Optional[float]
    expected_away_goals: Optional[float]
    error_message: Optional[str] = None
    # Componentes intermedios del LambdaCalculator
    lambda_home_struct: Optional[float] = None
    lambda_away_struct: Optional[float] = None
    lambda_home_recent: Optional[float] = None
    lambda_away_recent: Optional[float] = None


@dataclass
class MatchPredictionRequest:
    """Request para calcular goles esperados de un partido."""
    match_id: Optional[UUID] = None
    home_team: str = ""  # DEPRECATED: Use home_team_id instead
    away_team: str = ""  # DEPRECATED: Use away_team_id instead
    home_team_id: Optional[UUID] = None  # Preferred: UUID of home team
    away_team_id: Optional[UUID] = None  # Preferred: UUID of away team
    league_id: Optional[UUID] = None
    reference_date: Optional[datetime] = None
    season: int = 2024  # Season year for team lookups


@dataclass
class LambdaConfig:
    """
    Configuración de parámetros del LambdaCalculator.

    V2.0.0 (EXP_B): Clamp reciente [0.75, 1.35] + peso 80/20.
    Validado con walk-forward + isotonic calibration: Brier 0.2491 < 0.25.
    """
    recent_matches: int = 5
    season_weight: float = 0.80
    recent_weight: float = 0.20
    fallback_weight: float = 5.0
    fallback_weight_recent: float = 3.0
    lambda_home_min: float = 0.20
    lambda_home_max: float = 3.50
    lambda_away_min: float = 0.20
    lambda_away_max: float = 3.00
    ratio_min: float = 0.50
    ratio_max: float = 1.80
    ratio_min_recent: float = 0.75
    ratio_max_recent: float = 1.35
    rho_dixon_coles: float = 0.0  # Reservado para corrección Dixon-Coles futura
    model_version: str = "2.0.0"

    def __post_init__(self):
        if not abs((self.season_weight + self.recent_weight) - 1.0) < 1e-9:
            raise ValueError(
                f"Weights must sum to 1.0, got {self.season_weight + self.recent_weight}"
            )


@dataclass
class LambdaResult:
    """Resultado del cálculo de lambdas con componentes intermedios."""
    lambda_home: Optional[float]
    lambda_away: Optional[float]
    lambda_home_struct: Optional[float]
    lambda_away_struct: Optional[float]
    lambda_home_recent: Optional[float]
    lambda_away_recent: Optional[float]
    effective_season_weight: float = 0.70
    effective_recent_weight: float = 0.30
    used_xg_real: bool = True  # False si usó fallback de goles
    model_version: str = "1.0.0"
    error_message: Optional[str] = None
