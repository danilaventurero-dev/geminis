"""
Modelos de dominio para exploración de ligas en sandbox.

Dataclasses puras sin dependencias de infraestructura.
Representan las entidades del flujo de descubrimiento,
picks sandbox y scorecards de observación.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass(frozen=True)
class LeagueCandidate:
    """Liga candidata descubierta en API-Football que no existe en el sistema."""
    external_id: int
    name: str
    country: str
    league_type: str        # "League" / "Cup"
    season: int
    total_fixtures: int
    finished_fixtures: int


@dataclass
class SandboxPickData:
    """Pick generado por Pipeline D para una liga en sandbox."""
    match_id: UUID
    league_id: UUID
    home_team: str
    away_team: str
    match_date: datetime
    goal_line: float
    bet_type: str               # "over" / "under"
    model_probability: float
    market_odds: Optional[float] = None
    edge: Optional[float] = None
    actual_goals: Optional[int] = None
    result: Optional[str] = None    # "won" / "lost" / None (pendiente)
    pipeline_version: str = "D"


@dataclass(frozen=True)
class ScorecardMetrics:
    """Métricas del scorecard de observación para una liga sandbox."""
    league_name: str
    league_external_id: int
    total_picks: int
    resolved_picks: int
    won: int
    lost: int
    hit_rate: Optional[float]       # won / (won + lost)
    roi: Optional[float]            # profit / total_staked
    brier_score: Optional[float]    # mean((p - outcome)^2)
    odds_coverage: Optional[float]  # matches_with_odds / total_matches
    days_inactive: int
    sample_warning: bool            # True si resolved_picks < 15
    generated_at: datetime
    pipeline_version: str
