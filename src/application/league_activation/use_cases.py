"""
League Activation Use Cases - Casos de uso desacoplados de la interfaz.

Estos use cases pueden ser usados por CLI, REST API, o cualquier otra interfaz.
"""

from dataclasses import dataclass
from typing import List, Optional
from uuid import UUID


@dataclass
class AvailableLeague:
    """Liga disponible en API-Football."""
    external_id: int
    name: str
    country: str
    season: int
    league_type: str
    match_count: int
    exists_in_db: bool


@dataclass
class TeamMappingInfo:
    """Información de mapping de un equipo."""
    provider_name: str
    external_id: str
    has_canonical_team: bool
    canonical_team_id: Optional[UUID]


@dataclass
class LeagueAnalysis:
    """Análisis completo de una liga."""
    league_id: UUID
    external_id: int
    name: str
    country: str
    season: int
    
    # Equipos
    total_teams: int
    teams_with_mapping: int
    teams_without_mapping: List[TeamMappingInfo]
    
    # Partidos
    total_matches: int
    finished_matches: int
    not_started_matches: int
    matches_with_complete_teams: int
    
    # Readiness
    is_ready_for_picks: bool
    readiness_level: str  # "READY", "PARTIAL", "NOT_READY"
    missing_data: List[str]
    recommendations: List[str]


@dataclass
class LeagueActivationResult:
    """Resultado de activar una liga."""
    success: bool
    league_id: Optional[UUID]
    name: str
    matches_imported: int
    matches_updated: int
    teams_created: int
    teams_mapped: int
    errors: List[str]


# ============================================================================
# PORTS (Interfaces que deben ser implementadas por infraestructura)
# ============================================================================

class LeagueInfoPort:
    """Puerto para obtener información de la fuente de datos."""
    
    async def get_available_leagues(self, date_str: str) -> List[AvailableLeague]:
        """Obtener ligas disponibles para una fecha."""
        raise NotImplementedError
    
    async def get_leagues_by_country(self, country: str) -> List[AvailableLeague]:
        """Obtener ligas por país."""
        raise NotImplementedError
    
    async def get_league_info(self, external_id: int) -> Optional[dict]:
        """Obtener información de una liga específica."""
        raise NotImplementedError
    
    async def get_fixtures(self, league_id: int, season: int) -> List[dict]:
        """Obtener partidos de unaliga."""
        raise NotImplementedError


class LeagueRepositoryPort:
    """Puerto para acceder a datos de la liga en DB."""
    
    async def find_by_external_id(self, external_id: int, season: int) -> Optional[dict]:
        """Buscar liga por external_id y season."""
        raise NotImplementedError
    
    async def create(self, league_data: dict) -> UUID:
        """Crear nueva liga."""
        raise NotImplementedError
    
    async def get_teams_with_mapping(self, league_id: UUID) -> List[dict]:
        """Obtener equipos de la liga con su estado de mapping."""
        raise NotImplementedError
    
    async def get_match_stats(self, league_id: UUID) -> dict:
        """Obtener estadísticas de partidos."""
        raise NotImplementedError
    
    async def create_team_mapping(self, team_data: dict) -> UUID:
        """Crear mapping de equipo."""
        raise NotImplementedError
    
    async def get_team_mapping(self, external_id: str) -> Optional[dict]:
        """Obtener mapping existente de equipo."""
        raise NotImplementedError
    
    async def get_all_league_ids(self) -> set:
        """Obtener todos los IDs de ligas en la DB."""
        raise NotImplementedError
    
    async def create_match(self, match_data: dict) -> UUID:
        """Crear partido."""
        raise NotImplementedError
    
    async def get_match_by_external_id(self, external_id: int) -> Optional[dict]:
        """Buscar partido por external_id."""
        raise NotImplementedError
    
    async def update_match(self, match_id: UUID, data: dict) -> None:
        """Actualizar partido."""
        raise NotImplementedError


# ============================================================================
# USE CASES
# ============================================================================

class ListAvailableLeaguesUseCase:
    """Caso de uso: Listar ligas disponibles en la fuente de datos."""
    
    def __init__(self, league_port: LeagueInfoPort, league_repo: LeagueRepositoryPort):
        self.league_port = league_port
        self.league_repo = league_repo
    
    async def execute(self, date_str: str = None) -> List[AvailableLeague]:
        """
        Listar ligas disponibles.
        
        Args:
            date_str: Fecha en formato YYYY-MM-DD (default: mañana)
            
        Returns:
            Lista de AvailableLeague con su estado en DB
        """
        # Obtener ligas de la fuente
        available = await self.league_port.get_available_leagues(date_str)
        
        # Obtener IDs de ligas en DB
        db_league_ids = await self._get_db_league_ids()
        
        # Crear nuevas instancias con el estado actualizado (AvailableLeague es frozen)
        result = []
        for league in available:
            result.append(AvailableLeague(
                external_id=league.external_id,
                name=league.name,
                country=league.country,
                season=league.season,
                league_type=league.league_type,
                match_count=league.match_count,
                exists_in_db=league.external_id in db_league_ids
            ))
        
        return result
    
    async def _get_db_league_ids(self) -> set:
        """Obtener IDs de ligas en DB."""
        # Use the league_repo to get the IDs
        return await self.league_repo.get_all_league_ids()


class AnalyzeLeagueUseCase:
    """Caso de uso: Analizar si una liga está lista para generar picks."""
    
    def __init__(self, league_port: LeagueInfoPort, league_repo: LeagueRepositoryPort):
        self.league_port = league_port
        self.league_repo = league_repo
    
    async def execute(self, external_id: int, season: int) -> LeagueAnalysis:
        """
        Analizar disponibilidad de pipeline para una liga.
        
        Args:
            external_id: ID de la liga en la fuente
            season: Temporada
            
        Returns:
            LeagueAnalysis con el análisis completo
        """
        # 1. Verificar si la liga existe en DB
        db_league = await self.league_repo.find_by_external_id(external_id, season)
        
        if not db_league:
            return self._create_not_found_analysis(external_id, season)
        
        # 2. Obtener equipos con su estado de mapping
        teams = await self.league_repo.get_teams_with_mapping(db_league["id"])
        
        # 3. Obtener estadísticas de partidos
        match_stats = await self.league_repo.get_match_stats(db_league["id"])
        
        # 4. Analizar
        teams_with_mapping = [t for t in teams if t.get("canonical_team_id")]
        teams_without = [t for t in teams if not t.get("canonical_team_id")]
        
        is_ready = len(teams_without) == 0 and match_stats.get("finished", 0) >= 10
        
        missing = []
        recommendations = []
        
        if match_stats.get("finished", 0) < 10:
            missing.append(f"Solo {match_stats.get('finished', 0)} partidos FT (mínimo 10)")
            recommendations.append("Sincronizar más partidos históricos")
        
        if len(teams_without) > 0:
            missing.append(f"{len(teams_without)} equipos sin mapping")
            recommendations.append("Los mappings se crearán automáticamente al importar")
        
        return LeagueAnalysis(
            league_id=db_league["id"],
            external_id=external_id,
            name=db_league["name"],
            country=db_league["country"],
            season=season,
            total_teams=len(teams),
            teams_with_mapping=len(teams_with_mapping),
            teams_without_mapping=[
                TeamMappingInfo(
                    provider_name=t["provider_name"],
                    external_id=t["external_id"],
                    has_canonical_team=bool(t.get("canonical_team_id")),
                    canonical_team_id=t.get("canonical_team_id")
                )
                for t in teams_without
            ],
            total_matches=match_stats.get("total", 0),
            finished_matches=match_stats.get("finished", 0),
            not_started_matches=match_stats.get("not_started", 0),
            matches_with_complete_teams=match_stats.get("complete", 0),
            is_ready_for_picks=is_ready,
            readiness_level="READY" if is_ready else "PARTIAL" if len(teams_without) == 0 else "NOT_READY",
            missing_data=missing,
            recommendations=recommendations
        )
    
    def _create_not_found_analysis(self, external_id: int, season: int) -> LeagueAnalysis:
        """Crear análisis para liga no encontrada."""
        return LeagueAnalysis(
            league_id=None,
            external_id=external_id,
            name="No encontrada",
            country="",
            season=season,
            total_teams=0,
            teams_with_mapping=0,
            teams_without_mapping=[],
            total_matches=0,
            finished_matches=0,
            not_started_matches=0,
            matches_with_complete_teams=0,
            is_ready_for_picks=False,
            readiness_level="NOT_FOUND",
            missing_data=[f"Liga {external_id} temporada {season} no existe en DB"],
            recommendations=["Usar league add para importar la liga"]
        )


class ActivateLeagueUseCase:
    """Caso de uso: Activar/importar una nueva liga."""
    
    def __init__(self, league_port: LeagueInfoPort, league_repo: LeagueRepositoryPort):
        self.league_port = league_port
        self.league_repo = league_repo
        # Instanciamos el analizador para validar el readiness
        self.analyzer = AnalyzeLeagueUseCase(league_port, league_repo)
    
    async def execute(self, external_id: int, season: int) -> LeagueActivationResult:
        """
        Activar una nueva liga en el sistema.
        Implementa sincronización inteligente: si la temporada actual no tiene 
        suficientes datos (FT < 10), intenta importar la temporada anterior.
        
        Args:
            external_id: ID de la liga en la fuente
            season: Temporada inicial a importar
        
        Returns:
            LeagueActivationResult con el resultado consolidado
        """
        errors = []
        total_matches_imported = 0
        total_matches_updated = 0
        total_teams_created = 0
        total_teams_mapped = 0
        
        current_season = season
        attempts = 0
        max_attempts = 2  # Temporada actual + una anterior
        
        while attempts < max_attempts:
            # 1. Obtener info de la fuente para la temporada actual del ciclo
            api_league = await self.league_port.get_league_info(external_id)
            
            if not api_league:
                return LeagueActivationResult(
                    success=False,
                    league_id=None,
                    name="",
                    matches_imported=0,
                    matches_updated=0,
                    teams_created=0,
                    teams_mapped=0,
                    errors=[f"Liga {external_id} no encontrada en API-Football"]
                )
            
            league_name = api_league["name"]
            country = api_league["country"]
            league_type = api_league.get("type", "Cup")
            
            # 2. Verificar si ya existe la liga para ESTA temporada
            existing = await self.league_repo.find_by_external_id(external_id, current_season)
            
            if existing:
                league_id = existing["id"]
            else:
                # 3. Crear la liga para la temporada actual del ciclo
                league_id = await self.league_repo.create({
                    "external_id": external_id,
                    "name": league_name,
                    "country": country,
                    "season": current_season,
                    "league_type": league_type,
                    "competition_type": "league",
                    "team_type": "club",
                    "importance": "medium"
                })
            
            # 4. Obtener y importar fixtures de la temporada actual del ciclo
            fixtures = await self.league_port.get_fixtures(external_id, current_season)
            
        for fixture in fixtures:
            result = await self._import_fixture(fixture, league_id, current_season, league_name)
            total_matches_imported += result["imported"]
            total_matches_updated += result["updated"]
            total_teams_created += result["teams_created"]
            total_teams_mapped += result["teams_mapped"]

            
            # 5. ANALIZAR READINESS
            # Verificamos si ya tenemos suficientes partidos FT para generar picks
            analysis = await self.analyzer.execute(external_id, current_season)
            if analysis.is_ready_for_picks:
                break # Ya estamos READY, salimos del bucle
            
            # Si no estamos ready, intentamos con la temporada anterior en el siguiente ciclo
            current_season -= 1
            attempts += 1
        
        return LeagueActivationResult(
            success=True,
            league_id=league_id,
            name=league_name,
            matches_imported=total_matches_imported,
            matches_updated=total_matches_updated,
            teams_created=total_teams_created,
            teams_mapped=total_teams_mapped,
            errors=errors
        )

    
    async def _import_fixture(self, fixture: dict, league_id: UUID, season: int, league_name: str) -> dict:
        """Importar un fixture individual."""
        from uuid import uuid4
        from src.name_normalizer import normalize_name
        
        fid = fixture["fixture"]["id"]
        home_name = fixture["teams"]["home"]["name"]
        away_name = fixture["teams"]["away"]["name"]
        home_api_id = str(fixture["teams"]["home"]["id"])
        away_api_id = str(fixture["teams"]["away"]["id"])
        status = fixture["fixture"]["status"]["short"]
        home_goals = fixture["goals"]["home"]
        away_goals = fixture["goals"]["away"]
        fecha_str = fixture["fixture"]["date"]
        fecha_utc = fecha_str.split("T")[0]
        
        # Check if exists
        existing = await self.league_repo.get_match_by_external_id(fid)
        
        if existing:
            if status == "FT" and home_goals is not None:
                await self.league_repo.update_match(existing["id"], {
                    "status": status,
                    "home_goals": home_goals,
                    "away_goals": away_goals
                })
                return {"imported": 0, "updated": 1, "teams_created": 0, "teams_mapped": 0}
            return {"imported": 0, "updated": 0, "teams_created": 0, "teams_mapped": 0}
        
        # Get or create team IDs
        home_uuid = await self._get_or_create_team(home_api_id, home_name, season)
        away_uuid = await self._get_or_create_team(away_api_id, away_name, season)
        
        teams_created = 0
        teams_mapped = 0
        
        # Check if team was created or mapped
        existing_home = await self.league_repo.get_team_mapping(home_api_id)
        if not existing_home:
            teams_created += 1
        else:
            teams_mapped += 1
        
        existing_away = await self.league_repo.get_team_mapping(away_api_id)
        if not existing_away:
            teams_created += 1
        else:
            teams_mapped += 1
        
        # Create match
        await self.league_repo.create_match({
            "external_id": fid,
            "league_id": league_id,
            "league_name": league_name,
            "home_team": home_name,
            "away_team": away_name,
            "home_team_normalized": normalize_name(home_name),
            "away_team_normalized": normalize_name(away_name),
            "home_team_id": home_uuid,
            "away_team_id": away_uuid,
            "fecha": fecha_utc,
            "status": status,
            "home_goals": home_goals,
            "away_goals": away_goals
        })
        
        return {"imported": 1, "updated": 0, "teams_created": teams_created, "teams_mapped": teams_mapped}
    
    async def _get_or_create_team(self, external_id: str, name: str, season: int) -> UUID:
        """Obtener o crear team mapping.
        
        El mapping de equipos es INDEPENDIENTE de la season.
        Un equipo con external_id X siempre tendrá el mismo internal_team_id,
        sin importar en qué temporada se sincronizó primero.
        Esto evita errores de mapping cuando se importan múltiples temporadas.
        """
        from uuid import uuid4
        from src.name_normalizer import normalize_name
        
        existing = await self.league_repo.get_team_mapping(external_id)
        
        if existing:
            return existing["internal_team_id"]
        
        # Create new - NOTA: no guardamos season porque el equipo es el mismo
        # independientemente de la temporada (Real Madrid es Real Madrid en 2025 y 2026)
        team_id = uuid4()
        await self.league_repo.create_team_mapping({
            "internal_team_id": team_id,
            "external_id": external_id,
            "source": "api_football",
            "team_name": name,
            "team_name_normalized": normalize_name(name),
            "season": None  # Null = válido para todas las temporadas
        })
        
        return team_id