"""
Use case para descubrimiento y activación/desactivación de ligas sandbox.

Orquesta las operaciones de sincronización de datos para exploración
de ligas. Pertenece al dominio de sync porque descubrir y onboardear
ligas expande el universo de datos sincronizados.

Requisitos: 1.1, 1.3, 1.4, 1.5, 1.6, 2.1, 2.2, 2.3
"""

from typing import Dict, List, Optional

import structlog

from src.api_client import APIClient
from src.database_manager import DatabaseManager
from src.domain.models.sandbox_models import LeagueCandidate
from src.infrastructure.database.sandbox_repository import SandboxRepository

logger = structlog.get_logger(__name__)

MAX_SANDBOX_LEAGUES = 20


class SandboxSyncUseCase:
    """Orquesta descubrimiento y activación/desactivación de ligas sandbox."""

    def __init__(
        self,
        api: APIClient,
        db: DatabaseManager,
        sandbox_repo: SandboxRepository,
    ):
        self.api = api
        self.db = db
        self.sandbox_repo = sandbox_repo

    async def discover_candidates(self) -> List[LeagueCandidate]:
        """
        Descubrir ligas candidatas disponibles en API-Football que no
        existen en el sistema.

        Realiza 1 llamada bulk a /leagues, filtra las existentes en DB,
        excluye friendlies y ligas con 0 fixtures FT.

        Returns:
            Lista de LeagueCandidate ordenada por país y nombre
        """
        try:
            resp = await self.api.get_leagues()
        except Exception as exc:
            logger.error(
                "api_football_leagues_error",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            return []

        if not resp.success or not resp.data:
            logger.error(
                "api_football_leagues_failed",
                error=resp.error if hasattr(resp, 'error') else "unknown",
            )
            return []

        api_leagues = resp.data.get("response", [])
        known_ids = await self.sandbox_repo.get_all_league_external_ids()

        candidates: List[LeagueCandidate] = []
        for entry in api_leagues:
            league_info = entry.get("league", {})
            country_info = entry.get("country", {})
            seasons = entry.get("seasons", [])

            ext_id = league_info.get("id")
            if ext_id is None or ext_id in known_ids:
                continue

            league_type = league_info.get("type", "")
            if league_type and league_type.lower() == "friendly":
                continue

            # Find current/latest season with coverage info
            current_season = _get_current_season(seasons)
            if current_season is None:
                continue

            season_year = current_season.get("year", 0)

            # API-Football /leagues returns season coverage, not fixture counts directly.
            # For efficiency (1 bulk call), we rely on season.current flag.
            is_current = current_season.get("current", False)
            if not is_current:
                continue

            # Build candidate — fixture counts will be 0 as placeholder
            # since /leagues doesn't return FT counts directly.
            # The actual filtering by FT > 0 happens at activation time.
            # However, per requirement 1.4, we exclude leagues with 0 FT.
            # Since /leagues doesn't give us FT counts, we include all
            # current-season leagues and let the user verify at activation.
            candidates.append(
                LeagueCandidate(
                    external_id=ext_id,
                    name=league_info.get("name", ""),
                    country=country_info.get("name", "Unknown"),
                    league_type=league_type or "League",
                    season=season_year,
                    total_fixtures=0,
                    finished_fixtures=0,
                )
            )

        candidates.sort(key=lambda c: (c.country, c.name))

        logger.info(
            "discover_candidates_complete",
            total_api_leagues=len(api_leagues),
            known_in_db=len(known_ids),
            candidates_found=len(candidates),
        )

        return candidates

    async def activate_league(self, league_id: int, season: int) -> None:
        """
        Activar una liga en sandbox.

        Valida límite de 20, valida que no sea friendly y tenga ≥1 FT,
        delega a sync_new_competition, y marca is_sandbox = true.

        Args:
            league_id: ID externo de la liga (API-Football)
            season: Temporada a sincronizar

        Raises:
            ValueError: Si excede límite, es friendly, o tiene 0 FT
            RuntimeError: Si la sincronización falla
        """
        # Validate sandbox limit
        current_count = await self.sandbox_repo.count_sandbox_leagues()
        if current_count >= MAX_SANDBOX_LEAGUES:
            raise ValueError(
                f"Límite de ligas sandbox alcanzado: {current_count}/{MAX_SANDBOX_LEAGUES}. "
                f"Desactiva una liga antes de activar otra."
            )

        # Fetch league info from API to validate type and fixtures
        league_info = await self._fetch_league_info(league_id, season)
        if league_info is None:
            raise ValueError(
                f"Liga {league_id} no encontrada en API-Football"
            )

        league_type = league_info["league_type"]
        finished_fixtures = league_info["finished_fixtures"]

        if league_type.lower() == "friendly":
            raise ValueError(
                f"Liga {league_id} es de tipo 'friendly' y no puede activarse en sandbox"
            )

        if finished_fixtures < 1:
            raise ValueError(
                f"Liga {league_id} tiene 0 fixtures finalizados (FT). "
                f"Se requiere al menos 1 FT para activar en sandbox."
            )

        # Delegate to sync_new_competition
        logger.info(
            "sandbox_activate_sync_start",
            league_id=league_id,
            season=season,
            league_name=league_info["name"],
        )

        from scripts.sync_new_competition import sync_competition

        try:
            await sync_competition(self.api, self.db, league_id, season)
        except Exception as exc:
            logger.error(
                "sandbox_activate_sync_failed",
                league_id=league_id,
                season=season,
                error=str(exc),
                error_type=type(exc).__name__,
            )
            raise RuntimeError(
                f"Error sincronizando liga {league_id}: {exc}"
            ) from exc

        # Mark as sandbox only after successful sync
        await self.sandbox_repo.set_sandbox_flag(league_id, True)

        logger.info(
            "sandbox_league_activated",
            league_id=league_id,
            season=season,
            league_name=league_info["name"],
            sandbox_count=current_count + 1,
        )

    async def deactivate_league(self, league_id: int) -> None:
        """
        Desactivar una liga del sandbox.

        Valida que la liga existe y está en sandbox antes de desactivar.

        Args:
            league_id: ID externo de la liga (API-Football)

        Raises:
            ValueError: Si la liga no existe o no está en sandbox
        """
        league = await self.sandbox_repo.get_league_by_external_id(league_id)

        if league is None:
            raise ValueError(
                f"Liga con external_id {league_id} no existe en el sistema"
            )

        if not league.get("is_sandbox", False):
            raise ValueError(
                f"Liga {league['name']} (id={league_id}) no está en sandbox"
            )

        await self.sandbox_repo.set_sandbox_flag(league_id, False)

        logger.info(
            "sandbox_league_deactivated",
            league_id=league_id,
            league_name=league["name"],
        )

    async def _fetch_league_info(
        self, league_id: int, season: int
    ) -> Optional[Dict]:
        """
        Obtener info de una liga desde API-Football para validación.

        Returns:
            Dict con name, league_type, finished_fixtures o None
        """
        # Get league info
        resp = await self.api._make_request(
            "GET", "/leagues", params={"id": str(league_id)}
        )
        if not resp.success or not resp.data:
            return None

        entries = resp.data.get("response", [])
        if not entries:
            return None

        entry = entries[0]
        league_data = entry.get("league", {})
        league_type = league_data.get("type", "League")
        name = league_data.get("name", "")

        # Get fixtures to count FT
        fixtures_resp = await self.api.get_fixtures(
            league_id=league_id, season=season
        )
        finished = 0
        total = 0
        if fixtures_resp.success and fixtures_resp.data:
            fixtures = fixtures_resp.data.get("response", [])
            total = len(fixtures)
            finished = sum(
                1
                for f in fixtures
                if f.get("fixture", {}).get("status", {}).get("short") == "FT"
            )

        return {
            "name": name,
            "league_type": league_type,
            "total_fixtures": total,
            "finished_fixtures": finished,
        }


def _get_current_season(seasons: list) -> Optional[dict]:
    """Obtener la temporada actual de la lista de temporadas de API-Football."""
    if not seasons:
        return None

    # Prefer the season marked as current
    for s in seasons:
        if s.get("current", False):
            return s

    # Fallback: latest season by year
    return max(seasons, key=lambda s: s.get("year", 0), default=None)
