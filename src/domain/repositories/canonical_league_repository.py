"""
CanonicalLeagueRepository — Interface para persistencia de identidad canónica de ligas.

Capa: Domain (abstract base class, sin dependencias de infraestructura).

Define el contrato para operaciones CRUD sobre CanonicalLeague,
LeagueSourceMapping y LeagueAlias.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from src.domain.models.canonical_identity import (
    CanonicalLeague,
    LeagueAlias,
    LeagueSourceMapping,
)


class CanonicalLeagueRepository(ABC):
    """Interface para persistencia de identidad canónica de ligas."""

    @abstractmethod
    async def get_by_id(self, league_id: UUID) -> Optional[CanonicalLeague]:
        ...

    @abstractmethod
    async def get_by_slug(self, slug: str) -> Optional[CanonicalLeague]:
        ...

    @abstractmethod
    async def get_active_leagues(self) -> List[CanonicalLeague]:
        ...

    @abstractmethod
    async def find_by_display_name(self, display_name: str) -> Optional[CanonicalLeague]:
        ...

    @abstractmethod
    async def save(self, league: CanonicalLeague) -> None:
        ...

    @abstractmethod
    async def update_current_season(self, league_id: UUID, season: int) -> None:
        ...

    @abstractmethod
    async def update_provider_season(
        self, league_id: UUID, provider_season: int, checked_at: datetime
    ) -> None:
        ...

    # --- Source Mappings ---

    @abstractmethod
    async def get_latest_mapping_for_league(
        self, canonical_league_id: UUID
    ) -> Optional[LeagueSourceMapping]:
        ...

    @abstractmethod
    async def find_mapping(
        self, source: str, external_id: int, season: int
    ) -> Optional[LeagueSourceMapping]:
        ...

    @abstractmethod
    async def find_mapping_any_season(
        self, source: str, external_id: int
    ) -> Optional[LeagueSourceMapping]:
        ...

    @abstractmethod
    async def save_mapping(self, mapping: LeagueSourceMapping) -> None:
        ...

    @abstractmethod
    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str
    ) -> None:
        ...

    @abstractmethod
    async def update_mapping_reconciled_at(
        self, mapping_id: UUID, reconciled_at: datetime
    ) -> None:
        ...

    # --- Aliases ---

    @abstractmethod
    async def find_alias(self, alias_name: str) -> Optional[LeagueAlias]:
        ...

    @abstractmethod
    async def save_alias(self, alias: LeagueAlias) -> None:
        ...

    @abstractmethod
    async def get_aliases_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueAlias]:
        ...

    @abstractmethod
    async def get_mappings_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueSourceMapping]:
        ...
