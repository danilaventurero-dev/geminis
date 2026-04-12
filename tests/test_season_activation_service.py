"""
Unit tests for SeasonActivationService.

Verifies season activation, current season retrieval, and pending transition detection.
"""

from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import pytest

from src.domain.models.canonical_identity import (
    CanonicalLeague,
    LeagueSourceMapping,
)
from src.domain.models.league_lifecycle import LeagueState
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)
from src.domain.services.season_activation_service import (
    SeasonActivationService,
    PROVIDER_SOURCE,
)


class InMemoryCanonicalLeagueRepository(CanonicalLeagueRepository):
    def __init__(self):
        self.leagues: Dict[UUID, CanonicalLeague] = {}
        self.mappings: List[LeagueSourceMapping] = []
        self.aliases: List = []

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
            league_state=old.league_state,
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
            league_state=old.league_state,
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
        for i, m in enumerate(self.mappings):
            if m.source == mapping.source and m.external_id == mapping.external_id and m.season == mapping.season:
                self.mappings[i] = mapping
                return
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

    async def find_alias(self, alias_name: str) -> Optional:
        return None

    async def save_alias(self, alias) -> None:
        pass

    async def get_latest_mapping_for_league(
        self, canonical_league_id: UUID
    ) -> Optional[LeagueSourceMapping]:
        matches = [m for m in self.mappings if m.canonical_league_id == canonical_league_id]
        if not matches:
            return None
        return max(matches, key=lambda m: m.season)

    async def get_aliases_for_league(
        self, canonical_league_id: UUID
    ) -> List:
        return []

    async def get_mappings_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueSourceMapping]:
        return [m for m in self.mappings if m.canonical_league_id == canonical_league_id]


def _make_league(
    league_id: Optional[UUID] = None,
    slug: str = "premier-league",
    display_name: str = "Premier League",
    country: str = "England",
    season_type: str = "cross_year",
    current_season: int = 2024,
    provider_current_season: Optional[int] = None,
) -> CanonicalLeague:
    return CanonicalLeague(
        id=league_id or uuid4(),
        slug=slug,
        display_name=display_name,
        country=country,
        season_type=season_type,
        current_season=current_season,
        provider_current_season=provider_current_season,
        season_last_checked_at=None,
        competition_type="league",
        team_type="club",
        importance="high",
        is_active=True,
        league_state=LeagueState.ACTIVE,
    )


def _make_mapping(
    canonical_league_id: UUID,
    external_id: int = 39,
    season: int = 2024,
    provider_league_name: str = "Premier League",
) -> LeagueSourceMapping:
    return LeagueSourceMapping(
        id=uuid4(),
        canonical_league_id=canonical_league_id,
        source=PROVIDER_SOURCE,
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
    return SeasonActivationService(repo)


# --- Tests: get_current_season() ---

@pytest.mark.asyncio
async def test_get_current_season_returns_info(repo, service):
    """Returns SeasonInfo with correct data."""
    league = _make_league()
    await repo.save(league)
    mapping = _make_mapping(league.id, external_id=39, season=2024)
    await repo.save_mapping(mapping)

    result = await service.get_current_season("premier-league")

    assert result is not None
    assert result.slug == "premier-league"
    assert result.season == 2024
    assert result.season_type == "cross_year"
    assert result.external_id == 39


@pytest.mark.asyncio
async def test_get_current_season_not_found(repo, service):
    """Returns None for non-existent league."""
    result = await service.get_current_season("nonexistent-league")

    assert result is None


# --- Tests: activate_season() ---

@pytest.mark.asyncio
async def test_activate_season_creates_mapping_and_updates_current(repo, service):
    """Creates new mapping and updates current_season."""
    league = _make_league(current_season=2024)
    await repo.save(league)
    mapping = _make_mapping(league.id, external_id=39, season=2024)
    await repo.save_mapping(mapping)

    result = await service.activate_season("premier-league", season=2025, external_id=39)

    assert result.success is True
    assert result.season == 2025
    assert result.mapping_created is True

    updated_league = await repo.get_by_slug("premier-league")
    assert updated_league.current_season == 2025

    new_mapping = await repo.find_mapping(PROVIDER_SOURCE, 39, 2025)
    assert new_mapping is not None
    assert new_mapping.canonical_league_id == league.id


@pytest.mark.asyncio
async def test_activate_season_already_active_no_change(repo, service):
    """No-op when season is already current."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    mapping = _make_mapping(league.id, external_id=39, season=2025)
    await repo.save_mapping(mapping)

    result = await service.activate_season("premier-league", season=2025, external_id=39)

    assert result.success is True
    assert result.mapping_created is False
    assert "ya estaba activa" in result.message


@pytest.mark.asyncio
async def test_activate_season_idempotent(repo, service):
    """Re-activating same season is a no-op."""
    league = _make_league(current_season=2024)
    await repo.save(league)
    mapping = _make_mapping(league.id, external_id=39, season=2024)
    await repo.save_mapping(mapping)
    mapping_2025 = _make_mapping(league.id, external_id=39, season=2025)
    await repo.save_mapping(mapping_2025)
    await repo.update_current_season(league.id, 2025)

    result = await service.activate_season("premier-league", season=2025, external_id=39)

    assert result.success is True
    assert "ya estaba activa" in result.message


@pytest.mark.asyncio
async def test_activate_season_league_not_found(repo, service):
    """Returns failure for non-existent league."""
    result = await service.activate_season("nonexistent", season=2025)

    assert result.success is False
    assert "no encontrada" in result.message


@pytest.mark.asyncio
async def test_activate_season_no_external_id(repo, service):
    """Returns failure when no external_id and no existing mapping."""
    league = _make_league()
    await repo.save(league)

    result = await service.activate_season("premier-league", season=2025)

    assert result.success is False
    assert "external_id" in result.message


# --- Tests: detect_pending_transitions() ---

@pytest.mark.asyncio
async def test_detect_pending_transitions_finds_outdated_league(repo, service):
    """Detects league where provider_current_season > current_season."""
    league = _make_league(
        current_season=2024,
        provider_current_season=2025,
    )
    await repo.save(league)

    result = await service.detect_pending_transitions()

    assert len(result) == 1
    assert result[0].slug == "premier-league"
    assert result[0].current_season == 2024
    assert result[0].expected_next_season == 2025
    assert "2025/2026" in result[0].reason


@pytest.mark.asyncio
async def test_detect_pending_transitions_empty_when_up_to_date(repo, service):
    """Returns empty list when all leagues are current."""
    league = _make_league(
        current_season=2025,
        provider_current_season=2025,
    )
    await repo.save(league)

    result = await service.detect_pending_transitions()

    assert len(result) == 0


@pytest.mark.asyncio
async def test_detect_pending_transitions_skips_null_provider_season(repo, service):
    """Skips leagues with null provider_current_season."""
    league = _make_league(current_season=2024, provider_current_season=None)
    await repo.save(league)

    result = await service.detect_pending_transitions()

    assert len(result) == 0


# --- Tests: get_all_seasons() ---

@pytest.mark.asyncio
async def test_get_all_seasons_returns_all_mappings(repo, service):
    """Returns all seasons for a league."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id, external_id=39, season=2023))
    await repo.save_mapping(_make_mapping(league.id, external_id=39, season=2024))
    await repo.save_mapping(_make_mapping(league.id, external_id=39, season=2025))

    result = await service.get_all_seasons("premier-league")

    assert len(result) == 3
    seasons = [r.season for r in result]
    assert 2025 in seasons
    assert 2024 in seasons
    assert 2023 in seasons
    assert result[0].is_current is True


@pytest.mark.asyncio
async def test_get_all_seasons_empty_for_unknown_league(repo, service):
    """Returns empty list for non-existent league."""
    result = await service.get_all_seasons("unknown-league")

    assert len(result) == 0
