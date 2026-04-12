"""
Unit tests for LeagueResolutionService.

Verifies resolution strategy, naming drift detection, and resolve_by_name fallback.

Requirements: 1.3, 2.3, 2.4, 2.5, 3.2, 3.4, 6.1, 6.2, 6.3
"""

from datetime import datetime
from typing import Dict, List, Optional, Tuple
from uuid import UUID, uuid4

import pytest

from src.domain.models.canonical_identity import (
    CanonicalLeague,
    LeagueAlias,
    LeagueSourceMapping,
)
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)
from src.domain.services.league_resolution_service import LeagueResolutionService


# --- In-memory repository for testing ---


class InMemoryCanonicalLeagueRepository(CanonicalLeagueRepository):
    """In-memory implementation for unit testing."""

    def __init__(self):
        self.leagues: Dict[UUID, CanonicalLeague] = {}
        self.mappings: List[LeagueSourceMapping] = []
        self.aliases: List[LeagueAlias] = []

    async def get_by_id(self, league_id: UUID) -> Optional[CanonicalLeague]:
        return self.leagues.get(league_id)

    async def get_by_slug(self, slug: str) -> Optional[CanonicalLeague]:
        for league in self.leagues.values():
            if league.slug == slug:
                return league
        return None

    async def get_active_leagues(self) -> List[CanonicalLeague]:
        return [l for l in self.leagues.values() if l.is_active]

    async def find_by_display_name(self, display_name: str) -> Optional[CanonicalLeague]:
        for league in self.leagues.values():
            if league.display_name == display_name:
                return league
        return None

    async def save(self, league: CanonicalLeague) -> None:
        self.leagues[league.id] = league

    async def update_current_season(self, league_id: UUID, season: int) -> None:
        old = self.leagues[league_id]
        self.leagues[league_id] = CanonicalLeague(
            id=old.id, slug=old.slug, display_name=old.display_name,
            country=old.country, season_type=old.season_type,
            current_season=season,
            provider_current_season=old.provider_current_season,
            season_last_checked_at=old.season_last_checked_at,
            competition_type=old.competition_type, team_type=old.team_type,
            importance=old.importance, is_active=old.is_active,
        )

    async def update_provider_season(
        self, league_id: UUID, provider_season: int, checked_at: datetime
    ) -> None:
        old = self.leagues[league_id]
        self.leagues[league_id] = CanonicalLeague(
            id=old.id, slug=old.slug, display_name=old.display_name,
            country=old.country, season_type=old.season_type,
            current_season=old.current_season,
            provider_current_season=provider_season,
            season_last_checked_at=checked_at,
            competition_type=old.competition_type, team_type=old.team_type,
            importance=old.importance, is_active=old.is_active,
        )

    async def find_mapping(
        self, source: str, external_id: int, season: int
    ) -> Optional[LeagueSourceMapping]:
        for m in self.mappings:
            if m.source == source and m.external_id == external_id and m.season == season:
                return m
        return None

    async def find_mapping_any_season(
        self, source: str, external_id: int
    ) -> Optional[LeagueSourceMapping]:
        for m in self.mappings:
            if m.source == source and m.external_id == external_id:
                return m
        return None

    async def save_mapping(self, mapping: LeagueSourceMapping) -> None:
        self.mappings.append(mapping)

    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str
    ) -> None:
        for i, m in enumerate(self.mappings):
            if m.id == mapping_id:
                self.mappings[i] = LeagueSourceMapping(
                    id=m.id, canonical_league_id=m.canonical_league_id,
                    source=m.source, external_id=m.external_id,
                    season=m.season, provider_league_name=new_name,
                    last_reconciled_at=m.last_reconciled_at,
                )
                return

    async def update_mapping_reconciled_at(
        self, mapping_id: UUID, reconciled_at: datetime
    ) -> None:
        for i, m in enumerate(self.mappings):
            if m.id == mapping_id:
                self.mappings[i] = LeagueSourceMapping(
                    id=m.id, canonical_league_id=m.canonical_league_id,
                    source=m.source, external_id=m.external_id,
                    season=m.season, provider_league_name=m.provider_league_name,
                    last_reconciled_at=reconciled_at,
                )
                return

    async def find_alias(self, alias_name: str) -> Optional[LeagueAlias]:
        for a in self.aliases:
            if a.alias_name == alias_name:
                return a
        return None

    async def save_alias(self, alias: LeagueAlias) -> None:
        self.aliases.append(alias)

    async def get_latest_mapping_for_league(
        self, canonical_league_id: UUID
    ) -> Optional[LeagueSourceMapping]:
        matches = [m for m in self.mappings if m.canonical_league_id == canonical_league_id]
        if not matches:
            return None
        return max(matches, key=lambda m: m.season)

    async def get_aliases_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueAlias]:
        return [a for a in self.aliases if a.canonical_league_id == canonical_league_id]

    async def get_mappings_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueSourceMapping]:
        return [m for m in self.mappings if m.canonical_league_id == canonical_league_id]


# --- Fixtures ---


def _make_league(
    league_id: Optional[UUID] = None,
    slug: str = "chile-primera-division",
    display_name: str = "Primera División Chile",
    country: str = "Chile",
    season_type: str = "calendar",
    current_season: int = 2025,
) -> CanonicalLeague:
    return CanonicalLeague(
        id=league_id or uuid4(),
        slug=slug,
        display_name=display_name,
        country=country,
        season_type=season_type,
        current_season=current_season,
        provider_current_season=None,
        season_last_checked_at=None,
        competition_type="league",
        team_type="club",
        importance="high",
        is_active=True,
    )


def _make_mapping(
    canonical_league_id: UUID,
    source: str = "api_football",
    external_id: int = 265,
    season: int = 2025,
    provider_league_name: str = "Primera División",
) -> LeagueSourceMapping:
    return LeagueSourceMapping(
        id=uuid4(),
        canonical_league_id=canonical_league_id,
        source=source,
        external_id=external_id,
        season=season,
        provider_league_name=provider_league_name,
        last_reconciled_at=None,
    )


@pytest.fixture
def repo():
    return InMemoryCanonicalLeagueRepository()


@pytest.fixture
def service(repo):
    return LeagueResolutionService(repo)


# --- Tests: resolve() ---


@pytest.mark.asyncio
async def test_resolve_exact_mapping(repo, service):
    """Resolves league when exact (source, external_id, season) mapping exists."""
    league = _make_league()
    await repo.save(league)
    mapping = _make_mapping(league.id, season=2025)
    await repo.save_mapping(mapping)

    result = await service.resolve("api_football", 265, 2025, "Primera División")

    assert result is not None
    assert result.id == league.id


@pytest.mark.asyncio
async def test_resolve_fallback_creates_new_mapping(repo, service):
    """Creates new mapping when only a different season exists."""
    league = _make_league(current_season=2024)
    await repo.save(league)
    mapping = _make_mapping(league.id, season=2024)
    await repo.save_mapping(mapping)

    result = await service.resolve("api_football", 265, 2025, "Primera División")

    assert result is not None
    assert result.id == league.id
    # Verify new mapping was created
    new_mapping = await repo.find_mapping("api_football", 265, 2025)
    assert new_mapping is not None
    assert new_mapping.canonical_league_id == league.id
    assert new_mapping.season == 2025


@pytest.mark.asyncio
async def test_resolve_fallback_updates_current_season(repo, service):
    """Updates current_season when creating mapping for a new season."""
    league = _make_league(current_season=2024)
    await repo.save(league)
    mapping = _make_mapping(league.id, season=2024)
    await repo.save_mapping(mapping)

    await service.resolve("api_football", 265, 2025, "Primera División")

    updated_league = await repo.get_by_id(league.id)
    assert updated_league.current_season == 2025


@pytest.mark.asyncio
async def test_resolve_not_found_returns_none(repo, service):
    """Returns None when no mapping exists for the source/external_id."""
    result = await service.resolve("api_football", 999, 2025, "Unknown League")

    assert result is None


@pytest.mark.asyncio
async def test_resolve_same_season_no_current_season_update(repo, service):
    """Does not update current_season when fallback season matches."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    mapping = _make_mapping(league.id, season=2024)
    await repo.save_mapping(mapping)

    await service.resolve("api_football", 265, 2025, "Primera División")

    updated_league = await repo.get_by_id(league.id)
    assert updated_league.current_season == 2025


# --- Tests: naming drift ---


@pytest.mark.asyncio
async def test_naming_drift_updates_mapping_and_creates_alias(repo, service):
    """Detects naming drift: updates mapping name and creates alias for old name."""
    league = _make_league()
    await repo.save(league)
    mapping = _make_mapping(league.id, provider_league_name="Primera División")
    await repo.save_mapping(mapping)

    result = await service.resolve(
        "api_football", 265, 2025, "Primera División Chile"
    )

    assert result is not None
    # Mapping should have new name
    updated_mapping = await repo.find_mapping("api_football", 265, 2025)
    assert updated_mapping.provider_league_name == "Primera División Chile"
    # Alias should exist for old name
    alias = await repo.find_alias("Primera División")
    assert alias is not None
    assert alias.canonical_league_id == league.id


@pytest.mark.asyncio
async def test_no_drift_when_name_unchanged(repo, service):
    """No alias created when provider name hasn't changed."""
    league = _make_league()
    await repo.save(league)
    mapping = _make_mapping(league.id, provider_league_name="Primera División")
    await repo.save_mapping(mapping)

    await service.resolve("api_football", 265, 2025, "Primera División")

    assert len(repo.aliases) == 0


# --- Tests: resolve_by_name() ---


@pytest.mark.asyncio
async def test_resolve_by_name_display_name(repo, service):
    """Resolves by display_name."""
    league = _make_league(display_name="Primera División Chile")
    await repo.save(league)

    result = await service.resolve_by_name("Primera División Chile")

    assert result is not None
    assert result.id == league.id


@pytest.mark.asyncio
async def test_resolve_by_name_alias(repo, service):
    """Resolves by alias when display_name doesn't match."""
    league = _make_league(display_name="Primera División Chile")
    await repo.save(league)
    alias = LeagueAlias(
        id=uuid4(),
        canonical_league_id=league.id,
        alias_name="Primera División",
        source="migration",
    )
    await repo.save_alias(alias)

    result = await service.resolve_by_name("Primera División")

    assert result is not None
    assert result.id == league.id


@pytest.mark.asyncio
async def test_resolve_by_name_not_found(repo, service):
    """Returns None when name is neither display_name nor alias."""
    result = await service.resolve_by_name("Nonexistent League")

    assert result is None
