"""
TeamResolutionService — Resuelve datos de equipo del proveedor a CanonicalTeam.

Capa: Domain (depende solo de repository interfaces, sin infraestructura).

Estrategia de resolución:
1. Buscar TeamSourceMapping por (source, external_id) en cualquier season
2. Si existe → usar canonical_team_id, crear mapping para season actual si falta
3. Si no existe → crear nuevo CanonicalTeam + mapping
4. Detectar naming drift: si provider_team_name cambió →
   actualizar mapping + crear alias
5. Si external_id diferente pero mismo nombre normalizado + país →
   flag para review manual (no auto-merge)
"""

from uuid import uuid4

import structlog

from src.domain.models.canonical_identity import (
    CanonicalTeam,
    TeamAlias,
    TeamSourceMapping,
)
from src.domain.repositories.canonical_team_repository import (
    CanonicalTeamRepository,
)
from src.name_normalizer import normalize_name

logger = structlog.get_logger()


class TeamResolutionService:
    """Resuelve datos de equipo del proveedor a CanonicalTeam."""

    def __init__(self, repository: CanonicalTeamRepository):
        self.repository = repository

    async def resolve(
        self,
        source: str,
        external_id: str,
        season: int,
        provider_name: str,
        country: str,
    ) -> CanonicalTeam:
        """Resuelve un equipo del proveedor a su CanonicalTeam.

        A diferencia de LeagueResolutionService, SIEMPRE retorna un CanonicalTeam
        (crea uno nuevo si no existe).

        Args:
            source: Nombre del proveedor (e.g. 'api_football').
            external_id: ID del equipo en el proveedor.
            season: Temporada.
            provider_name: Nombre del equipo tal como lo envía el proveedor.
            country: País del equipo.

        Returns:
            CanonicalTeam resuelto o recién creado.
        """
        normalized_name = normalize_name(provider_name)

        # Step 1: Find exact mapping for this season
        exact_mapping = await self.repository.find_mapping(
            source, external_id, season
        )

        if exact_mapping is not None:
            await self._handle_naming_drift(exact_mapping, provider_name, normalized_name)
            team = await self.repository.get_by_id(exact_mapping.canonical_team_id)
            if team is not None:
                logger.info(
                    "team_resolved",
                    slug=team.slug,
                    source=source,
                    external_id=external_id,
                    season=season,
                )
                # Check for ambiguous teams
                await self._check_ambiguous_team(
                    team, source, external_id, normalized_name, country
                )
                return team

        # Step 2: Fallback — find mapping for same (source, external_id) any season
        fallback_mapping = await self.repository.find_mapping_any_season(
            source, external_id
        )

        if fallback_mapping is not None:
            # Create new mapping for the new season, same canonical team
            new_mapping = TeamSourceMapping(
                id=uuid4(),
                canonical_team_id=fallback_mapping.canonical_team_id,
                source=source,
                external_id=external_id,
                season=season,
                provider_team_name=provider_name,
                provider_team_name_normalized=normalized_name,
            )
            await self.repository.save_mapping(new_mapping)

            team = await self.repository.get_by_id(
                fallback_mapping.canonical_team_id
            )

            if team is not None:
                logger.info(
                    "team_season_mapping_created",
                    slug=team.slug,
                    source=source,
                    external_id=external_id,
                    season=season,
                )
                # Check naming drift against the fallback mapping
                await self._handle_naming_drift(
                    fallback_mapping, provider_name, normalized_name
                )
                # Check for ambiguous teams
                await self._check_ambiguous_team(
                    team, source, external_id, normalized_name, country
                )
                return team

        # Step 3: No mapping at all — create new CanonicalTeam + mapping
        return await self._create_new_team(
            source, external_id, season, provider_name, normalized_name, country
        )

    async def _create_new_team(
        self,
        source: str,
        external_id: str,
        season: int,
        provider_name: str,
        normalized_name: str,
        country: str,
    ) -> CanonicalTeam:
        """Crea un nuevo CanonicalTeam y su primer TeamSourceMapping."""
        slug = self._generate_slug(provider_name, country)

        team = CanonicalTeam(
            id=uuid4(),
            slug=slug,
            display_name=provider_name,
            country=country,
            is_active=True,
        )
        await self.repository.save(team)

        mapping = TeamSourceMapping(
            id=uuid4(),
            canonical_team_id=team.id,
            source=source,
            external_id=external_id,
            season=season,
            provider_team_name=provider_name,
            provider_team_name_normalized=normalized_name,
        )
        await self.repository.save_mapping(mapping)

        # Check for ambiguous teams after creation
        await self._check_ambiguous_team(
            team, source, external_id, normalized_name, country
        )

        logger.info(
            "team_created",
            slug=team.slug,
            source=source,
            external_id=external_id,
            season=season,
            country=country,
        )

        return team

    async def _handle_naming_drift(
        self,
        mapping: TeamSourceMapping,
        provider_name: str,
        normalized_name: str,
    ) -> None:
        """Detecta y maneja cambios de nombre del proveedor.

        Si provider_team_name cambió, actualiza el mapping y crea un alias
        con el nombre anterior.
        """
        if mapping.provider_team_name == provider_name:
            return

        old_name = mapping.provider_team_name
        old_normalized = mapping.provider_team_name_normalized

        # Update the mapping with the new provider name
        await self.repository.update_mapping_provider_name(
            mapping.id, provider_name, normalized_name
        )

        # Create alias for the old name
        alias = TeamAlias(
            id=uuid4(),
            canonical_team_id=mapping.canonical_team_id,
            alias_name=old_name,
            alias_name_normalized=old_normalized,
            source=mapping.source,
        )
        await self.repository.save_alias(alias)

        team = await self.repository.get_by_id(mapping.canonical_team_id)
        slug = team.slug if team else "unknown"

        logger.info(
            "team_name_drift",
            slug=slug,
            old_name=old_name,
            new_name=provider_name,
            source=mapping.source,
            external_id=mapping.external_id,
            season=mapping.season,
        )

    async def _check_ambiguous_team(
        self,
        team: CanonicalTeam,
        source: str,
        external_id: str,
        normalized_name: str,
        country: str,
    ) -> None:
        """Detecta equipos ambiguos: diferente external_id pero mismo nombre
        normalizado + país. Flagea para review manual, NO auto-merge.
        """
        existing_alias = await self.repository.find_alias_by_normalized(
            normalized_name
        )

        if existing_alias is not None and existing_alias.canonical_team_id != team.id:
            logger.warning(
                "ambiguous_team_detected",
                normalized_name=normalized_name,
                country=country,
                current_team_id=str(team.id),
                conflicting_team_id=str(existing_alias.canonical_team_id),
                source=source,
                external_id=external_id,
            )

    def _generate_slug(self, name: str, country: str) -> str:
        """Genera un slug único para el equipo basado en nombre y país."""
        raw = f"{name}-{country}"
        # Normalize, lowercase, replace non-alphanumeric with hyphens
        normalized = normalize_name(raw).lower()
        slug = ""
        for char in normalized:
            if char.isalnum():
                slug += char
            elif char == " " or char == "-":
                if slug and slug[-1] != "-":
                    slug += "-"
            # skip other characters
        # Strip leading/trailing hyphens
        return slug.strip("-")
