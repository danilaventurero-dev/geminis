"""
LeagueResolutionService — Resuelve datos de liga del proveedor a CanonicalLeague.

Capa: Domain (depende solo de repository interfaces, sin infraestructura).

Estrategia de resolución:
1. Buscar LeagueSourceMapping por (source, external_id, season)
2. Si no existe pero hay mapping para (source, external_id) en otra season →
   crear nuevo mapping, misma canonical league
3. Si no existe en absoluto → log warning, retornar None
4. Detectar naming drift: si provider_league_name cambió →
   actualizar mapping + crear alias
"""

from typing import Optional
from uuid import uuid4

import structlog

from src.domain.models.canonical_identity import (
    CanonicalLeague,
    LeagueAlias,
    LeagueSourceMapping,
)
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)

logger = structlog.get_logger()


class LeagueResolutionService:
    """Resuelve datos de liga del proveedor a CanonicalLeague."""

    def __init__(self, repository: CanonicalLeagueRepository):
        self.repository = repository

    async def resolve(
        self,
        source: str,
        external_id: int,
        season: int,
        provider_name: str,
    ) -> Optional[CanonicalLeague]:
        """Resuelve una liga del proveedor a su CanonicalLeague.

        Args:
            source: Nombre del proveedor (e.g. 'api_football').
            external_id: ID de la liga en el proveedor.
            season: Temporada.
            provider_name: Nombre de la liga tal como lo envía el proveedor.

        Returns:
            CanonicalLeague si se resuelve, None si no se encuentra.
        """
        # Step 1: Find mapping by exact (source, external_id, season)
        mapping = await self.repository.find_mapping(source, external_id, season)

        if mapping is not None:
            # Mapping exists — detect naming drift and return league
            await self._handle_naming_drift(mapping, provider_name)
            league = await self.repository.get_by_id(mapping.canonical_league_id)
            if league is not None:
                logger.info(
                    "league_resolved",
                    slug=league.slug,
                    source=source,
                    external_id=external_id,
                    season=season,
                )
            return league

        # Step 2: Fallback — find mapping for same (source, external_id) any season
        fallback_mapping = await self.repository.find_mapping_any_season(
            source, external_id
        )

        if fallback_mapping is not None:
            # Create new mapping for the new season, same canonical league
            new_mapping = LeagueSourceMapping(
                id=uuid4(),
                canonical_league_id=fallback_mapping.canonical_league_id,
                source=source,
                external_id=external_id,
                season=season,
                provider_league_name=provider_name,
                last_reconciled_at=None,
            )
            await self.repository.save_mapping(new_mapping)

            league = await self.repository.get_by_id(
                fallback_mapping.canonical_league_id
            )

            if league is not None:
                logger.info(
                    "season_mapping_created",
                    slug=league.slug,
                    source=source,
                    external_id=external_id,
                    season=season,
                )
                # Update current_season if the new season differs
                if league.current_season != season:
                    await self.repository.update_current_season(
                        league.id, season
                    )
                    logger.info(
                        "current_season_updated",
                        slug=league.slug,
                        old_season=league.current_season,
                        new_season=season,
                    )

            return league

        # Step 3: Not found at all
        logger.warning(
            "league_not_found",
            source=source,
            external_id=external_id,
            season=season,
        )
        return None

    async def resolve_by_name(self, name: str) -> Optional[CanonicalLeague]:
        """Fallback: buscar por display_name o alias.

        Args:
            name: Nombre a buscar (display_name o alias).

        Returns:
            CanonicalLeague si se encuentra, None en caso contrario.
        """
        # Try display_name first
        league = await self.repository.find_by_display_name(name)
        if league is not None:
            return league

        # Fallback to alias
        alias = await self.repository.find_alias(name)
        if alias is not None:
            return await self.repository.get_by_id(alias.canonical_league_id)

        return None

    async def _handle_naming_drift(
        self,
        mapping: LeagueSourceMapping,
        provider_name: str,
    ) -> None:
        """Detecta y maneja cambios de nombre del proveedor.

        Si provider_league_name cambió, actualiza el mapping y crea un alias
        con el nombre anterior.
        """
        if mapping.provider_league_name == provider_name:
            return

        old_name = mapping.provider_league_name

        # Update the mapping with the new provider name
        await self.repository.update_mapping_provider_name(
            mapping.id, provider_name
        )

        # Create alias for the old name
        alias = LeagueAlias(
            id=uuid4(),
            canonical_league_id=mapping.canonical_league_id,
            alias_name=old_name,
            source=mapping.source,
        )
        await self.repository.save_alias(alias)

        league = await self.repository.get_by_id(mapping.canonical_league_id)
        slug = league.slug if league else "unknown"

        logger.info(
            "league_name_drift",
            slug=slug,
            old_name=old_name,
            new_name=provider_name,
            source=mapping.source,
            external_id=mapping.external_id,
            season=mapping.season,
        )
