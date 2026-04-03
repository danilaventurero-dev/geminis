"""
Modelos de dominio para identidad canónica de ligas.

Dataclasses puras sin dependencias de infraestructura.
Representan las entidades estables que desacoplan la identidad
interna del sistema de nombres, temporadas e IDs del proveedor.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

from src.domain.models.league_lifecycle import LeagueState


@dataclass(frozen=True)
class CanonicalLeague:
    """Entidad estable que representa una competición a través de temporadas."""
    id: UUID
    slug: str                    # "chile-primera-division"
    display_name: str            # "Primera División Chile"
    country: str
    season_type: str             # "calendar" | "cross_year"
    current_season: int
    provider_current_season: Optional[int]
    season_last_checked_at: Optional[datetime]
    competition_type: Optional[str]   # "league", "cup_domestic", etc.
    team_type: Optional[str]          # "club", "national_team"
    importance: Optional[str]         # "high", "medium", "low"
    is_active: bool
    league_state: LeagueState = LeagueState.ACTIVE


@dataclass(frozen=True)
class LeagueSourceMapping:
    """Vincula identidad de liga del proveedor a canonical league."""
    id: UUID
    canonical_league_id: UUID
    source: str                  # "api_football"
    external_id: int             # API-Football league ID
    season: int
    provider_league_name: str    # nombre exacto del proveedor
    last_reconciled_at: Optional[datetime]


@dataclass(frozen=True)
class LeagueAlias:
    """Variante de nombre conocida para una canonical league."""
    id: UUID
    canonical_league_id: UUID
    alias_name: str
    source: str                  # "api_football", "manual", "migration"


@dataclass(frozen=True)
class CanonicalTeam:
    """Entidad estable que representa un equipo a través de temporadas."""
    id: UUID
    slug: str                    # "colo-colo-chile"
    display_name: str            # "Colo-Colo"
    country: str
    is_active: bool


@dataclass(frozen=True)
class TeamSourceMapping:
    """Vincula identidad de equipo del proveedor a canonical team."""
    id: UUID
    canonical_team_id: UUID
    source: str                  # "api_football"
    external_id: str             # API-Football team ID (string para flexibilidad)
    season: int
    provider_team_name: str      # nombre exacto del proveedor
    provider_team_name_normalized: str


@dataclass(frozen=True)
class TeamAlias:
    """Variante de nombre conocida para un canonical team."""
    id: UUID
    canonical_team_id: UUID
    alias_name: str
    alias_name_normalized: str
    source: str                  # "api_football", "manual", "migration"
