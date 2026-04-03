"""
Modelos de dominio para el ciclo de vida de ligas.

Define el estado de salud de las ligas y las evaluaciones
que determinan transiciones entre estados del ciclo de vida.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID


class LeagueState(str, Enum):
    """Estado del ciclo de vida de una liga canónica."""
    ACTIVE = "active"
    WATCHLIST = "watchlist"
    SANDBOX = "sandbox"
    DISABLED = "disabled"


@dataclass(frozen=True)
class HealthMetrics:
    """Métricas de salud calculadas para una liga en un momento dado."""
    resolved_picks: int
    total_matches: int
    roi: Optional[float]
    brier_score: Optional[float]
    hit_rate: Optional[float]
    odds_coverage: Optional[float]
    days_inactive: int
    data_integrity_score: Optional[float]


@dataclass(frozen=True)
class HealthEvaluation:
    """Registro de auditoría de una evaluación de salud de liga."""
    id: UUID
    canonical_league_id: UUID
    state_before: LeagueState
    state_after: LeagueState
    transition_reason: str
    metrics: HealthMetrics
    evaluation_type: str          # "scheduled" | "manual"
    evaluated_at: datetime
