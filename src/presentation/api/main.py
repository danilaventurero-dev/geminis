"""
FastAPI Main - REST API para League Activation.

Ejecutar con:
    python -m uvicorn src.presentation.api.main:app --reload

O con host/port específico:
    python -m uvicorn src.presentation.api.main:app --host 0.0.0.0 --port 8000
"""

import asyncio
import json
import os
from datetime import date, timedelta
from typing import Optional, List
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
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
prediction_job_manager = None
prediction_job_runner = None
activation_job_manager = None
daily_scheduler = None


@app.on_event("startup")
async def startup():
    """Initialize dependencies."""
    global api_client, db_manager, league_service, prediction_job_manager, prediction_job_runner, activation_job_manager, daily_scheduler
    
    from src.config_models import DatabaseConfig, APIConfig
    from src.database_manager import DatabaseManager
    from src.api_client import APIClient
    from src.presentation.api.league_api import LeagueService, APIFootballLeaguePort, DatabaseLeagueRepository
    from src.application.activation.jobs import ActivationJobManager
    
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
        api_key=os.getenv("API_FOOTBALL_KEY") or os.getenv("API_KEY") or "MISSING_KEY",
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))
    
    league_port = APIFootballLeaguePort(api_client)
    league_repo = DatabaseLeagueRepository(db_manager)
    league_service = LeagueService(league_port, league_repo, api_client)
    from src.application.prediction.jobs import PredictionJobManager
    from src.application.prediction.job_runner import PredictionJobRunner
    from src.application.activation.jobs import ActivationJobManager

    prediction_job_manager = PredictionJobManager()
    prediction_job_runner = PredictionJobRunner(db_manager, api_client, prediction_job_manager)
    activation_job_manager = ActivationJobManager()

    # Daily picks scheduler
    from src.application.scheduler.daily_picks_scheduler import DailyPicksScheduler
    if os.getenv("DAILY_PICKS_ENABLED", "true").lower() == "true":
        daily_scheduler = DailyPicksScheduler(
            prediction_job_runner=prediction_job_runner,
            prediction_job_manager=prediction_job_manager,
            hour=int(os.getenv("DAILY_PICKS_HOUR", "8")),
            minute=int(os.getenv("DAILY_PICKS_MINUTE", "0")),
            timeout=int(os.getenv("DAILY_PICKS_TIMEOUT", "1800")),
        )
        daily_scheduler.start()


@app.on_event("shutdown")
async def shutdown():
    """Cleanup dependencies."""
    global api_client, db_manager, daily_scheduler
    if daily_scheduler:
        daily_scheduler.stop()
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
    is_active: bool = False
    status_label: str = "Unknown"


class LeagueCalendarResponse(BaseModel):
    league_id: str
    league_name: str
    season: int
    sincronizada: bool
    active_jornada: Optional[int] = None
    jornadas: list


class MatchDayPickResponse(BaseModel):
    """Pick existente para un partido."""
    goal_line: float
    bet_type: str
    opening_odds: Optional[float] = None
    model_probability: Optional[float] = None
    edge: Optional[float] = None
    result: Optional[str] = None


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
    existing_picks: Optional[List[MatchDayPickResponse]] = None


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


class PredictionLineResponse(BaseModel):
    goal_line: float
    bookmaker: str
    over_odds: float
    under_odds: float
    fair_prob_over: float
    fair_prob_under: float
    model_prob_over: float
    model_prob_under: float
    value_bet_type: Optional[str] = None
    value_edge: Optional[float] = None
    stake: Optional[float] = None
    model_prob_over_raw: Optional[float] = None
    model_prob_under_raw: Optional[float] = None
    calibration_method: Optional[str] = None


class PredictionMatchResponse(BaseModel):
    match_id: str
    match_external_id: int
    league_id: str
    league_external_id: int
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: str
    lines: List[PredictionLineResponse]
    warnings: List[str]
    errors: List[str]


class PredictionBatchResponse(BaseModel):
    target_date: str
    total_matches: int
    matches_processed: int
    predictions_generated: int
    value_bets_identified: int
    warnings: List[str]
    errors: List[str]
    matches: List[PredictionMatchResponse]


class PredictionJobAcceptedResponse(BaseModel):
    job_id: str
    status: str
    target_date: str
    match_id: Optional[str] = None


class PredictionJobMatchResponse(BaseModel):
    match_id: str
    match_external_id: int
    league_id: str
    league_external_id: int
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: str
    status: str
    lines: List[PredictionLineResponse]
    best_line: Optional[PredictionLineResponse] = None
    warnings: List[str]
    errors: List[str]


class PredictionJobResponse(BaseModel):
    job_id: str
    job_type: str
    status: str
    target_date: str
    match_id: Optional[str] = None
    matches_total: int
    matches_processed: int
    predictions_generated: int
    value_bets_identified: int
    warnings: List[str]
    errors: List[str]
    matches: List[PredictionJobMatchResponse]


def _row_to_predictable_match(row):
    from src.application.prediction.use_cases import PredictableMatch
    return PredictableMatch(
        match_id=row[0],
        match_external_id=row[1],
        league_id=row[2],
        league_external_id=row[3],
        league_name=row[4],
        country=row[5],
        season=row[6],
        home_team=row[7],
        away_team=row[8],
        kickoff_time=row[9],
        status=row[10],
        home_team_id=row[11],
        away_team_id=row[12],
    )


def _job_snapshot_to_response(snapshot: dict) -> PredictionJobResponse:
    return PredictionJobResponse(
        job_id=snapshot["job_id"],
        job_type=snapshot["job_type"],
        status=snapshot["status"],
        target_date=snapshot["target_date"],
        match_id=snapshot.get("match_id"),
        matches_total=snapshot.get("matches_total", 0),
        matches_processed=snapshot.get("matches_processed", 0),
        predictions_generated=snapshot.get("predictions_generated", 0),
        value_bets_identified=snapshot.get("value_bets_identified", 0),
        warnings=snapshot.get("warnings", []),
        errors=snapshot.get("errors", []),
        matches=[
            PredictionJobMatchResponse(
                match_id=match["match_id"],
                match_external_id=match["match_external_id"],
                league_id=match["league_id"],
                league_external_id=match["league_external_id"],
                league_name=match["league_name"],
                country=match["country"],
                season=match["season"],
                home_team=match["home_team"],
                away_team=match["away_team"],
                kickoff_time=match["kickoff_time"],
                status=match["status"],
                lines=[PredictionLineResponse(**line) for line in match.get("lines", [])],
                best_line=PredictionLineResponse(**match["best_line"]) if match.get("best_line") else None,
                warnings=match.get("warnings", []),
                errors=match.get("errors", []),
            )
            for match in snapshot.get("matches", [])
        ],
    )


def _format_sse(event_type: str, payload: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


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


@app.get("/api/leagues/synchronized", response_model=List[LeagueStatusResponse])
async def get_synchronized_leagues():
    """Obtener todas las ligas ya sincronizadas en el sistema (DB only)."""
    if league_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    return await league_service.get_synchronized_leagues()

@app.get("/api/leagues/debug")
async def debug_leagues():
    """Debug: verify leagues in DB."""
    if league_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    from sqlalchemy import text
    async with league_service.league_repo.db._get_session() as session:
        result = await session.execute(text("SELECT id, external_id, name, country, season FROM leagues LIMIT 5"))
        rows = result.fetchall()
        return [{"id": r[0], "external_id": r[1], "name": r[2], "country": r[3], "season": r[4]} for r in rows]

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


@app.get("/api/leagues/by-country")
async def get_leagues_by_country(
    country: str = Query(..., description="Country name")
):
    """Listar ligas filtradas por país."""
    if league_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    leagues = await league_service.get_leagues_by_country(country)
    
    return [
        {
            "external_id": l.external_id,
            "name": l.name,
            "country": l.country,
            "season": int(l.season) if l.season and str(l.season).isdigit() else 2026,
            "league_type": l.league_type,
            "match_count": l.match_count,
            "exists_in_db": l.exists_in_db
        }
        for l in leagues
    ]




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


@app.post("/api/leagues/{league_id}/activate")
async def activate_league(
    league_id: int,
    request: LeagueActivationRequest = LeagueActivationRequest()
):
    """
    Activar/importar una nuevaliga.
    
    Retorna inmediatamente un job_id. El progreso se puede seguir via SSE.
    """
    if api_client is None or db_manager is None or activation_job_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        # Verificar que la liga existe
        resp = await api_client._make_request("GET", "/leagues", params={"id": str(league_id)})
        
        if not resp.success or not resp.data or not resp.data.get("response"):
            raise HTTPException(status_code=404, detail=f"Liga {league_id} no encontrada")
        
        api_league = resp.data["response"][0]["league"]
        league_name = api_league["name"]
        
        # Crear job y retornar inmediatamente
        job_id = await activation_job_manager.create_job(league_id, league_name)
        
        # Iniciar ejecución en background
        task = asyncio.create_task(
            _run_activation_job(job_id, league_id, request.season, api_client, db_manager, activation_job_manager)
        )
        await activation_job_manager.attach_task(job_id, task)
        
        return {"job_id": job_id, "league_id": league_id, "league_name": league_name}
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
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
            fecha_utc = datetime.fromisoformat(fixture["fixture"]["date"].replace("Z", "+00:00")).replace(tzinfo=None)
            
            async with db_manager._get_session() as session:
                # Check if match exists
                result = await session.execute(text("""
                    SELECT m.id FROM match_external_mappings mem
                    JOIN matches m ON m.id = mem.internal_match_id
                    WHERE mem.source = 'api_football' AND mem.external_id = :fid
                """), {"fid": fid})
                existing = result.fetchone()
                
                # Skip xG fetching during activation - too slow (rate limited)
                # xG will be fetched on-demand when generating predictions
                # Using goals as proxy for quick activation
                home_xg = home_goals
                away_xg = away_goals
                
                if existing:
                    await session.execute(text("""
                        UPDATE matches SET 
                            status = :s,
                            home_goals = :hg,
                            away_goals = :ag,
                            home_xg = :hxg,
                            away_xg = :axg,
                            round = :round_num
                        WHERE id = :mid
                    """), {"s": status, "hg": home_goals, "ag": away_goals, "hxg": home_xg, "axg": away_xg, "round_num": round_num, "mid": existing[0]})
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
                        fecha, status, home_goals, away_goals, home_xg, away_xg, round
                    ) VALUES (
                        :id, :eid, :lid, :lname,
                        :home, :away, :hnorm, :anorm,
                        :htid, :atid,
                        :fecha, :status, :hg, :ag, :hxg, :axg, :round_num
                    )
                """), {
                    "id": match_uuid, "eid": fid, "lid": league_uuid, "lname": league_name,
                    "home": home_name, "away": away_name,
                    "hnorm": normalize_name(home_name), "anorm": normalize_name(away_name),
                    "htid": home_uuid, "atid": away_uuid,
                    "fecha": fecha_utc, "status": status, "round_num": round_num,
                    "hg": home_goals, "ag": away_goals,
                    "hxg": home_xg, "axg": away_xg,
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
                    (SELECT cl.is_active FROM canonical_leagues cl WHERE cl.id = l.id) as is_active
                FROM leagues l
                ORDER BY l.season DESC, l.name ASC
            """))
            
            rows = result.fetchall()
            
            if not rows:
                return []
            
            status_responses = []
            for row in rows:
                is_active = bool(row[11])
                exists_in_db = True
                
                # Determine label based on canonical state
                if is_active:
                    label = "Sincronizada"
                elif exists_in_db:
                    label = "En DB"
                else:
                    label = "Nueva"
                    
                status_responses.append(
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
                        is_active=is_active,
                        status_label=label
                    )
                )
            return status_responses
    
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
                    l.id, l.external_id, l.name, l.country, l.season, l.league_type,
                    l.competition_type, l.team_type, l.importance,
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
                LEFT JOIN canonical_leagues cl ON cl.id = l.id
                WHERE l.external_id = :eid
                ORDER BY l.season DESC
            """), {"eid": league_id})
            
            rows = result.fetchall()

            if not rows:
                raise HTTPException(status_code=404, detail=f"No hay ligas con ID {league_id}")
            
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
                    total_matches=row[9] or 0,
                    finished_matches=row[10] or 0,
                    is_active=bool(row[11]) if row[11] is not None else False,
                    status_label="Sincronizada" if (row[11] if row[11] is not None else False) else "En DB"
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


# ============================================================================
# Season Activation Endpoints
# ============================================================================

@app.get("/api/seasons/{league_slug}/status", response_model=dict)
async def get_season_status(league_slug: str):
    """Obtener estado de temporada de una liga."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    from src.domain.services.season_activation_service import SeasonActivationService
    from src.infrastructure.database.canonical_league_repository import CanonicalLeagueRepositoryImpl
    from src.application.season_activation.use_cases import GetSeasonStatusUseCase

    repo = CanonicalLeagueRepositoryImpl(db_manager)
    service = SeasonActivationService(repo)
    use_case = GetSeasonStatusUseCase(service)
    result = await use_case.execute(league_slug)

    if result is None:
        raise HTTPException(status_code=404, detail=f"League '{league_slug}' not found")

    return {
        "slug": result.slug,
        "display_name": result.display_name,
        "current_season": result.current_season,
        "season_type": result.season_type,
        "external_id": result.external_id,
        "available_seasons": result.available_seasons,
    }


@app.post("/api/seasons/{league_slug}/activate", response_model=dict)
async def activate_season(
    league_slug: str,
    season: int = Query(..., description="Season year to activate"),
    external_id: Optional[int] = Query(None, description="API-Football league ID"),
):
    """Activar una nueva temporada para una liga."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    from src.domain.services.season_activation_service import SeasonActivationService
    from src.infrastructure.database.canonical_league_repository import CanonicalLeagueRepositoryImpl
    from src.application.season_activation.use_cases import SeasonActivationUseCase, SeasonActivationRequest

    repo = CanonicalLeagueRepositoryImpl(db_manager)
    service = SeasonActivationService(repo)
    use_case = SeasonActivationUseCase(service)

    result = await use_case.execute(
        SeasonActivationRequest(league_slug=league_slug, season=season, external_id=external_id)
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    return {
        "success": result.success,
        "slug": result.slug,
        "season": result.season,
        "message": result.message,
        "mapping_created": result.mapping_created,
    }


@app.get("/api/seasons/pending-transitions", response_model=dict)
async def get_pending_transitions():
    """Detectar transiciones de temporada pendientes."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    from src.domain.services.season_activation_service import SeasonActivationService
    from src.infrastructure.database.canonical_league_repository import CanonicalLeagueRepositoryImpl
    from src.application.season_activation.use_cases import DetectPendingTransitionsUseCase

    repo = CanonicalLeagueRepositoryImpl(db_manager)
    service = SeasonActivationService(repo)
    use_case = DetectPendingTransitionsUseCase(service)
    result = await use_case.execute()

    return {
        "total": result.total,
        "transitions": [
            {
                "slug": t.slug,
                "display_name": t.display_name,
                "current_season": t.current_season,
                "expected_next_season": t.expected_next_season,
                "season_type": t.season_type,
                "reason": t.reason,
            }
            for t in result.transitions
        ],
    }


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
                    JOIN canonical_leagues cl ON cl.id = l.id
                    WHERE m.fecha >= :utc_start
                      AND m.fecha <= :utc_end
                      AND cl.is_active = true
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

    # Cargar picks existentes de value_picks para los partidos del día
    existing_picks_by_match = {}
    if schedule.total_matches > 0:
        all_match_ids = []
        for group in schedule.leagues:
            for match in group.matches:
                all_match_ids.append(str(match.match_id))
        
        if all_match_ids:
            async with db_manager._get_session() as session:
                # Construir query con placeholders
                placeholders = ', '.join([f':mid{i}' for i in range(len(all_match_ids))])
                params = {f'mid{i}': mid for i, mid in enumerate(all_match_ids)}
                
                result = await session.execute(text(f"""
                    SELECT match_id, goal_line, bet_type, opening_odds, 
                           model_probability, edge, result
                    FROM value_picks
                    WHERE match_id IN ({placeholders})
                    ORDER BY match_id, goal_line
                """), params)
                
                for row in result.fetchall():
                    match_id = row[0]
                    if match_id not in existing_picks_by_match:
                        existing_picks_by_match[match_id] = []
                    existing_picks_by_match[match_id].append(MatchDayPickResponse(
                        goal_line=float(row[1]) if row[1] else 0,
                        bet_type=row[2] or '',
                        opening_odds=float(row[3]) if row[3] else None,
                        model_probability=float(row[4]) if row[4] else None,
                        edge=float(row[5]) if row[5] else None,
                        result=row[6],
                    ))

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
                        existing_picks=existing_picks_by_match.get(str(match.match_id)),
                    )
                    for match in group.matches
                ],
            )
            for group in schedule.leagues
        ],
    )


@app.post("/api/predictions/day", response_model=PredictionJobAcceptedResponse, status_code=202)
async def run_predictions_for_day(day: Optional[date] = Query(None, alias="date", description="Date in YYYY-MM-DD format (default: today in Chile)")):
    if db_manager is None or api_client is None or prediction_job_manager is None or prediction_job_runner is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    # Check if daily scheduler is already running a job
    if daily_scheduler and daily_scheduler.is_running:
        raise HTTPException(status_code=409, detail="Daily picks job is already running")

    from src.timezone_utils import get_chile_today

    target_date = day or get_chile_today()
    job_id = await prediction_job_manager.create_job("day", target_date.isoformat())
    task = asyncio.create_task(_run_day_job_with_notification(job_id, target_date))
    await prediction_job_manager.attach_task(job_id, task)
    return PredictionJobAcceptedResponse(job_id=job_id, status="queued", target_date=target_date.isoformat())


async def _run_day_job_with_notification(job_id: str, target_date):
    """Run prediction job and send WhatsApp notification when done."""
    await prediction_job_runner.run_day_job(job_id, target_date)

    # Send WhatsApp after job completes
    try:
        from src.infrastructure.notifications.whatsapp_notifier import WhatsAppNotifier
        notifier = WhatsAppNotifier.from_env()
        if notifier and daily_scheduler:
            await daily_scheduler._notify_whatsapp(notifier, target_date.isoformat())
        elif notifier:
            # Fallback if scheduler not enabled: query picks and send directly
            from src.timezone_utils import format_chile_time
            from datetime import date as date_type
            from sqlalchemy import text
            target = target_date if isinstance(target_date, date_type) else date_type.fromisoformat(str(target_date))
            async with db_manager._get_session() as session:
                result = await session.execute(text("""
                    SELECT home_team, away_team, competition, match_date,
                           goal_line, bet_type, opening_odds, edge, stake
                    FROM value_picks
                    WHERE match_date::date = :target_date
                    ORDER BY match_date ASC
                """), {"target_date": target})
                rows = result.fetchall()
                picks = []
                for row in rows:
                    kickoff_str = format_chile_time(row[3]) if row[3] else "??:??"
                    picks.append({
                        "home_team": row[0], "away_team": row[1],
                        "match": f"{row[0]} vs {row[1]}",
                        "competition": row[2] or "", "kickoff_str": kickoff_str,
                        "goal_line": row[4], "bet_type": row[5] or "",
                        "odds": float(row[6]) if row[6] else 0,
                        "edge": float(row[7]) if row[7] else 0,
                        "stake": float(row[8]) if row[8] else 5000,
                    })
            if picks:
                await notifier.send_daily_picks(picks, str(target_date))
            else:
                await notifier.send_no_picks(str(target_date))
    except Exception as exc:
        import logging
        logging.getLogger(__name__).error(f"WhatsApp notification failed (non-blocking): {exc}")


# ============================================================================
# Scheduler Endpoints
# ============================================================================

@app.get("/api/scheduler/status")
async def get_scheduler_status():
    """Get daily picks scheduler status."""
    if daily_scheduler is None:
        return {"scheduler_running": False, "message": "Scheduler not enabled"}
    return daily_scheduler.get_status()


@app.post("/api/scheduler/trigger", status_code=202)
async def trigger_daily_picks():
    """Manually trigger daily picks calculation."""
    if daily_scheduler is None:
        raise HTTPException(status_code=400, detail="Scheduler not enabled (set DAILY_PICKS_ENABLED=true)")
    job_id = await daily_scheduler.trigger_now()
    if job_id is None:
        raise HTTPException(status_code=409, detail="A daily picks job is already running")
    return {"status": "triggered", "job_id": job_id}


@app.post("/api/notifications/whatsapp/test")
async def test_whatsapp_notification():
    """Send today's picks via WhatsApp (for testing)."""
    from src.infrastructure.notifications.whatsapp_notifier import WhatsAppNotifier
    from src.timezone_utils import get_chile_today

    notifier = WhatsAppNotifier.from_env()
    if not notifier:
        raise HTTPException(
            status_code=400,
            detail="WhatsApp not configured. Set WHATSAPP_PHONE and WHATSAPP_API_KEY in .env"
        )

    target_date = get_chile_today().isoformat()

    if daily_scheduler:
        picks = await daily_scheduler._get_today_picks(target_date)
    else:
        picks = []

    if picks:
        ok = await notifier.send_daily_picks(picks, target_date)
    else:
        ok = await notifier.send_no_picks(target_date)

    return {"sent": ok, "picks_count": len(picks)}


@app.post("/api/predictions/match/{match_id}", response_model=PredictionJobAcceptedResponse, status_code=202)
async def run_predictions_for_match(match_id: UUID):
    if db_manager is None or api_client is None or prediction_job_manager is None or prediction_job_runner is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    match = await prediction_job_runner._fetch_match_by_id(match_id)
    if not match:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")

    job_id = await prediction_job_manager.create_job("match", match.kickoff_time.date().isoformat(), str(match_id))
    task = asyncio.create_task(prediction_job_runner.run_match_job(job_id, match_id))
    await prediction_job_manager.attach_task(job_id, task)
    return PredictionJobAcceptedResponse(job_id=job_id, status="queued", target_date=match.kickoff_time.date().isoformat(), match_id=str(match_id))


@app.get("/api/predictions/jobs/{job_id}", response_model=PredictionJobResponse)
async def get_prediction_job(job_id: str):
    if prediction_job_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    try:
        snapshot = await prediction_job_manager.snapshot(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return _job_snapshot_to_response(snapshot)


@app.get("/api/predictions/jobs/{job_id}/stream")
async def stream_prediction_job(job_id: str):
    if prediction_job_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")

    try:
        snapshot = await prediction_job_manager.snapshot(job_id)
        queue = await prediction_job_manager.get_queue(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    async def event_generator():
        yield _format_sse("snapshot", snapshot)
        while True:
            event = await queue.get()
            if event is None:
                break
            yield _format_sse(event["event"], event["payload"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


# ============================================================================
# Activation Jobs SSE Endpoints
# ============================================================================

@app.get("/api/leagues/activation/jobs/{job_id}")
async def get_activation_job(job_id: str):
    """Obtener estado de un job de activación."""
    if activation_job_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        state = await activation_job_manager.snapshot(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    return state


@app.get("/api/leagues/activation/jobs/{job_id}/stream")
async def stream_activation_job(job_id: str):
    """Stream de eventos SSE para el job de activación."""
    if activation_job_manager is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    try:
        snapshot = await activation_job_manager.snapshot(job_id)
        queue = await activation_job_manager.get_queue(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    async def event_generator():
        yield _format_sse("snapshot", snapshot.__dict__)
        while True:
            event = await queue.get()
            if event is None:
                break
            yield _format_sse(event["event"], event["payload"])
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ============================================================================
# Background Activation Job Runner
# ============================================================================

async def _import_fixtures_with_xg(fixtures, league_name, league_uuid, season, api_client, db_manager, activation_job_manager, job_id):
    """Importar fixtures con xG para una temporada."""
    import asyncio
    from uuid import uuid4
    from datetime import datetime
    from sqlalchemy import text
    
    matches_imported = 0
    teams_created = 0
    xg_fetched = 0
    # Cache: api_football_id → internal_team_uuid
    team_uuid_cache = {}
    
    # Pre-load existing team mappings to avoid duplicates
    async with db_manager._get_session() as session:
        existing_teams = await session.execute(text(
            "SELECT external_id, internal_team_id FROM team_external_mappings WHERE source = 'api_football'"
        ))
        for row in existing_teams.fetchall():
            team_uuid_cache[str(row[0])] = row[1]
    
    # Resolve canonical_league_id: may differ from league_uuid for pre-migration leagues
    canonical_league_id = league_uuid
    async with db_manager._get_session() as session:
        # First check if league_uuid itself is in canonical_leagues
        r = await session.execute(text(
            "SELECT id FROM canonical_leagues WHERE id = :lid"
        ), {"lid": league_uuid})
        if not r.fetchone():
            # Look up via league_source_mappings
            r2 = await session.execute(text("""
                SELECT cl.id FROM canonical_leagues cl
                JOIN league_source_mappings lsm ON lsm.canonical_league_id = cl.id
                JOIN leagues l ON l.external_id = lsm.external_id
                WHERE l.id = :lid AND cl.is_active = true
                LIMIT 1
            """), {"lid": league_uuid})
            row = r2.fetchone()
            if row:
                canonical_league_id = row[0]
    
    for fixture in fixtures:
        fid = fixture["fixture"]["id"]
        home_api_id = str(fixture["teams"]["home"]["id"])
        away_api_id = str(fixture["teams"]["away"]["id"])
        home_name = fixture["teams"]["home"]["name"]
        away_name = fixture["teams"]["away"]["name"]
        status = fixture["fixture"]["status"]["short"]
        home_goals = fixture["goals"]["home"]
        away_goals = fixture["goals"]["away"]
        fecha_utc = datetime.fromisoformat(fixture["fixture"]["date"].replace("Z", "+00:00")).replace(tzinfo=None)
        round_num = fixture.get("league", {}).get("round")
        # Extract round number from string like "Regular Season - 5"
        if isinstance(round_num, str):
            import re
            m = re.search(r'(\d+)', round_num)
            round_num = int(m.group(1)) if m else None
        
        async with db_manager._get_session() as session:
            result = await session.execute(text("""
                SELECT internal_match_id FROM match_external_mappings 
                WHERE source = 'api_football' AND external_id = :fid
            """), {"fid": fid})
            mapping_exists = result.fetchone()
            
            if mapping_exists:
                # Update existing match if FT (results may have changed)
                if status == "FT" and home_goals is not None:
                    await session.execute(text("""
                        UPDATE matches SET status = :s, home_goals = :hg, away_goals = :ag,
                        fecha = :fecha
                        WHERE id = :mid
                    """), {"s": status, "hg": home_goals, "ag": away_goals,
                           "fecha": fecha_utc, "mid": mapping_exists[0]})
                    await session.commit()
                continue
            
            # Get or create team UUIDs
            home_team_uuid = team_uuid_cache.get(home_api_id)
            if not home_team_uuid:
                home_team_uuid = uuid4()
                await session.execute(text("""
                    INSERT INTO team_external_mappings (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                    VALUES (:tid, 'api_football', :eid, :name, :tnorm, :season)
                    ON CONFLICT (source, external_id, season) DO NOTHING
                """), {"tid": home_team_uuid, "eid": home_api_id, "name": home_name, "tnorm": home_name.upper(), "season": season})
                # Check if it was actually inserted or already existed
                r = await session.execute(text(
                    "SELECT internal_team_id FROM team_external_mappings WHERE source = 'api_football' AND external_id = :eid AND season = :season"
                ), {"eid": home_api_id, "season": season})
                row = r.fetchone()
                home_team_uuid = row[0] if row else home_team_uuid
                team_uuid_cache[home_api_id] = home_team_uuid
                teams_created += 1
            
            away_team_uuid = team_uuid_cache.get(away_api_id)
            if not away_team_uuid:
                away_team_uuid = uuid4()
                await session.execute(text("""
                    INSERT INTO team_external_mappings (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                    VALUES (:tid, 'api_football', :eid, :name, :tnorm, :season)
                    ON CONFLICT (source, external_id, season) DO NOTHING
                """), {"tid": away_team_uuid, "eid": away_api_id, "name": away_name, "tnorm": away_name.upper(), "season": season})
                r = await session.execute(text(
                    "SELECT internal_team_id FROM team_external_mappings WHERE source = 'api_football' AND external_id = :eid AND season = :season"
                ), {"eid": away_api_id, "season": season})
                row = r.fetchone()
                away_team_uuid = row[0] if row else away_team_uuid
                team_uuid_cache[away_api_id] = away_team_uuid
                teams_created += 1
            
            # Fetch xG for finished matches
            home_xg = home_goals
            away_xg = away_goals
            if status == "FT":
                xg_resp = await api_client.get_fixture_statistics(fid)
                if xg_resp.success and xg_resp.data and xg_resp.data.get("response"):
                    for team_stats in xg_resp.data["response"]:
                        team_id = team_stats.get("team", {}).get("id")
                        xg_val = None
                        for stat in team_stats.get("statistics", []):
                            if stat.get("type", "").lower() == "expected goals":
                                try:
                                    xg_val = float(stat.get("value") or 0)
                                except (ValueError, TypeError):
                                    xg_val = None
                                break
                        if team_id and str(team_id) == home_api_id:
                            home_xg = xg_val if xg_val else home_goals
                        elif team_id and str(team_id) == away_api_id:
                            away_xg = xg_val if xg_val else away_goals
                    xg_fetched += 1
                    await asyncio.sleep(0.1)
            
            match_uuid = uuid4()
            await session.execute(text("""
                INSERT INTO matches (id, external_id, league_id, league_name,
                    home_team, away_team, home_team_normalized, away_team_normalized,
                    home_team_id, away_team_id, canonical_league_id,
                    fecha, status, round, home_goals, away_goals, home_xg, away_xg)
                VALUES (:id, :eid, :lid, :lname,
                    :home, :away, :hnorm, :anorm,
                    :htid, :atid, :clid,
                    :fecha, :s, :round, :hg, :ag, :hxg, :axg)
            """), {
                "id": match_uuid, "eid": fid, "lid": league_uuid, "lname": league_name,
                "home": home_name, "away": away_name,
                "hnorm": home_name.upper(), "anorm": away_name.upper(),
                "htid": home_team_uuid, "atid": away_team_uuid,
                "clid": canonical_league_id,
                "fecha": fecha_utc, "s": status, "round": round_num,
                "hg": home_goals, "ag": away_goals,
                "hxg": home_xg, "axg": away_xg
            })
            await session.execute(text("""
                INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                VALUES (:mid, 'api_football', :fid)
            """), {"mid": match_uuid, "fid": fid})
            matches_imported += 1
            
            await session.commit()
        
        if matches_imported % 10 == 0 and matches_imported > 0:
            await activation_job_manager.publish_event(job_id, "fixture-imported", {
                "matches_imported": matches_imported,
                "teams_created": teams_created,
                "xg_fetched": xg_fetched
            })
    
    return matches_imported, xg_fetched


async def _run_activation_job(
    job_id: str,
    league_id: int,
    season: Optional[int],
    api_client,
    db_manager,
    activation_job_manager
):
    """Ejecutar el job de activación en background."""
    from sqlalchemy import text
    from uuid import uuid4
    from datetime import datetime
    
    try:
        await activation_job_manager.start_job(job_id)
        
        # Get league info
        resp = await api_client._make_request("GET", "/leagues", params={"id": str(league_id)})
        if not resp.success or not resp.data or not resp.data.get("response"):
            await activation_job_manager.fail_job(job_id, "Liga no encontrada en API")
            return
        
        api_league = resp.data["response"][0]["league"]
        api_country = resp.data["response"][0]["country"]
        league_name = api_league["name"]
        country = api_country.get("name", "World")
        seasons = resp.data["response"][0].get("seasons", [])
        
        # Resolve season
        provider_current_season = None
        if seasons:
            current_season = next((s for s in seasons if s.get("current")), None)
            if current_season:
                provider_current_season = current_season.get("year")
        
        season = season or provider_current_season
        if not season:
            await activation_job_manager.fail_job(job_id, "No se pudo resolver temporada")
            return
        
        # Get or create league in DB
        async with db_manager._get_session() as session:
            # Check if league exists
            result = await session.execute(text("""
                SELECT id FROM leagues WHERE external_id = :eid AND season = :season
            """), {"eid": league_id, "season": season})
            existing = result.fetchone()
            
            if existing:
                league_uuid = existing[0]
            else:
                # Create new league
                league_uuid = uuid4()
                await session.execute(text("""
                    INSERT INTO leagues (id, external_id, name, country, season, league_type, team_type, competition_type, importance)
                    VALUES (:id, :eid, :name, :country, :season, :lt, :tt, :ct, :imp)
                """), {
                    "id": league_uuid, "eid": league_id, "name": league_name,
                    "country": country, "season": season, "lt": "League",
                    "tt": "club", "ct": "league", "imp": "medium"
                })
                # Create league external mapping
                await session.execute(text("""
                    INSERT INTO league_external_mappings (id, internal_league_id, source, external_id)
                    VALUES (:id, :lid, 'api_football', :eid)
                    ON CONFLICT DO NOTHING
                """), {"id": uuid4(), "lid": league_uuid, "eid": league_id})
            await session.commit()
        
        # Create canonical_leagues entry BEFORE importing fixtures (FK constraint)
        async with db_manager._get_session() as session:
            await session.execute(text("""
                INSERT INTO canonical_leagues (id, slug, display_name, country, season_type, current_season, is_active, created_at, updated_at, league_state)
                VALUES (:id, :slug, :display_name, :country, :season_type, :season, true, NOW(), NOW(), 'active')
                ON CONFLICT (id) DO UPDATE SET is_active = true, current_season = :season, updated_at = NOW()
            """), {
                "id": league_uuid,
                "slug": league_name.lower().replace(" ", "-"),
                "display_name": league_name,
                "country": country,
                "season": season,
                "season_type": "cross_year" if country in ("England", "Spain", "Germany", "Italy", "France", "Netherlands", "Belgium", "Portugal", "Turkey", "Scotland", "World") else "calendar"
            })
            await session.commit()
        
        await activation_job_manager.publish_event(job_id, "league-created", {
            "league_uuid": str(league_uuid), "season": season
        })
        
        # Try up to 2 seasons: current and previous
        MIN_FINISHED_FOR_READY = 10
        current_season = season
        max_attempts = 2
        attempt = 0
        
        while attempt < max_attempts:
            attempt += 1
            
            # Get fixtures for current season
            resp = await api_client.get_fixtures(league_id=league_id, season=current_season)
            if not resp.success or not resp.data:
                current_season -= 1
                continue
            
            fixtures = resp.data.get("response", [])
            total_fixtures = len(fixtures)
            
            if total_fixtures == 0:
                # No fixtures, try previous season
                current_season -= 1
                continue
            
            # Calculate finished count (FT status) for xG display
            finished_count = sum(1 for f in fixtures if f.get("fixture", {}).get("status", {}).get("short") == "FT")
            
            await activation_job_manager.publish_event(job_id, "fixtures-fetched", {
                "season": current_season,
                "total": total_fixtures,
                "finished_count": finished_count
            })
            
            # Import fixtures and check FT count
            matches_imported, xg_fetched = await _import_fixtures_with_xg(
                fixtures, league_name, league_uuid, current_season, 
                api_client, db_manager, activation_job_manager, job_id
            )
            
            # Check readiness using TOTAL finished matches in DB (not just newly imported)
            async with db_manager._get_session() as session:
                r = await session.execute(text("""
                    SELECT COUNT(*) FROM matches 
                    WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                """), {"lid": league_uuid})
                total_ft_in_db = r.scalar() or 0
            
            if total_ft_in_db >= MIN_FINISHED_FOR_READY:
                break  # Ready, exit loop
            
            # Not enough, try previous season
            if attempt < max_attempts:
                current_season -= 1
                await activation_job_manager.publish_event(job_id, "trying-previous-season", {
                    "season": current_season,
                    "imported": matches_imported
                })
            else:
                break  # No more attempts
        
        # Completed — update canonical_leagues with final season
        async with db_manager._get_session() as session:
            await session.execute(text("""
                UPDATE canonical_leagues SET current_season = :season, updated_at = NOW()
                WHERE id = :id
            """), {"id": league_uuid, "season": current_season})
            await session.commit()
        
        # Get final stats
        async with db_manager._get_session() as session:
            r = await session.execute(text("""
                SELECT COUNT(*) as total,
                       COUNT(CASE WHEN status = 'FT' THEN 1 END) as ft,
                       COUNT(CASE WHEN status = 'NS' THEN 1 END) as ns,
                       COUNT(CASE WHEN home_team_id IS NOT NULL AND away_team_id IS NOT NULL THEN 1 END) as with_teams
                FROM matches WHERE league_id = :lid
            """), {"lid": league_uuid})
            stats = r.fetchone()
        
        await activation_job_manager.publish_event(job_id, "league-activated", {
            "league_uuid": str(league_uuid),
            "matches_imported": matches_imported,
            "total_matches": stats[0] if stats else 0,
            "finished_matches": stats[1] if stats else 0,
            "upcoming_matches": stats[2] if stats else 0,
            "matches_with_teams": stats[3] if stats else 0,
        })
        
    except Exception as exc:
        await activation_job_manager.fail_job(job_id, str(exc))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
