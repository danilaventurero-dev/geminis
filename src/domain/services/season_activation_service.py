"""
SeasonActivationService — Gestiona el ciclo de vida de temporadas de ligas.

Capa: Domain (depende solo de repository interfaces, sin infraestructura).

Responsabilidades:
1. Obtener la temporada actual de una liga
2. Activar una nueva temporada (crear mapping, actualizar current_season)
3. Detectartransiciones de temporada pendientes
"""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional
from uuid import UUID

import structlog

from src.domain.models.canonical_identity import CanonicalLeague, LeagueSourceMapping
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)

logger = structlog.get_logger()

PROVIDER_SOURCE = "api_football"


@dataclass(frozen=True)
class SeasonInfo:
    league_id: UUID
    slug: str
    display_name: str
    season: int
    season_type: str
    external_id: int
    is_current: bool


@dataclass(frozen=True)
class PendingTransition:
    slug: str
    display_name: str
    current_season: int
    expected_next_season: int
    season_type: str
    reason: str


@dataclass(frozen=True)
class SeasonActivationResult:
    success: bool
    slug: str
    season: int
    message: str
    mapping_created: bool = False


class SeasonActivationService:
    def __init__(self, repository: CanonicalLeagueRepository):
        self.repository = repository

    async def get_current_season(self, league_slug: str) -> Optional[SeasonInfo]:
        """Obtener la temporada actual de una liga.

        Args:
            league_slug: Slug de la liga (e.g., 'premier-league')

        Returns:
            SeasonInfo si la liga existe, None si no se encuentra.
        """
        league = await self.repository.get_by_slug(league_slug)
        if league is None:
            return None

        mapping = await self.repository.get_latest_mapping_for_league(league.id)
        external_id = mapping.external_id if mapping else 0

        return SeasonInfo(
            league_id=league.id,
            slug=league.slug,
            display_name=league.display_name,
            season=league.current_season,
            season_type=league.season_type,
            external_id=external_id,
            is_current=True,
        )

    async def get_season_info(self, league_slug: str, season: int) -> Optional[SeasonInfo]:
        """Obtener información de una temporada específica.

        Args:
            league_slug: Slug de la liga
            season: Año de temporada

        Returns:
            SeasonInfo si existe el mapping, None si no se encuentra.
        """
        league = await self.repository.get_by_slug(league_slug)
        if league is None:
            return None

        mapping = await self.repository.find_mapping(PROVIDER_SOURCE, 0, season)
        if mapping is None:
            for ext_id in await self._get_all_external_ids(league.id):
                mapping = await self.repository.find_mapping(PROVIDER_SOURCE, ext_id, season)
                if mapping:
                    break

        if mapping is None:
            return None

        return SeasonInfo(
            league_id=league.id,
            slug=league.slug,
            display_name=league.display_name,
            season=mapping.season,
            season_type=league.season_type,
            external_id=mapping.external_id,
            is_current=mapping.season == league.current_season,
        )

    async def _get_all_external_ids(self, league_id: UUID) -> List[int]:
        """Obtener todos los external_ids de una liga."""
        mappings = await self.repository.get_mappings_for_league(league_id)
        seen = set()
        result = []
        for m in mappings:
            if m.external_id not in seen:
                result.append(m.external_id)
                seen.add(m.external_id)
        return result

    async def activate_season(
        self,
        league_slug: str,
        season: int,
        external_id: Optional[int] = None,
        provider_name: Optional[str] = None,
    ) -> SeasonActivationResult:
        """Activar una nueva temporada para una liga.

        Crea el LeagueSourceMapping y actualiza current_season si es necesario.

        Args:
            league_slug: Slug de la liga
            season: Año de temporada a activar
            external_id: ID de la liga en el proveedor (opcional, se infiere si no se provee)
            provider_name: Nombre de la liga en el proveedor (opcional)

        Returns:
            SeasonActivationResult con el resultado de la operación.
        """
        league = await self.repository.get_by_slug(league_slug)
        if league is None:
            return SeasonActivationResult(
                success=False,
                slug=league_slug,
                season=season,
                message=f"Liga '{league_slug}' no encontrada",
            )

        if external_id is None:
            mapping = await self.repository.get_latest_mapping_for_league(league.id)
            if mapping:
                external_id = mapping.external_id
            else:
                return SeasonActivationResult(
                    success=False,
                    slug=league_slug,
                    season=season,
                    message=f"No se encontró external_id para '{league_slug}'",
                )

        existing_mapping = await self.repository.find_mapping(
            PROVIDER_SOURCE, external_id, season
        )
        if existing_mapping:
            if league.current_season != season:
                await self.repository.update_current_season(league.id, season)
                logger.info(
                    "season_activated",
                    slug=league_slug,
                    old_season=league.current_season,
                    new_season=season,
                )
                return SeasonActivationResult(
                    success=True,
                    slug=league_slug,
                    season=season,
                    message=f"Temporada {season} activada (mapping ya existía)",
                    mapping_created=False,
                )
            return SeasonActivationResult(
                success=True,
                slug=league_slug,
                season=season,
                message=f"Temporada {season} ya estaba activa",
                mapping_created=False,
            )

        new_mapping = LeagueSourceMapping(
            id=UUID("00000000-0000-0000-0000-000000000000"),
            canonical_league_id=league.id,
            source=PROVIDER_SOURCE,
            external_id=external_id,
            season=season,
            provider_league_name=provider_name or league.display_name,
            last_reconciled_at=None,
        )

        from uuid import uuid4
        new_mapping = LeagueSourceMapping(
            id=uuid4(),
            canonical_league_id=league.id,
            source=PROVIDER_SOURCE,
            external_id=external_id,
            season=season,
            provider_league_name=provider_name or league.display_name,
            last_reconciled_at=None,
        )
        await self.repository.save_mapping(new_mapping)

        if league.current_season != season:
            await self.repository.update_current_season(league.id, season)
            logger.info(
                "season_activated",
                slug=league_slug,
                old_season=league.current_season,
                new_season=season,
                external_id=external_id,
            )
            return SeasonActivationResult(
                success=True,
                slug=league_slug,
                season=season,
                message=f"Temporada {season} activada exitosamente",
                mapping_created=True,
            )

        logger.info(
            "season_mapping_created",
            slug=league_slug,
            season=season,
            external_id=external_id,
        )
        return SeasonActivationResult(
            success=True,
            slug=league_slug,
            season=season,
            message=f"Mapping de temporada {season} creado",
            mapping_created=True,
        )

    async def detect_pending_transitions(self) -> List[PendingTransition]:
        """Detectar ligas que necesitan transición de temporada.

        Detecta:
        - Ligas cruzadas (europeas) cuyo provider_current_season > current_season
        - Ligas calendario cuyo provider_current_season > current_season

        Returns:
            Lista de PendingTransition ordenadas por slug.
        """
        pending = []
        current_year = datetime.now().year

        leagues = await self.repository.get_active_leagues()

        for league in leagues:
            if league.provider_current_season is None:
                continue

            if league.provider_current_season > league.current_season:
                expected_next = self._calculate_expected_next_season(
                    league.current_season, league.season_type
                )

                if league.provider_current_season >= expected_next:
                    reason = self._get_transition_reason(
                        league.current_season,
                        league.provider_current_season,
                        league.season_type,
                    )
                    pending.append(PendingTransition(
                        slug=league.slug,
                        display_name=league.display_name,
                        current_season=league.current_season,
                        expected_next_season=expected_next,
                        season_type=league.season_type,
                        reason=reason,
                    ))

        return sorted(pending, key=lambda p: p.slug)

    def _calculate_expected_next_season(
        self, current_season: int, season_type: str
    ) -> int:
        """Calcular la próxima temporada esperada."""
        if season_type == "cross_year":
            return current_season + 1
        return current_season + 1

    def _get_transition_reason(
        self, current: int, provider: int, season_type: str
    ) -> str:
        """Generar razón de la transición pendiente."""
        diff = provider - current

        if diff == 1:
            if season_type == "cross_year":
                return "Temporada europea 2025/2026 disponible"
            return f"Temporada {provider} disponible"
        elif diff == 2:
            return f"Salto de temporada detectado ({current} → {provider})"
        return f"{diff} temporadas desactualizado (provider: {provider})"

    async def get_all_seasons(self, league_slug: str) -> List[SeasonInfo]:
        """Obtener todas las temporadas de una liga.

        Args:
            league_slug: Slug de la liga

        Returns:
            Lista de SeasonInfo ordenadas por temporada (descendente).
        """
        league = await self.repository.get_by_slug(league_slug)
        if league is None:
            return []

        mappings = []
        seen_seasons = set()

        for ext_id in await self._get_all_external_ids(league.id):
            for season_offset in range(-3, 3):
                mapping = await self.repository.find_mapping(
                    PROVIDER_SOURCE, ext_id, league.current_season + season_offset
                )
                if mapping and mapping.season not in seen_seasons:
                    mappings.append(mapping)
                    seen_seasons.add(mapping.season)

        return [
            SeasonInfo(
                league_id=league.id,
                slug=league.slug,
                display_name=league.display_name,
                season=m.season,
                season_type=league.season_type,
                external_id=m.external_id,
                is_current=m.season == league.current_season,
            )
            for m in sorted(mappings, key=lambda x: x.season, reverse=True)
        ]
