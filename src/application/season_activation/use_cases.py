"""
Season Activation Use Cases - Casos de uso para gestión de temporadas.

Sigue el patrón de ports (interfaces) que infraestructura implementa.
"""

from dataclasses import dataclass
from typing import List, Optional

from src.domain.services.season_activation_service import (
    PendingTransition,
    SeasonActivationResult,
    SeasonActivationService,
    SeasonInfo,
)


@dataclass
class SeasonActivationRequest:
    league_slug: str
    season: int
    external_id: Optional[int] = None
    provider_name: Optional[str] = None


@dataclass
class SeasonActivationResponse:
    success: bool
    slug: str
    season: int
    message: str
    mapping_created: bool


@dataclass
class SeasonStatusResponse:
    slug: str
    display_name: str
    current_season: int
    season_type: str
    external_id: int
    available_seasons: List[int]


@dataclass
class PendingTransitionsResponse:
    transitions: List[PendingTransition]
    total: int


class SeasonActivationUseCase:
    """Caso de uso para activar una temporada de liga."""

    def __init__(self, service: SeasonActivationService):
        self.service = service

    async def execute(self, request: SeasonActivationRequest) -> SeasonActivationResponse:
        """Activar una temporada para una liga.

        Args:
            request: SeasonActivationRequest con league_slug, season, external_id (opcional)

        Returns:
            SeasonActivationResponse con el resultado.
        """
        result = await self.service.activate_season(
            league_slug=request.league_slug,
            season=request.season,
            external_id=request.external_id,
            provider_name=request.provider_name,
        )

        return SeasonActivationResponse(
            success=result.success,
            slug=result.slug,
            season=result.season,
            message=result.message,
            mapping_created=result.mapping_created,
        )


class GetSeasonStatusUseCase:
    """Caso de uso para obtener el estado de temporada de una liga."""

    def __init__(self, service: SeasonActivationService):
        self.service = service

    async def execute(self, league_slug: str) -> Optional[SeasonStatusResponse]:
        """Obtener estado de temporada de una liga.

        Args:
            league_slug: Slug de la liga

        Returns:
            SeasonStatusResponse si la liga existe, None si no.
        """
        info = await self.service.get_current_season(league_slug)
        if info is None:
            return None

        all_seasons = await self.service.get_all_seasons(league_slug)
        available_seasons = sorted([s.season for s in all_seasons], reverse=True)

        return SeasonStatusResponse(
            slug=info.slug,
            display_name=info.display_name,
            current_season=info.season,
            season_type=info.season_type,
            external_id=info.external_id,
            available_seasons=available_seasons,
        )


class DetectPendingTransitionsUseCase:
    """Caso de uso para detectartransiciones de temporada pendientes."""

    def __init__(self, service: SeasonActivationService):
        self.service = service

    async def execute(self) -> PendingTransitionsResponse:
        """Detectar todas las transiciones pendientes.

        Returns:
            PendingTransitionsResponse con la lista detransiciones.
        """
        transitions = await self.service.detect_pending_transitions()

        return PendingTransitionsResponse(
            transitions=transitions,
            total=len(transitions),
        )
