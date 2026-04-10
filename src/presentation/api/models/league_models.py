"""
Modelos de Request/Response para la API de League Activation.

Contiene los modelos Pydantic usados en los endpoints de la REST API.
"""

from datetime import date, timedelta
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel


class AvailableLeagueResponse(BaseModel):
    """Response para liga disponible."""
    external_id: int
    name: str
    country: str
    season: int
    league_type: str
    match_count: int
    exists_in_db: bool


class TeamMappingResponse(BaseModel):
    """Response para mapping de equipo."""
    provider_name: str
    external_id: str
    has_canonical_team: bool
    canonical_team_id: Optional[str]


class LeagueAnalysisResponse(BaseModel):
    """Response para análisis de liga."""
    league_id: Optional[str]
    external_id: int
    name: str
    country: str
    season: int
    total_teams: int
    teams_with_mapping: int
    teams_without_mapping: List[TeamMappingResponse]
    total_matches: int
    finished_matches: int
    not_started_matches: int
    matches_with_complete_teams: int
    is_ready_for_picks: bool
    readiness_level: str
    missing_data: List[str]
    recommendations: List[str]


class LeagueActivationRequest(BaseModel):
    """Request para activar una liga."""
    season: int = 2026


class LeagueActivationResponse(BaseModel):
    """Response para activación de liga."""
    success: bool
    league_id: Optional[str]
    name: str
    matches_imported: int
    matches_updated: int
    teams_created: int
    teams_mapped: int
    errors: List[str]


class LeagueStatusResponse(BaseModel):
    """Response para estado de liga."""
    league_id: str
    name: str
    country: str
    season: int
    league_type: str
    competition_type: Optional[str]
    team_type: Optional[str]
    importance: Optional[str]
    total_matches: int
    finished_matches: int