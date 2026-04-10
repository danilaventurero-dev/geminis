"""
Modelos de dominio para league activation.

Dataclasses puras para representar el estado de equipos y partidos
durante el análisis de una liga.
"""

from dataclasses import dataclass
from typing import Optional
from uuid import UUID


@dataclass
class LeagueTeamForAnalysis:
    """Equipo de una liga con información de mapping."""
    id: UUID
    provider_name: str
    external_id: Optional[str]
    canonical_team_id: Optional[UUID]
    is_new: bool  # True si es equipo nuevo (no existía en DB)


@dataclass
class MatchForAnalysis:
    """Partido con información de mapping."""
    id: UUID
    home_team: str
    away_team: str
    home_team_id: Optional[UUID]
    away_team_id: Optional[UUID]
    status: str  # NS, FT, etc.
    fecha: str


@dataclass
class LeagueInfo:
    """Información de una liga."""
    id: UUID
    external_id: int
    name: str
    country: str
    season: int
    league_type: Optional[str]
    competition_type: Optional[str]
    team_type: Optional[str]
    importance: Optional[str]