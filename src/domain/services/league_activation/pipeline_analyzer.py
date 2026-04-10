"""
Pipeline Analyzer - Analiza si una liga tiene los datos necesarios para generar picks.

Este servicio examina el estado de una liga para determinar si está lista
para generar picks, verificando:
1. Existencia de la liga en DB
2. Mappings de equipos (debe tener canonical_team_id)
3. Partidos históricos con datos suficientes
4. Estado de los mappings de partidos
"""

from dataclasses import dataclass
from typing import Optional, List
from uuid import UUID


@dataclass
class TeamMappingStatus:
    """Estado del mapping de un equipo."""
    team_name: str
    team_external_id: Optional[str]
    canonical_team_id: Optional[UUID]
    has_mapping: bool
    is_new: bool  # True si es equipo nuevo en la fuente


@dataclass
class MatchMappingStatus:
    """Estado del mapping de un partido."""
    match_id: UUID
    home_team: str
    away_team: str
    status: str  # NS, FT, etc.
    has_home_team_id: bool
    has_away_team_id: bool
    is_complete: bool  # True si ambos equipos tienen IDs


@dataclass
class LeaguePipelineStatus:
    """Estado completo del pipeline de una liga."""
    league_id: UUID
    league_name: str
    external_id: int
    season: int
    country: str
    
    # Estado de equipos
    total_teams: int
    teams_with_mapping: int
    teams_without_mapping: int
    teams_created: int  # equipos nuevos que se crearon durante el análisis
    
    # Estado de partidos
    total_matches: int
    matches_with_complete_mapping: int
    matches_partial: int
    matches_without_teams: int
    
    # Partidos históricos
    historical_finished: int  # FT
    historical_not_started: int  # NS
    
    # Estado general
    is_ready_for_picks: bool
    readiness_level: str  # "READY", "PARTIAL", "NOT_READY"
    missing_data: List[str]  # Lista de datos que faltan
    
    # Detalles
    teams_without_mapping: List[TeamMappingStatus]
    matches_without_complete_mapping: List[MatchMappingStatus]


class PipelineAnalyzer:
    """
    Analiza si una liga tiene los datos necesarios para generar picks.
    """
    
    def __init__(self, league_repository, team_repository, match_repository):
        """
        Inicializar analyzer.
        
        Args:
            league_repository: Repositorio de ligas
            team_repository: Repositorio de equipos (canonical)
            match_repository: Repositorio de partidos
        """
        self.league_repository = league_repository
        self.team_repository = team_repository
        self.match_repository = match_repository
    
    async def analyze(self, league_external_id: int, season: int) -> LeaguePipelineStatus:
        """
        Analizar una liga para determinar si está lista para generar picks.
        
        Args:
            league_external_id: ID externo de la liga (API-Football)
            season: Temporada a analizar
            
        Returns:
            LeaguePipelineStatus con el análisis completo
        """
        # 1. Obtener liga
        league = await self.league_repository.find_by_external_id(league_external_id, season)
        
        if not league:
            return self._create_not_found_status(league_external_id, season)
        
        # 2. Obtener equipos de la temporada
        teams = await self.team_repository.get_teams_for_season(league.id, season)
        
        # 3. Obtener partidos de la temporada
        matches = await self.match_repository.get_matches_by_league(league.id)
        
        # 4. Analizar estado de equipos
        teams_with_mapping = 0
        teams_without_mapping = 0
        teams_created = 0
        teams_without_mapping_list = []
        
        for team in teams:
            if team.canonical_team_id is not None:
                teams_with_mapping += 1
            else:
                teams_without_mapping += 1
                teams_without_mapping_list.append(TeamMappingStatus(
                    team_name=team.provider_name,
                    team_external_id=team.external_id,
                    canonical_team_id=None,
                    has_mapping=False,
                    is_new=team.is_new
                ))
                if team.is_new:
                    teams_created += 1
        
        # 5. Analizar estado de partidos
        matches_complete = 0
        matches_partial = 0
        matches_no_teams = 0
        historical_ft = 0
        historical_ns = 0
        matches_without_complete = []
        
        for match in matches:
            if match.status == 'FT':
                historical_ft += 1
            elif match.status == 'NS':
                historical_ns += 1
            
            has_home = match.home_team_id is not None
            has_away = match.away_team_id is not None
            
            if has_home and has_away:
                matches_complete += 1
            elif has_home or has_away:
                matches_partial += 1
                matches_no_teams += 2  # Contar ambos
                matches_without_complete.append(MatchMappingStatus(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    status=match.status,
                    has_home_team_id=has_home,
                    has_away_team_id=has_away,
                    is_complete=False
                ))
            else:
                matches_no_teams += 1
                matches_without_complete.append(MatchMappingStatus(
                    match_id=match.id,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    status=match.status,
                    has_home_team_id=False,
                    has_away_team_id=False,
                    is_complete=False
                ))
        
        # 6. Determinar readiness
        is_ready = (
            teams_without_mapping == 0 and 
            matches_no_teams == 0 and
            historical_ft >= 10
        )
        
        readiness_level = "READY"
        missing_data = []
        
        if teams_without_mapping > 0:
            readiness_level = "PARTIAL"
            missing_data.append(f"{teams_without_mapping} equipos sin mapping")
        
        if matches_no_teams > 0:
            readiness_level = "PARTIAL"
            missing_data.append(f"{matches_no_teams} partidos sin team IDs")
        
        if historical_ft < 10:
            readiness_level = "NOT_READY"
            missing_data.append(f"Solo {historical_ft} partidos FT (mínimo 10)")
        
        if historical_ft == 0 and historical_ns == 0:
            readiness_level = "NOT_READY"
            missing_data.append("No hay partidos en esta temporada")
        
        return LeaguePipelineStatus(
            league_id=league.id,
            league_name=league.name,
            external_id=league_external_id,
            season=season,
            country=league.country,
            total_teams=len(teams),
            teams_with_mapping=teams_with_mapping,
            teams_without_mapping=teams_without_mapping,
            teams_created=teams_created,
            total_matches=len(matches),
            matches_with_complete_mapping=matches_complete,
            matches_partial=matches_partial,
            matches_without_teams=matches_no_teams,
            historical_finished=historical_ft,
            historical_not_started=historical_ns,
            is_ready_for_picks=is_ready,
            readiness_level=readiness_level,
            missing_data=missing_data,
            teams_without_mapping=teams_without_mapping_list[:10],  # Limitar a 10
            matches_without_complete_mapping=matches_without_complete[:10]  # Limitar a 10
        )
    
    def _create_not_found_status(self, league_external_id: int, season: int) -> LeaguePipelineStatus:
        """Crear estado para liga no encontrada."""
        return LeaguePipelineStatus(
            league_id=None,
            league_name="No encontrada",
            external_id=league_external_id,
            season=season,
            country="",
            total_teams=0,
            teams_with_mapping=0,
            teams_without_mapping=0,
            teams_created=0,
            total_matches=0,
            matches_with_complete_mapping=0,
            matches_partial=0,
            matches_without_teams=0,
            historical_finished=0,
            historical_not_started=0,
            is_ready_for_picks=False,
            readiness_level="NOT_FOUND",
            missing_data=[f"Liga {league_external_id} temporada {season} no existe en DB"],
            teams_without_mapping=[],
            matches_without_complete_mapping=[]
        )