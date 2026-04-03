"""
CanonicalTeamRepository — Interface para persistencia de identidad canónica de equipos.

Capa: Domain (abstract base class, sin dependencias de infraestructura).

Define el contrato para operaciones CRUD sobre CanonicalTeam,
TeamSourceMapping y TeamAlias.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from src.domain.models.canonical_identity import (
    CanonicalTeam,
    TeamAlias,
    TeamSourceMapping,
)


class CanonicalTeamRepository(ABC):
    """Interface para persistencia de identidad canónica de equipos."""

    @abstractmethod
    async def get_by_id(self, team_id: UUID) -> Optional[CanonicalTeam]:
        ...

    @abstractmethod
    async def get_by_slug(self, slug: str) -> Optional[CanonicalTeam]:
        ...

    @abstractmethod
    async def save(self, team: CanonicalTeam) -> None:
        ...

    # --- Source Mappings ---

    @abstractmethod
    async def find_mapping(
        self, source: str, external_id: str, season: int
    ) -> Optional[TeamSourceMapping]:
        ...

    @abstractmethod
    async def find_mapping_any_season(
        self, source: str, external_id: str
    ) -> Optional[TeamSourceMapping]:
        ...

    @abstractmethod
    async def save_mapping(self, mapping: TeamSourceMapping) -> None:
        ...

    @abstractmethod
    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str, new_normalized: str
    ) -> None:
        ...

    # --- Aliases ---

    @abstractmethod
    async def find_alias_by_normalized(
        self, normalized_name: str
    ) -> Optional[TeamAlias]:
        ...

    @abstractmethod
    async def save_alias(self, alias: TeamAlias) -> None:
        ...
