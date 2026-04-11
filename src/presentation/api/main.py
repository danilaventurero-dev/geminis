"""
FastAPI Main - REST API para League Activation.

Ejecutar con:
    python -m uvicorn src.presentation.api.main:app --reload

O con host/port específico:
    python -m uvicorn src.presentation.api.main:app --host 0.0.0.0 --port 8000
"""

import os
from datetime import date, timedelta
from typing import Optional, List
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

load_dotenv()

app = FastAPI(
    title="League Activation API",
    description="API para activar y gestionar nuevas ligas en el sistema de picks",
    version="1.0.0"
)

# ============================================================================
# Dependencies (initialized on startup)
# ============================================================================

# These will be initialized on startup
api_client = None
db_manager = None
league_service = None


@app.on_event("startup")
async def startup():
    """Initialize dependencies."""
    global api_client, db_manager, league_service
    
    from src.config_models import DatabaseConfig, APIConfig
    from src.database_manager import DatabaseManager
    from src.api_client import APIClient
    from src.presentation.api.league_api import LeagueService, APIFootballLeaguePort, DatabaseLeagueRepository
    
    db_manager = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1,
        max_pool_size=5,
    ))
    await db_manager.initialize()
    
    api_client = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))
    
    league_port = APIFootballLeaguePort(api_client)
    league_repo = DatabaseLeagueRepository(db_manager)
    league_service = LeagueService(league_port, league_repo, api_client)


@app.on_event("shutdown")
async def shutdown():
    """Cleanup dependencies."""
    global api_client, db_manager
    if api_client:
        await api_client.close()
    if db_manager:
        await db_manager.close()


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
    external_id: Optional[str] = None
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
    season: Optional[int] = None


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
    external_id: Optional[int] = None
    name: str
    country: str
    season: int
    league_type: Optional[str] = None
    competition_type: Optional[str] = None
    team_type: Optional[str] = None
    importance: Optional[str] = None
    total_matches: int
    finished_matches: int
    sincronizada: bool = False


class LeagueCalendarResponse(BaseModel):
    league_id: str
    league_name: str
    season: int
    sincronizada: bool
    active_jornada: Optional[int] = None
    jornadas: list


class MatchDayMatchResponse(BaseModel):
    match_id: str
    league_id: str
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: str
    status: str
    round: Optional[int] = None
    home_goals: Optional[int] = None
    away_goals: Optional[int] = None
    home_team_id: Optional[str] = None
    away_team_id: Optional[str] = None


class MatchDayLeagueResponse(BaseModel):
    league_id: str
    league_name: str
    country: str
    season: int
    matches: List[MatchDayMatchResponse]


class MatchDayResponse(BaseModel):
    target_date: str
    timezone: str
    total_matches: int
    leagues: List[MatchDayLeagueResponse]


# ============================================================================
# API Endpoints
# ============================================================================

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "League Activation API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/api/leagues/available", response_model=List[AvailableLeagueResponse])
async def get_available_leagues(
    date_param: Optional[str] = Query(None, description="Date in YYYY-MM-DD format (default: tomorrow)")
):
    """
    Listar ligas disponibles en API-Football.
    
    Por defecto muestra las ligas disponibles para mañana.
    """
    if not date_param:
        tomorrow = date.today() + timedelta(days=1)
        date_param = str(tomorrow)
    
    if league_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    leagues = await league_service.get_available_leagues(date_param)
    
    return [
        AvailableLeagueResponse(
            external_id=l.external_id,
            name=l.name,
            country=l.country,
            season=l.season,
            league_type=l.league_type,
            match_count=l.match_count,
            exists_in_db=l.exists_in_db
        )
        for l in leagues
    ]


@app.get("/api/leagues/by-country", response_model=List[AvailableLeagueResponse])
async def get_leagues_by_country(
    country: str = Query(..., description="Country name")
):
    """Listar ligas filtradas por país."""
    if league_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    # This would need implementation in the service
    raise HTTPException(status_code=501, detail="Not implemented yet")


@app.get("/api/leagues/{league_id}/analyze", response_model=LeagueAnalysisResponse)
async def analyze_league(
    league_id: str,
    season: int = Query(2026, description="Season year")
):
    """
    Analizar si una liga está lista para generar picks.
    
    Verifica:
    - Equipos con mapping (por external_id)
    - Partidos con team IDs completos
    - Cantidad de partidos históricos
    """
    if league_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    from sqlalchemy import text
    
    try:
        # Check if league exists - support both UUID and external_id
        async with db_manager._get_session() as session:
            is_uuid = '-' in str(league_id)
            
            if is_uuid:
                result = await session.execute(text("""
                    SELECT id, external_id, name, country
                    FROM leagues 
                    WHERE id = :eid AND season = :season
                """), {"eid": league_id, "season": season})
            else:
                result = await session.execute(text("""
                    SELECT id, external_id, name, country
                    FROM leagues 
                    WHERE external_id = :eid AND season = :season
                """), {"eid": int(league_id), "season": season})
            
            row = result.fetchone()
            
            if not row:
                return LeagueAnalysisResponse(
                    league_id=str(league_id),
                    external_id=str(league_id) if not is_uuid else None,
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
                    missing_data=[f"Liga {league_id} temporada {season} no existe en DB"],
                    recommendations=["Usa POST /api/leagues/{id}/activate para importar la liga"]
                )
            
            league_uuid, league_external_id, league_name, country = row
            
            # Get teams
            result = await session.execute(text("""
                SELECT DISTINCT
                    COALESCE(tem.team_name, m.home_team) as provider_name,
                    tem.external_id,
                    m.home_team_id IS NOT NULL as has_canonical
                FROM matches m
                LEFT JOIN team_external_mappings tem ON tem.internal_team_id = m.home_team_id AND tem.source = 'api_football'
                WHERE m.league_id = :league_id
                
                UNION
                
                SELECT DISTINCT
                    COALESCE(tem2.team_name, m.away_team) as provider_name,
                    tem2.external_id,
                    m.away_team_id IS NOT NULL as has_canonical
                FROM matches m
                LEFT JOIN team_external_mappings tem2 ON tem2.internal_team_id = m.away_team_id AND tem2.source = 'api_football'
                WHERE m.league_id = :league_id
            """), {"league_id": str(league_uuid)})
            
            teams_rows = result.fetchall()
            
            teams_with = 0
            teams_without = []
            
            for t_row in teams_rows:
                if t_row[2]:  # has_canonical
                    teams_with += 1
                else:
                    teams_without.append(TeamMappingResponse(
                        provider_name=t_row[0] or "Unknown",
                        external_id=t_row[1] or "",
                        has_canonical_team=False,
                        canonical_team_id=None
                    ))
            
            # Get match stats
            result = await session.execute(text("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished,
                    COUNT(CASE WHEN status = 'NS' THEN 1 END) as not_started,
                    COUNT(CASE WHEN home_team_id IS NOT NULL AND away_team_id IS NOT NULL THEN 1 END) as complete
                FROM matches 
                WHERE league_id = :league_id
            """), {"league_id": str(league_uuid)})
            
            m_row = result.fetchone()
            total = m_row[0] or 0
            finished = m_row[1] or 0
            not_started = m_row[2] or 0
            complete = m_row[3] or 0
            
            # Determine readiness
            is_ready = len(teams_without) == 0 and finished >= 10
            missing = []
            recommendations = []
            
            if finished < 10:
                missing.append(f"Solo {finished} partidos FT (mínimo 10)")
                recommendations.append("Sincronizar más partidos históricos")
            
            if len(teams_without) > 0:
                missing.append(f"{len(teams_without)} equipos sin mapping")
                recommendations.append("Los mappings se crearán automáticamente al importar")
            
            return LeagueAnalysisResponse(
                league_id=str(league_uuid),
                external_id=str(league_external_id) if league_external_id is not None else (str(league_id) if not is_uuid else None),
                name=league_name,
                country=country,
                season=season,
                total_teams=len(set([t[0] for t in teams_rows])),
                teams_with_mapping=teams_with,
                teams_without_mapping=teams_without[:20],
                total_matches=total,
                finished_matches=finished,
                not_started_matches=not_started,
                matches_with_complete_teams=complete,
                is_ready_for_picks=is_ready,
                readiness_level="READY" if is_ready else "PARTIAL",
                missing_data=missing,
                recommendations=recommendations
            )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/leagues/{league_id}/activate", response_model=LeagueActivationResponse)
async def activate_league(
    league_id: int,
    request: LeagueActivationRequest = LeagueActivationRequest()
):
    """
    Activar/importar una nueva liga.
    
    Obtiene la info de API-Football, crea la liga en DB,
    e importa todos los partidos con sus team mappings.
    """
    if api_client is None or db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        # Step 1: Get league info from API and resolve season
        resp = await api_client._make_request("GET", "/leagues", params={"id": str(league_id)})
        
        if not resp.success or not resp.data or not resp.data.get("response"):
            return LeagueActivationResponse(
                success=False,
                league_id=None,
                name="",
                matches_imported=0,
                matches_updated=0,
                teams_created=0,
                teams_mapped=0,
                errors=[f"Liga {league_id} no encontrada en API-Football"]
            )
        
        api_league = resp.data["response"][0]["league"]
        api_country = resp.data["response"][0]["country"]
        league_name = api_league["name"]
        league_type = api_league.get("type", "Cup")
        country = api_country.get("name", "World")
        seasons = resp.data["response"][0].get("seasons", [])

        provider_current_season = None
        if seasons:
            current_season = next((s for s in seasons if s.get("current")), None)
            if current_season:
                provider_current_season = current_season.get("year")
            else:
                latest_season = max(seasons, key=lambda s: s.get("year", 0), default=None)
                provider_current_season = latest_season.get("year") if latest_season else None

        season = request.season or provider_current_season
        if season is None:
            return LeagueActivationResponse(
                success=False,
                league_id=None,
                name=league_name,
                matches_imported=0,
                matches_updated=0,
                teams_created=0,
                teams_mapped=0,
                errors=[f"No se pudo resolver la temporada actual para la liga {league_id}"]
            )
        
        # Step 2: Get or create league in DB
        from sqlalchemy import text
        from uuid import uuid4
        from src.name_normalizer import normalize_name
        from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
        
        ctx = CompetitiveContextClassifier.classify(league_id, league_type, country)
        
        async with db_manager._get_session() as session:
            # Check if exists
            result = await session.execute(text("""
                SELECT id FROM leagues WHERE external_id = :eid AND season = :season
            """), {"eid": league_id, "season": season})
            row = result.fetchone()
            
            if row:
                league_uuid = row[0]
            else:
                # Create league
                league_uuid = uuid4()
                await session.execute(text("""
                    INSERT INTO leagues (id, external_id, name, country, season,
                        league_type, team_type, competition_type, importance)
                    VALUES (:id, :eid, :name, :country, :season,
                        :lt, :tt, :ct, :imp)
                """), {
                    "id": league_uuid, "eid": league_id, "name": league_name,
                    "country": country, "season": season, "lt": league_type,
                    "tt": ctx.team_type, "ct": ctx.competition_type, "imp": ctx.importance
                })
                await session.commit()
                
                # Create mapping
                await session.execute(text("""
                    INSERT INTO league_external_mappings (internal_league_id, source, external_id)
                    VALUES (:lid, 'api_football', :eid)
                    ON CONFLICT DO NOTHING
                """), {"lid": league_uuid, "eid": league_id})
                await session.commit()
        
        # Step 3: Get fixtures
        resp = await api_client.get_fixtures(league_id=league_id, season=season)

        if (not resp.success or not resp.data or not resp.data.get("response")) and provider_current_season and provider_current_season != season:
            season = provider_current_season
            resp = await api_client.get_fixtures(league_id=league_id, season=season)
        
        if not resp.success or not resp.data:
            return LeagueActivationResponse(
                success=False,
                league_id=str(league_uuid),
                name=league_name,
                matches_imported=0,
                matches_updated=0,
                teams_created=0,
                teams_mapped=0,
                errors=[f"Error obteniendo fixtures para temporada {season}: {resp.error}"]
            )
        
        fixtures = resp.data.get("response", [])
        
        # Step 4: Import fixtures
        matches_imported = 0
        matches_updated = 0
        teams_created = 0
        teams_mapped = 0
        
        for fixture in fixtures:
            fid = fixture["fixture"]["id"]
            round_raw = fixture.get("league", {}).get("round")
            round_num = None
            if round_raw:
                import re
                m = re.search(r"(\d+)", str(round_raw))
                if m:
                    round_num = int(m.group(1))
            home_name = fixture["teams"]["home"]["name"]
            away_name = fixture["teams"]["away"]["name"]
            home_api_id = str(fixture["teams"]["home"]["id"])
            away_api_id = str(fixture["teams"]["away"]["id"])
            status = fixture["fixture"]["status"]["short"]
            home_goals = fixture["goals"]["home"]
            away_goals = fixture["goals"]["away"]
            from datetime import datetime
            fecha_utc = datetime.fromisoformat(fixture["fixture"]["date"].replace("Z", "+00:00"))
            
            async with db_manager._get_session() as session:
                # Check if match exists
                result = await session.execute(text("""
                    SELECT m.id FROM match_external_mappings mem
                    JOIN matches m ON m.id = mem.internal_match_id
                    WHERE mem.source = 'api_football' AND mem.external_id = :fid
                """), {"fid": fid})
                existing = result.fetchone()
                
                if existing:
                    await session.execute(text("""
                        UPDATE matches SET 
                            status = :s,
                            home_goals = :hg,
                            away_goals = :ag,
                            round = :round_num
                        WHERE id = :mid
                    """), {"s": status, "hg": home_goals, "ag": away_goals, "round_num": round_num, "mid": existing[0]})
                    await session.commit()
                    matches_updated += 1
                    continue
                
                # Get or create home team
                result = await session.execute(text("""
                    SELECT internal_team_id FROM team_external_mappings
                    WHERE source = 'api_football' AND external_id = :eid
                """), {"eid": home_api_id})
                row = result.fetchone()
                
                if row:
                    home_uuid = row[0]
                    teams_mapped += 1
                else:
                    home_uuid = uuid4()
                    await session.execute(text("""
                        INSERT INTO team_external_mappings
                            (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                        VALUES (:tid, 'api_football', :eid, :tname, :tnorm, :season)
                    """), {"tid": home_uuid, "eid": home_api_id, "tname": home_name, 
                          "tnorm": normalize_name(home_name), "season": season})
                    await session.commit()
                    teams_created += 1
                
                # Get or create away team
                result = await session.execute(text("""
                    SELECT internal_team_id FROM team_external_mappings
                    WHERE source = 'api_football' AND external_id = :eid
                """), {"eid": away_api_id})
                row = result.fetchone()
                
                if row:
                    away_uuid = row[0]
                    if teams_created == 0:  # Only count if not newly created
                        teams_mapped += 1
                else:
                    away_uuid = uuid4()
                    await session.execute(text("""
                        INSERT INTO team_external_mappings
                            (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                        VALUES (:tid, 'api_football', :eid, :tname, :tnorm, :season)
                    """), {"tid": away_uuid, "eid": away_api_id, "tname": away_name,
                          "tnorm": normalize_name(away_name), "season": season})
                    await session.commit()
                    teams_created += 1
                
                # Create match
                match_uuid = uuid4()
                await session.execute(text("""
                    INSERT INTO matches (
                        id, external_id, league_id, league_name,
                        home_team, away_team, home_team_normalized, away_team_normalized,
                        home_team_id, away_team_id,
                        fecha, status, home_goals, away_goals, round
                    ) VALUES (
                        :id, :eid, :lid, :lname,
                        :home, :away, :hnorm, :anorm,
                        :htid, :atid,
                        :fecha, :status, :hg, :ag, :round_num
                    )
                """), {
                    "id": match_uuid, "eid": fid, "lid": league_uuid, "lname": league_name,
                    "home": home_name, "away": away_name,
                    "hnorm": normalize_name(home_name), "anorm": normalize_name(away_name),
                    "htid": home_uuid, "atid": away_uuid,
                    "fecha": fecha_utc, "status": status, "round_num": round_num,
                    "hg": home_goals, "ag": away_goals
                })
                await session.commit()
                
                # Create match mapping
                await session.execute(text("""
                    INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                    VALUES (:mid, 'api_football', :fid)
                    ON CONFLICT (source, external_id) DO NOTHING
                """), {"mid": match_uuid, "fid": fid})
                await session.commit()
                
                matches_imported += 1
        
        if matches_imported == 0 and matches_updated == 0:
            return LeagueActivationResponse(
                success=False,
                league_id=str(league_uuid),
                name=league_name,
                matches_imported=0,
                matches_updated=0,
                teams_created=teams_created,
                teams_mapped=teams_mapped,
                errors=[f"No fixtures available for league {league_id} season {season}"]
            )

        return LeagueActivationResponse(
            success=True,
            league_id=str(league_uuid),
            name=league_name,
            matches_imported=matches_imported,
            matches_updated=matches_updated,
            teams_created=teams_created,
            teams_mapped=teams_mapped,
            errors=[]
        )
    
    except Exception as e:
        return LeagueActivationResponse(
            success=False,
            league_id=None,
            name="",
            matches_imported=0,
            matches_updated=0,
            teams_created=0,
            teams_mapped=0,
            errors=[str(e)]
        )


@app.get("/api/leagues/all/status", response_model=List[LeagueStatusResponse])
async def get_all_leagues_status():
    """Ver estado de todas las ligas en la base de datos."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    from sqlalchemy import text
    
    try:
        async with db_manager._get_session() as session:
            result = await session.execute(text("""
                SELECT 
                    l.id, l.external_id, l.name, l.country, l.season, l.league_type,
                    l.competition_type, l.team_type, l.importance,
                    (SELECT COUNT(*) FROM matches WHERE league_id = l.id) as total,
                    (SELECT COUNT(*) FROM matches WHERE league_id = l.id AND status = 'FT') as finished,
                    EXISTS(
                        SELECT 1 FROM matches m WHERE m.league_id = l.id AND m.round IS NOT NULL
                    ) as has_rounds
                FROM leagues l
                ORDER BY l.season DESC, l.name ASC
            """))
            
            rows = result.fetchall()
            
            if not rows:
                return []
            
            return [
                LeagueStatusResponse(
                    league_id=str(row[0]),
                    external_id=row[1],
                    name=row[2],
                    country=row[3],
                    season=row[4],
                    league_type=row[5],
                    competition_type=row[6],
                    team_type=row[7],
                    importance=row[8],
                    total_matches=row[9],
                    finished_matches=row[10],
                    sincronizada=bool(row[11])
                )
                for row in rows
            ]
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/leagues/{league_id}/status", response_model=List[LeagueStatusResponse])
async def get_league_status(league_id: int):
    """Ver estado de una liga en la base de datos."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    from sqlalchemy import text
    
    try:
        async with db_manager._get_session() as session:
            result = await session.execute(text("""
                SELECT 
                    l.id, l.name, l.country, l.season, l.league_type,
                    l.competition_type, l.team_type, l.importance,
                    (SELECT COUNT(*) FROM matches WHERE league_id = l.id) as total,
                    (SELECT COUNT(*) FROM matches WHERE league_id = l.id AND status = 'FT') as finished
                FROM leagues l
                WHERE l.external_id = :eid
                ORDER BY l.season DESC
            """), {"eid": league_id})
            
            rows = result.fetchall()
            
            if not rows:
                raise HTTPException(status_code=404, detail=f"No hay ligas con ID {league_id}")
            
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
                for row in rows
            ]
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/leagues/{league_id}/calendar", response_model=dict)
async def get_league_calendar(league_id: str, season: int = 2026):
    """Obtener calendario de partidos de una liga agrupados por jornada."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    from sqlalchemy import text
    
    try:
        async with db_manager._get_session() as session:
            # Determine if league_id is UUID or numeric
            is_uuid = '-' in league_id
            
            if is_uuid:
                # Search by internal UUID
                result = await session.execute(text("""
                    SELECT id, name FROM leagues 
                    WHERE id = :eid AND season = :season
                """), {"eid": league_id, "season": season})
            else:
                # Search by external_id (numeric)
                result = await session.execute(text("""
                    SELECT id, name FROM leagues 
                    WHERE external_id = :eid AND season = :season
                """), {"eid": int(league_id), "season": season})
            
            row = result.fetchone()
            
            if not row:
                raise HTTPException(status_code=404, detail=f"Liga {league_id} temporada {season} no encontrada")
            
            league_uuid, league_name = row
            
            # Get all matches
            result = await session.execute(text("""
                SELECT 
                    m.id, m.round, m.fecha, m.home_team, m.away_team,
                    m.home_goals, m.away_goals, m.status,
                    m.home_team_id, m.away_team_id
                FROM matches m
                WHERE m.league_id = :league_id
                ORDER BY m.round ASC, m.fecha ASC
            """), {"league_id": str(league_uuid)})
            
            matches = result.fetchall()
            
            # Group by jornada - ONLY use round field from DB (no fallback)
            jornadas = {}
            has_round_data = False
            
            for m in matches:
                jornada = m[1]  # round field from DB

                # Only use valid positive rounds. Zero/null means the
                # match is not usable for a jornada view.
                if jornada is None:
                    continue

                try:
                    jornada = int(jornada)
                except:
                    continue

                if jornada <= 0:
                    continue

                has_round_data = True

                if jornada not in jornadas:
                    jornadas[jornada] = []
                
                match_data = {
                    "id": str(m[0]),
                    "jornada": jornada,
                    "fecha": str(m[2]) if m[2] else None,
                    "home_team": m[3],
                    "away_team": m[4],
                    "home_goals": m[5],
                    "away_goals": m[6],
                    "status": m[7],
                    "home_team_id": str(m[8]) if m[8] else None,
                    "away_team_id": str(m[9]) if m[9] else None,
                }
                jornadas[jornada].append(match_data)
            
            active_jornada = None
            if jornadas:
                ordered = sorted(jornadas.items())
                for j, matches in ordered:
                    if any(m.get("status") in {"1H", "HT", "2H", "ET", "P", "LIVE", "INT", "BT", "PEN", "NS"} for m in matches):
                        active_jornada = j
                        break
                if active_jornada is None:
                    active_jornada = ordered[-1][0]

            return {
                "league_id": league_id,
                "league_name": league_name,
                "season": season,
                "sincronizada": has_round_data,
                "active_jornada": active_jornada,
                "jornadas": [
                    {
                        "jornada": j,
                        "partidos": matches
                    }
                    for j, matches in sorted(jornadas.items())
                ]
            }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/matches/day", response_model=MatchDayResponse)
async def get_match_day(day: Optional[date] = Query(None, alias="date", description="Date in YYYY-MM-DD format (default: today in Chile)")):
    """Obtener partidos del día agrupados por liga sincronizada."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    from sqlalchemy import text
    from src.application.match_day.use_cases import (
        GetMatchDayUseCase,
        MatchDayMatch,
        MatchDayRepositoryPort,
    )
    from src.timezone_utils import get_chile_day_range_utc, get_chile_today

    class DatabaseMatchDayRepository(MatchDayRepositoryPort):
        def __init__(self, manager):
            self.db = manager

        async def get_matches_for_date(self, target_date):
            utc_start, utc_end = get_chile_day_range_utc(target_date)

            async with self.db._get_session() as session:
                result = await session.execute(text("""
                    SELECT
                        m.id,
                        m.league_id,
                        l.name,
                        l.country,
                        l.season,
                        m.home_team,
                        m.away_team,
                        m.fecha,
                        m.status,
                        m.round,
                        m.home_goals,
                        m.away_goals,
                        m.home_team_id,
                        m.away_team_id
                    FROM matches m
                    JOIN leagues l ON l.id = m.league_id
                    WHERE m.fecha >= :utc_start
                      AND m.fecha <= :utc_end
                      AND EXISTS (
                          SELECT 1
                          FROM matches ms
                          WHERE ms.league_id = l.id
                            AND ms.round IS NOT NULL
                            AND ms.round > 0
                      )
                    ORDER BY m.fecha ASC, l.name ASC
                """), {"utc_start": utc_start, "utc_end": utc_end})

                rows = result.fetchall()
                matches = []
                for row in rows:
                    matches.append(MatchDayMatch(
                        match_id=row[0],
                        league_id=row[1],
                        league_name=row[2],
                        country=row[3],
                        season=row[4],
                        home_team=row[5],
                        away_team=row[6],
                        kickoff_time=row[7],
                        status=row[8],
                        round=row[9],
                        home_goals=row[10],
                        away_goals=row[11],
                        home_team_id=row[12],
                        away_team_id=row[13],
                    ))
                return matches

    target_date = day or get_chile_today()

    use_case = GetMatchDayUseCase(DatabaseMatchDayRepository(db_manager))
    schedule = await use_case.execute(target_date)

    return MatchDayResponse(
        target_date=schedule.target_date.isoformat(),
        timezone=schedule.timezone,
        total_matches=schedule.total_matches,
        leagues=[
            MatchDayLeagueResponse(
                league_id=str(group.league_id),
                league_name=group.league_name,
                country=group.country,
                season=group.season,
                matches=[
                    MatchDayMatchResponse(
                        match_id=str(match.match_id),
                        league_id=str(match.league_id),
                        league_name=match.league_name,
                        country=match.country,
                        season=match.season,
                        home_team=match.home_team,
                        away_team=match.away_team,
                        kickoff_time=match.kickoff_time.isoformat(),
                        status=match.status,
                        round=match.round,
                        home_goals=match.home_goals,
                        away_goals=match.away_goals,
                        home_team_id=str(match.home_team_id) if match.home_team_id else None,
                        away_team_id=str(match.away_team_id) if match.away_team_id else None,
                    )
                    for match in group.matches
                ],
            )
            for group in schedule.leagues
        ],
    )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
