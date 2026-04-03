"""
Modelos de dominio para auditoría de identidad canónica.

Dataclasses puras sin dependencias de infraestructura.
Representan reportes de salud, entradas de drift de temporada
y anomalías detectadas por el servicio de auditoría.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass(frozen=True)
class IdentityHealthReport:
    """Reporte de salud de identidad del sistema."""

    # Leagues
    total_canonical_leagues: int
    leagues_with_mapping: int
    leagues_with_season_drift: int
    stale_leagues: int  # no reconciled in 30+ days

    # Teams
    total_canonical_teams: int
    teams_with_mapping: int
    fragmented_teams: int  # multiple internal_team_ids for same external_id

    # Matches
    total_matches: int
    matches_with_external_mapping: int
    matches_with_canonical_league: int
    matches_with_valid_team_ids: int
    ghost_matches: int  # NS + fecha > 7 days ago
    league_name_mismatches: int

    generated_at: datetime


@dataclass(frozen=True)
class SeasonDriftEntry:
    """Liga con discrepancia de temporada."""

    league_slug: str
    display_name: str
    db_season: int
    provider_season: int


@dataclass(frozen=True)
class AuditAnomaly:
    """Anomalía detectada por el audit."""

    category: str  # "league", "team", "match"
    severity: str  # "error", "warning", "info"
    description: str
    entity_id: Optional[UUID]
    auto_fixable: bool
