"""
SeasonCheckUseCase — Verifica temporadas activas contra el proveedor.

Orquesta la verificación de temporadas para ligas canónicas activas,
consultando API-Football para detectar discrepancias entre la temporada
almacenada en DB y la reportada por el proveedor.

Requisitos: 5.5, 5.6, 5.9, 5.12
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

import structlog

from src.api_client import APIClient
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)

logger = structlog.get_logger(__name__)

THROTTLE_HOURS = 24


@dataclass(frozen=True)
class SeasonDiscrepancy:
    """Discrepancia entre temporada en DB y temporada del proveedor."""

    league_slug: str
    db_season: int
    provider_season: int


class SeasonCheckUseCase:
    """Verifica temporadas activas contra API-Football para ligas canónicas."""

    def __init__(
        self,
        api: APIClient,
        league_repo: CanonicalLeagueRepository,
    ):
        self.api = api
        self.league_repo = league_repo

    async def execute(self) -> List[SeasonDiscrepancy]:
        """
        Check active canonical leagues against the provider.

        For each active league:
        1. Skip if season_last_checked_at is within 24 hours
        2. Query API-Football /leagues?id=<external_id>
        3. Find season where current=true, store as provider_current_season
        4. Update season_last_checked_at
        5. Report discrepancies where provider_current_season != current_season

        Returns:
            List of discrepancies found.
        """
        active_leagues = await self.league_repo.get_active_leagues()
        now = datetime.utcnow()
        discrepancies: List[SeasonDiscrepancy] = []

        logger.info(
            "season_check_started",
            active_leagues=len(active_leagues),
        )

        for league in active_leagues:
            # Throttle: skip if checked within last 24 hours
            if league.season_last_checked_at is not None:
                elapsed = now - league.season_last_checked_at
                if elapsed < timedelta(hours=THROTTLE_HOURS):
                    logger.debug(
                        "season_check_throttled",
                        slug=league.slug,
                        last_checked=league.season_last_checked_at.isoformat(),
                    )
                    continue

            # Get external_id from the most recent LeagueSourceMapping
            mapping = await self.league_repo.get_latest_mapping_for_league(
                league.id
            )
            if mapping is None:
                logger.warning(
                    "season_check_no_mapping",
                    slug=league.slug,
                    league_id=str(league.id),
                )
                continue

            # Query API-Football /leagues?id=<external_id>
            provider_season = await self._fetch_provider_season(
                mapping.external_id, league.slug
            )

            if provider_season is None:
                # Req 5.9: retain existing current_season, log warning
                logger.warning(
                    "season_check_no_provider_season",
                    slug=league.slug,
                    external_id=mapping.external_id,
                )
                # Still update checked_at so we don't retry immediately
                await self.league_repo.update_provider_season(
                    league.id,
                    league.provider_current_season or league.current_season,
                    now,
                )
                continue

            # Update provider_current_season and season_last_checked_at
            await self.league_repo.update_provider_season(
                league.id, provider_season, now
            )

            # Req 5.6: flag discrepancy but do NOT auto-update current_season
            if provider_season != league.current_season:
                discrepancy = SeasonDiscrepancy(
                    league_slug=league.slug,
                    db_season=league.current_season,
                    provider_season=provider_season,
                )
                discrepancies.append(discrepancy)

                logger.warning(
                    "season_drift_detected",
                    slug=league.slug,
                    db_season=league.current_season,
                    provider_season=provider_season,
                )
            else:
                logger.info(
                    "season_check_ok",
                    slug=league.slug,
                    season=league.current_season,
                )

        logger.info(
            "season_check_complete",
            checked=len(active_leagues),
            discrepancies=len(discrepancies),
        )

        return discrepancies

    async def _fetch_provider_season(
        self, external_id: int, slug: str
    ) -> Optional[int]:
        """
        Query API-Football /leagues?id=<external_id> and find the
        season where current=true.

        Falls back to the most recent season by year if no current
        season is found. Returns None if no seasons available.
        """
        try:
            resp = await self.api._make_request(
                "GET", "/leagues", params={"id": str(external_id)}
            )
        except Exception as exc:
            logger.error(
                "season_check_api_error",
                slug=slug,
                external_id=external_id,
                error=str(exc),
                error_type=type(exc).__name__,
            )
            return None

        if not resp.success or not resp.data:
            logger.error(
                "season_check_api_failed",
                slug=slug,
                external_id=external_id,
            )
            return None

        entries = resp.data.get("response", [])
        if not entries:
            return None

        seasons = entries[0].get("seasons", [])
        if not seasons:
            return None

        # Find season where current = true
        for s in seasons:
            if s.get("current", False):
                return s.get("year")

        # Req 5.9 fallback: most recent season by year
        latest = max(seasons, key=lambda s: s.get("year", 0), default=None)
        return latest.get("year") if latest else None
