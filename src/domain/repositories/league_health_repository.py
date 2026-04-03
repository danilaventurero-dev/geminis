"""
LeagueHealthRepository — Interface para persistencia de evaluaciones de salud de ligas.

Capa: Domain (abstract base class, sin dependencias de infraestructura).

Define el contrato para operaciones sobre league_health_evaluations
y actualización de league_state en canonical_leagues.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from src.domain.models.canonical_identity import CanonicalLeague
from src.domain.models.league_lifecycle import HealthEvaluation, LeagueState


class LeagueHealthRepository(ABC):
    """Interface para persistencia de evaluaciones de salud de ligas."""

    @abstractmethod
    async def get_evaluable_leagues(self) -> List[CanonicalLeague]:
        """Get all canonical leagues with league_state != 'disabled'."""
        ...

    @abstractmethod
    async def get_last_evaluation(
        self, league_id: UUID
    ) -> Optional[HealthEvaluation]:
        """Get the most recent evaluation for a league."""
        ...

    @abstractmethod
    async def save_evaluation(self, evaluation: HealthEvaluation) -> None:
        """Persist a health evaluation record."""
        ...

    @abstractmethod
    async def update_league_state(
        self, league_id: UUID, new_state: LeagueState
    ) -> None:
        """Update the league_state column on canonical_leagues."""
        ...

    @abstractmethod
    async def get_evaluation_history(
        self, league_id: UUID, limit: int = 20
    ) -> List[HealthEvaluation]:
        """Get evaluation history for a league, ordered by date descending."""
        ...
