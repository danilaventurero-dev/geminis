"""
League Activation API - REST API para activación de ligas.

Endpoints:
- GET /api/leagues/available - Listar ligas disponibles
- GET /api/leagues/{id}/analyze - Analizar disponibilidad
- POST /api/leagues/{id}/activate - Activar liga
- GET /api/leagues/{id}/status - Ver estado en DB
"""

from datetime import date, timedelta
from typing import Optional, List
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

app = FastAPI(title="League Activation API", version="1.0.0")


# ============================================================================
# Request/Response Models
# ============================================================================

class AvailableLeagueResponse(BaseModel):
    external_id: int
    name: str
    country: str
    season: int
    league_type: str
    match_count: int
    exists_in_db: bool


class TeamMappingResponse(BaseModel):
    provider_name: str
    external_id: str
    has_canonical_team: bool
    canonical_team_id: Optional[str]


class LeagueAnalysisResponse(BaseModel):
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


class LeagueActivationResponse(BaseModel):
    success: bool
    league_id: Optional[str]
    name: str
    matches_imported: int
    matches_updated: int
    teams_created: int
    teams_mapped: int
    errors: List[str]


class LeagueStatusResponse(BaseModel):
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


# ============================================================================
# Infrastructure Adapters (implementations of ports)
# ============================================================================

class APIFootballLeaguePort:
    """Adapter para API-Football."""
    
    def __init__(self, api_client):
        self.api_client = api_client
    
    async def get_available_leagues(self, date_str: str) -> List[dict]:
        """Obtener ligas disponibles para una fecha."""
        resp = await self.api_client._make_request("GET", "/fixtures", params={"date": date_str})
        
        if not resp.success or not resp.data:
            return []
        
        fixtures = resp.data.get("response", [])
        
        leagues = {}
        for f in fixtures:
            lid = f["league"]["id"]
            if lid not in leagues:
                leagues[lid] = {
                    "external_id": lid,
                    "name": f["league"]["name"],
                    "country": f["league"]["country"],
                    "season": f["league"]["season"],
                    "league_type": f["league"].get("type", "?"),
                    "match_count": 0,
                }
            leagues[lid]["match_count"] += 1
        
        return list(leagues.values())
    
    async def get_leagues_by_country(self, country: str) -> List[dict]:
        """Obtener ligas por país."""
        resp = await self.api_client.get_leagues(country=country)
        
        if not resp.success or not resp.data:
            return []
        
        api_leagues = resp.data.get("response", [])
        
        # Deduplicar por external_id - mantener solo una instancia por liga
        seen_ids = set()
        unique_leagues = []
        
        for l in api_leagues:
            ext_id = l["league"]["id"]
            if ext_id not in seen_ids:
                seen_ids.add(ext_id)
                unique_leagues.append({
                    "external_id": ext_id,
                    "name": l["league"]["name"],
                    "country": l["league"]["country"],
                    "season": l["league"].get("season", {}),
                    "league_type": l["league"].get("type", "League"),
                })
        
        return unique_leagues
    
    async def get_league_info(self, external_id: int) -> Optional[dict]:
        """Obtener información de una liga."""
        resp = await self.api_client._make_request("GET", "/leagues", params={"id": str(external_id)})
        
        if not resp.success or not resp.data or not resp.data.get("response"):
            return None
        
        api_league = resp.data["response"][0]["league"]
        api_country = resp.data["response"][0]["country"]
        
        return {
            "name": api_league["name"],
            "country": api_country.get("name", "World"),
            "type": api_league.get("type", "League"),
            "season": api_league.get("season")
        }

    async def resolve_current_season(self, external_id: int) -> int:
        """Resolver la temporada actual o última disponible."""
        info = await self.get_league_info(external_id)
        if info and info.get("season"):
            return int(info["season"])
        
        # Fallback: Calcular temporada basada en fecha actual
        # Si es después de Julio, probablemente sea la temporada del año siguiente
        from datetime import datetime
        now = datetime.now()
        if now.month >= 7:
            return now.year + 1 if now.month < 12 else now.year
        return now.year

    
    async def get_fixtures(self, league_id: int, season: int) -> List[dict]:
        """Obtener partidos de una liga."""
        resp = await self.api_client.get_fixtures(league_id=league_id, season=season)
        
        if not resp.success or not resp.data:
            return []
        
        return resp.data.get("response", [])


class DatabaseLeagueRepository:
    """Adapter para la base de datos."""
    
    def __init__(self, db_manager):
        self.db = db_manager
    
    async def find_by_external_id(self, external_id: int, season: int) -> Optional[dict]:
        """Buscar liga por external_id."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("""
                SELECT id, name, country, league_type, competition_type, team_type, importance
                FROM leagues 
                WHERE external_id = :eid AND season = :season
            """), {"eid": external_id, "season": season})
            row = result.fetchone()
            
            if not row:
                return None
            
            return {
                "id": row[0],
                "name": row[1],
                "country": row[2],
                "league_type": row[3],
                "competition_type": row[4],
                "team_type": row[5],
                "importance": row[6],
            }
    
    async def create(self, league_data: dict) -> UUID:
        """Crear nueva liga."""
        from sqlalchemy import text
        from uuid import uuid4
        from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
        
        league_id = uuid4()
        ctx = CompetitiveContextClassifier.classify(
            league_data["external_id"],
            league_data.get("league_type", "League"),
            league_data["country"]
        )
        
        async with self.db._get_session() as session:
            await session.execute(text("""
                INSERT INTO leagues (id, external_id, name, country, season,
                    league_type, team_type, competition_type, importance)
                VALUES (:id, :eid, :name, :country, :season,
                    :lt, :tt, :ct, :imp)
            """), {
                "id": league_id,
                "eid": league_data["external_id"],
                "name": league_data["name"],
                "country": league_data["country"],
                "season": league_data["season"],
                "lt": league_data.get("league_type", "League"),
                "tt": ctx.team_type,
                "ct": ctx.competition_type,
                "imp": ctx.importance
            })
            await session.commit()
            
            # Create mapping
            await session.execute(text("""
                INSERT INTO league_external_mappings (internal_league_id, source, external_id)
                VALUES (:lid, 'api_football', :eid)
                ON CONFLICT DO NOTHING
            """), {"lid": league_id, "eid": league_data["external_id"]})
            await session.commit()
        
        return league_id
    
    async def get_teams_with_mapping(self, league_id: UUID) -> List[dict]:
        """Obtener equipos con estado de mapping."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("""
                SELECT DISTINCT
                    COALESCE(tem.team_name, m.home_team) as provider_name,
                    tem.external_id,
                    m.home_team_id as canonical_team_id
                FROM matches m
                LEFT JOIN team_external_mappings tem ON tem.internal_team_id = m.home_team_id AND tem.source = 'api_football'
                WHERE m.league_id = :league_id
                
                UNION
                
                SELECT DISTINCT
                    COALESCE(tem2.team_name, m.away_team) as provider_name,
                    tem2.external_id,
                    m.away_team_id as canonical_team_id
                FROM matches m
                LEFT JOIN team_external_mappings tem2 ON tem2.internal_team_id = m.away_team_id AND tem2.source = 'api_football'
                WHERE m.league_id = :league_id
            """), {"league_id": str(league_id)})
            
            return [
                {
                    "provider_name": row[0],
                    "external_id": row[1],
                    "canonical_team_id": row[2]
                }
                for row in result.fetchall()
            ]
    
    async def get_match_stats(self, league_id: UUID) -> dict:
        """Obtener estadísticas de partidos."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished,
                    COUNT(CASE WHEN status = 'NS' THEN 1 END) as not_started,
                    COUNT(CASE WHEN home_team_id IS NOT NULL AND away_team_id IS NOT NULL THEN 1 END) as complete
                FROM matches 
                WHERE league_id = :league_id
            """), {"league_id": str(league_id)})
            row = result.fetchone()
            
            return {
                "total": row[0] or 0,
                "finished": row[1] or 0,
                "not_started": row[2] or 0,
                "complete": row[3] or 0,
            }
    
    async def get_team_mapping(self, external_id: str) -> Optional[dict]:
        """Obtener mapping de equipo."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("""
                SELECT internal_team_id FROM team_external_mappings
                WHERE source = 'api_football' AND external_id = :eid
            """), {"eid": external_id})
            row = result.fetchone()
            
            if not row:
                return None
            
            return {"internal_team_id": row[0]}
    
    async def create_team_mapping(self, team_data: dict) -> UUID:
        """Crear mapping de equipo."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            await session.execute(text("""
                INSERT INTO team_external_mappings
                    (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                VALUES (:tid, :source, :eid, :name, :norm, :season)
            """), team_data)
            await session.commit()
        
        return team_data["internal_team_id"]
    
    async def get_match_by_external_id(self, external_id: int) -> Optional[dict]:
        """Buscar partido por external_id."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("""
                SELECT m.id FROM match_external_mappings mem
                JOIN matches m ON m.id = mem.internal_match_id
                WHERE mem.source = 'api_football' AND mem.external_id = :eid
            """), {"eid": external_id})
            row = result.fetchone()
            
            if not row:
                return None
            
            return {"id": row[0]}
    
    async def create_match(self, match_data: dict) -> UUID:
        """Crear partido."""
        from sqlalchemy import text
        from uuid import uuid4
        
        match_id = uuid4()
        
        async with self.db._get_session() as session:
            await session.execute(text("""
                INSERT INTO matches (
                    id, external_id, league_id, league_name,
                    home_team, away_team, home_team_normalized, away_team_normalized,
                    home_team_id, away_team_id,
                    fecha, status, home_goals, away_goals
                ) VALUES (
                    :id, :eid, :lid, :lname,
                    :home, :away, :hnorm, :anorm,
                    :htid, :atid,
                    :fecha, :status, :hg, :ag
                )
            """), {
                "id": match_id,
                "eid": match_data["external_id"],
                "lid": match_data["league_id"],
                "lname": match_data["league_name"],
                "home": match_data["home_team"],
                "away": match_data["away_team"],
                "hnorm": match_data["home_team_normalized"],
                "anorm": match_data["away_team_normalized"],
                "htid": match_data["home_team_id"],
                "atid": match_data["away_team_id"],
                "fecha": match_data["fecha"],
                "status": match_data["status"],
                "hg": match_data.get("home_goals"),
                "ag": match_data.get("away_goals"),
            })
            await session.commit()
            
            # Create mapping
            await session.execute(text("""
                INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                VALUES (:mid, 'api_football', :eid)
                ON CONFLICT (source, external_id) DO NOTHING
            """), {"mid": match_id, "eid": match_data["external_id"]})
            await session.commit()
        
        return match_id
    
    async def update_match(self, match_id: UUID, data: dict) -> None:
        """Actualizar partido."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            await session.execute(text("""
                UPDATE matches SET status = :status, home_goals = :hg, away_goals = :ag
                WHERE id = :mid
            """), {"status": data["status"], "hg": data["home_goals"], "ag": data["away_goals"], "mid": match_id})
            await session.commit()
    
    async def get_all_league_ids(self) -> set:
        """Obtener todos los IDs de ligas en DB."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("SELECT DISTINCT external_id FROM leagues"))
            return {row[0] for row in result.fetchall()}


# ============================================================================
# Use Case Integration
# ============================================================================

from src.application.league_activation.use_cases import (
    ListAvailableLeaguesUseCase,
    AnalyzeLeagueUseCase,
    ActivateLeagueUseCase,
    AvailableLeague,
    LeagueAnalysis,
    LeagueActivationResult,
    TeamMappingInfo,
)


class LeagueService:
    """Servicio que integra use cases con adapters."""
    
    def __init__(self, league_port: APIFootballLeaguePort, league_repo: DatabaseLeagueRepository, api_client=None):
        self.league_port = league_port
        self.list_use_case = ListAvailableLeaguesUseCase(league_port, league_repo)
        self.analyze_use_case = AnalyzeLeagueUseCase(league_port, league_repo)
        self.activate_use_case = ActivateLeagueUseCase(league_port, league_repo)
        self.league_repo = league_repo
        self.api_client = api_client
    
    async def get_synchronized_leagues(self) -> List[LeagueStatusResponse]:
        """Obtener solo ligas activated (is_active = true)."""
        from sqlalchemy import text
        
        try:
            async with self.league_repo.db._get_session() as session:
                # Solo ligas is_active = true
                result = await session.execute(text("""
                    SELECT 
                        l.id, l.external_id, l.name, l.country, l.season, 
                        COALESCE(l.league_type, 'League') as league_type,
                        COALESCE(l.competition_type, 'league') as competition_type,
                        COALESCE(l.team_type, 'club') as team_type,
                        COALESCE(l.importance, 'medium') as importance,
                        COALESCE(matches_cnt.total, 0) as total,
                        COALESCE(matches_cnt.finished, 0) as finished,
                        COALESCE(cl.is_active, false) as is_active
                    FROM leagues l
                    LEFT JOIN (
                        SELECT 
                            league_id,
                            COUNT(*) as total,
                            COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished
                        FROM matches 
                        GROUP BY league_id
                    ) matches_cnt ON matches_cnt.league_id = l.id
                    INNER JOIN canonical_leagues cl ON cl.id = l.id AND cl.is_active = true
                    ORDER BY l.season DESC, l.name ASC
                """))
                
                rows = result.fetchall()
                
                status_responses = []
                for row in rows:
                    is_active = bool(row[11]) if row[11] is not None else False
                    label = "Sincronizada" if is_active else "En DB"
                    
                    status_responses.append(LeagueStatusResponse(
                        league_id=str(row[0]),
                        external_id=row[1],
                        name=row[2],
                        country=row[3],
                        season=row[4],
                        league_type=row[5],
                        competition_type=row[6],
                        team_type=row[7],
                        importance=row[8],
                        total_matches=row[9] or 0,
                        finished_matches=row[10] or 0,
                        is_active=is_active,
                        status_label=label
                    ))
                return status_responses
        except Exception as e:
            # Log error and return empty list instead of crashing
            print(f"Error getting synchronized leagues: {e}")
            return []

    async def get_leagues_by_country(self, country: str) -> List[AvailableLeague]:
        """Listar ligas filtradas por país. Prioriza base de datos para evitar consumo de API."""
        # 1. Buscar ligas de este país que ya existan en la DB
        from sqlalchemy import text
        db_leagues = []
        seen_ids = set()
        async with self.league_repo.db._get_session() as session:
            result = await session.execute(text("""
                SELECT DISTINCT ON (external_id) external_id, name, country, season, league_type
                FROM leagues
                WHERE country = :country
                ORDER BY external_id, season DESC
            """), {"country": country})
            for row in result.fetchall():
                ext_id = row[0]
                if ext_id not in seen_ids:
                    seen_ids.add(ext_id)
                    db_leagues.append(AvailableLeague(
                        external_id=ext_id,
                        name=row[1],
                        country=row[2],
                        season=row[3] if row[3] and str(row[3]).isdigit() else 2026,
                        league_type=row[4],
                        match_count=0,
                        exists_in_db=True
                    ))

        # 2. Si hay ligas en DB, devolverlas (ya deduplicadas)
        if db_leagues:
            return db_leagues

        # 3. Fallback a API solo si la DB está vacía para ese país
        api_leagues = await self.league_port.get_leagues_by_country(country)
        db_ids = await self.league_repo.get_all_league_ids()
        
        return [
            AvailableLeague(
                external_id=l["external_id"],
                name=l["name"],
                country=l["country"],
                season=l["season"] if isinstance(l["season"], int) else 2026,
                league_type=l["league_type"],
                match_count=0,
                exists_in_db=l["external_id"] in db_ids
            )
            for l in api_leagues
        ]

    async def get_available_leagues(self, date_str: str = None) -> List[AvailableLeague]:
        """Listar ligas disponibles."""
        if not date_str:
            tomorrow = date.today() + timedelta(days=1)
            date_str = str(tomorrow)
        
        # Get from DB
        db_ids = await self.league_repo.get_all_league_ids()
        
        # Get from API
        api_leagues = await self._get_leagues_from_api(date_str)
        
        return [
            AvailableLeague(
                external_id=l["external_id"],
                name=l["name"],
                country=l["country"],
                season=l["season"],
                league_type=l["league_type"],
                match_count=l["match_count"],
                exists_in_db=l["external_id"] in db_ids
            )
            for l in api_leagues
        ]
    
    async def _get_leagues_from_api(self, date_str: str) -> List[dict]:
        """Helper to get leagues from API."""
        if self.api_client is None:
            return []
        
        resp = await self.api_client._make_request("GET", "/fixtures", params={"date": date_str})
        
        if not resp.success or not resp.data:
            return []
        
        fixtures = resp.data.get("response", [])
        
        leagues = {}
        for f in fixtures:
            lid = f["league"]["id"]
            if lid not in leagues:
                leagues[lid] = {
                    "external_id": lid,
                    "name": f["league"]["name"],
                    "country": f["league"]["country"],
                    "season": f["league"]["season"],
                    "league_type": f["league"].get("type", "League"),
                    "match_count": 0,
                }
            leagues[lid]["match_count"] += 1
        
        return list(leagues.values())
    
    async def analyze_league(self, external_id: int, season: int) -> LeagueAnalysis:
        """Analizar disponibilidad de pipeline."""
        # Implementation would use use_case.execute()
        # Simplified for now
        pass
    
    async def activate_league(self, external_id: int, season: int) -> LeagueActivationResult:
        """Activar una liga."""
        # Implementation would use use_case.execute()
        pass
    
    async def get_league_status(self, external_id: int) -> List[LeagueStatusResponse]:
        """Ver estado de liga en DB."""
        from sqlalchemy import text
        
        async with self.db._get_session() as session:
            result = await session.execute(text("""
                SELECT 
                    l.id, l.name, l.country, l.season, l.league_type,
                    l.competition_type, l.team_type, l.importance,
                    (SELECT COUNT(*) FROM matches WHERE league_id = l.id) as total,
                    (SELECT COUNT(*) FROM matches WHERE league_id = l.id AND status = 'FT') as finished
                FROM leagues l
                WHERE l.external_id = :eid
                ORDER BY l.season DESC
            """), {"eid": external_id})
            
            return [
                LeagueStatusResponse(
                    league_id=str(row[0]),
                    name=row[1],
                    country=row[2],
                    season=row[3],
                    league_type=row[4],
                    competition_type=row[5],
                    team_type=row[6],
                    importance=row[7],
                    total_matches=row[8],
                    finished_matches=row[9]
                )
                for row in result.fetchall()
            ]


# ============================================================================
# API Endpoints (placeholder - needs FastAPI app setup)
# ============================================================================

"""
from fastapi import FastAPI

app = FastAPI()

@app.get("/api/leagues/available")
async def get_available_leagues(date: str = None):
    # Initialize dependencies
    db = DatabaseManager(...)
    api = APIClient(...)
    
    port = APIFootballLeaguePort(api)
    repo = DatabaseLeagueRepository(db)
    
    service = LeagueService(port, repo)
    return await service.get_available_leagues(date)


@app.get("/api/leagues/{league_id}/analyze")
async def analyze_league(league_id: int, season: int = 2026):
    # ...


@app.post("/api/leagues/{league_id}/activate")
async def activate_league(league_id: int, season: int = 2026):
    # ...


@app.get("/api/leagues/{league_id}/status")
async def get_league_status(league_id: int):
    # ...
"""