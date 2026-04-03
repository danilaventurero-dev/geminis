"""
Tests for SeasonCheckUseCase.

Validates season check logic: throttling, API querying,
discrepancy detection, and provider season updates.

Requirements: 5.5, 5.6, 5.9, 5.12
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

import pytest

from src.api_client import APIResponse
from src.application.sync.season_check_use_case import (
    SeasonCheckUseCase,
    SeasonDiscrepancy,
    THROTTLE_HOURS,
)
from src.domain.models.canonical_identity import (
    CanonicalLeague,
    LeagueAlias,
    LeagueSourceMapping,
)
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)


# --- In-memory repository ---


class InMemoryLeagueRepo(CanonicalLeagueRepository):
    """Minimal in-memory repo for season check tests."""

    def __init__(self):
        self.leagues: Dict[UUID, CanonicalLeague] = {}
        self.mappings: List[LeagueSourceMapping] = []
        self.aliases: List[LeagueAlias] = []

    async def get_by_id(self, league_id: UUID) -> Optional[CanonicalLeague]:
        return self.leagues.get(league_id)

    async def get_by_slug(self, slug: str) -> Optional[CanonicalLeague]:
        for l in self.leagues.values():
            if l.slug == slug:
                return l
        return None

    async def get_active_leagues(self) -> List[CanonicalLeague]:
        return [l for l in self.leagues.values() if l.is_active]

    async def find_by_display_name(self, name: str) -> Optional[CanonicalLeague]:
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

    async def get_latest_mapping_for_league(
        self, canonical_league_id: UUID
    ) -> Optional[LeagueSourceMapping]:
        matches = [m for m in self.mappings if m.canonical_league_id == canonical_league_id]
        if not matches:
            return None
        return max(matches, key=lambda m: m.season)

    async def find_mapping(self, source, external_id, season):
        for m in self.mappings:
            if m.source == source and m.external_id == external_id and m.season == season:
                return m
        return None

    async def find_mapping_any_season(self, source, external_id):
        for m in self.mappings:
            if m.source == source and m.external_id == external_id:
                return m
        return None

    async def save_mapping(self, mapping):
        self.mappings.append(mapping)

    async def update_mapping_provider_name(self, mapping_id, new_name):
        pass

    async def update_mapping_reconciled_at(self, mapping_id, reconciled_at):
        pass

    async def find_alias(self, alias_name):
        return None

    async def save_alias(self, alias):
        self.aliases.append(alias)

    async def get_aliases_for_league(self, canonical_league_id):
        return []


# --- Fake API client ---


class FakeAPIClient:
    """Fake API client that returns preconfigured responses."""

    def __init__(self):
        self.responses: Dict[int, Dict[str, Any]] = {}
        self.calls: List[Dict[str, Any]] = []

    def set_league_response(self, external_id: int, seasons: List[Dict]):
        """Configure the response for /leagues?id=<external_id>."""
        self.responses[external_id] = {
            "response": [{"league": {"id": external_id}, "seasons": seasons}]
        }

    def set_empty_response(self, external_id: int):
        self.responses[external_id] = {"response": []}

    def set_failure(self, external_id: int):
        self.responses[external_id] = None

    async def _make_request(self, method, endpoint, params=None):
        ext_id = int(params.get("id", 0)) if params else 0
        self.calls.append({"method": method, "endpoint": endpoint, "params": params})
        data = self.responses.get(ext_id)
        if data is None:
            return APIResponse(success=False, error="Not found")
        return APIResponse(success=True, data=data)


# --- Helpers ---


def _make_league(
    league_id: Optional[UUID] = None,
    slug: str = "chile-primera-division",
    current_season: int = 2025,
    provider_current_season: Optional[int] = None,
    season_last_checked_at: Optional[datetime] = None,
    is_active: bool = True,
) -> CanonicalLeague:
    return CanonicalLeague(
        id=league_id or uuid4(),
        slug=slug,
        display_name="Primera División Chile",
        country="Chile",
        season_type="calendar",
        current_season=current_season,
        provider_current_season=provider_current_season,
        season_last_checked_at=season_last_checked_at,
        competition_type="league",
        team_type="club",
        importance="high",
        is_active=is_active,
    )


def _make_mapping(
    canonical_league_id: UUID,
    external_id: int = 265,
    season: int = 2025,
) -> LeagueSourceMapping:
    return LeagueSourceMapping(
        id=uuid4(),
        canonical_league_id=canonical_league_id,
        source="api_football",
        external_id=external_id,
        season=season,
        provider_league_name="Primera División",
        last_reconciled_at=None,
    )


def _api_season(year: int, current: bool = False) -> Dict:
    return {"year": year, "current": current}


# --- Fixtures ---


@pytest.fixture
def repo():
    return InMemoryLeagueRepo()


@pytest.fixture
def api():
    return FakeAPIClient()


@pytest.fixture
def use_case(api, repo):
    return SeasonCheckUseCase(api=api, league_repo=repo)


# --- Tests ---


@pytest.mark.asyncio
async def test_detects_season_discrepancy(repo, api, use_case):
    """When provider season differs from DB, a discrepancy is reported."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2024), _api_season(2026, current=True)])

    result = await use_case.execute()

    assert len(result) == 1
    assert result[0].league_slug == "chile-primera-division"
    assert result[0].db_season == 2025
    assert result[0].provider_season == 2026


@pytest.mark.asyncio
async def test_no_discrepancy_when_seasons_match(repo, api, use_case):
    """When provider season matches DB, no discrepancy is reported."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2025, current=True)])

    result = await use_case.execute()

    assert len(result) == 0


@pytest.mark.asyncio
async def test_updates_provider_season_and_checked_at(repo, api, use_case):
    """After check, provider_current_season and season_last_checked_at are updated."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2025, current=True)])

    await use_case.execute()

    updated = await repo.get_by_id(league.id)
    assert updated.provider_current_season == 2025
    assert updated.season_last_checked_at is not None


@pytest.mark.asyncio
async def test_does_not_auto_update_current_season(repo, api, use_case):
    """Req 5.6: current_season is NOT modified even when provider differs."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2026, current=True)])

    await use_case.execute()

    updated = await repo.get_by_id(league.id)
    assert updated.current_season == 2025  # unchanged
    assert updated.provider_current_season == 2026


@pytest.mark.asyncio
async def test_throttle_skips_recently_checked(repo, api, use_case):
    """Req 5.12: skip API call if checked within 24 hours."""
    recent = datetime.utcnow() - timedelta(hours=1)
    league = _make_league(
        current_season=2025,
        season_last_checked_at=recent,
    )
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2026, current=True)])

    result = await use_case.execute()

    assert len(result) == 0
    assert len(api.calls) == 0  # no API call made


@pytest.mark.asyncio
async def test_throttle_allows_old_check(repo, api, use_case):
    """Leagues checked more than 24 hours ago are re-checked."""
    old = datetime.utcnow() - timedelta(hours=25)
    league = _make_league(
        current_season=2025,
        season_last_checked_at=old,
    )
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2025, current=True)])

    result = await use_case.execute()

    assert len(api.calls) == 1


@pytest.mark.asyncio
async def test_skips_inactive_leagues(repo, api, use_case):
    """Only active leagues are checked."""
    league = _make_league(is_active=False)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [_api_season(2026, current=True)])

    result = await use_case.execute()

    assert len(result) == 0
    assert len(api.calls) == 0


@pytest.mark.asyncio
async def test_skips_league_without_mapping(repo, api, use_case):
    """Leagues without source mappings are skipped gracefully."""
    league = _make_league()
    await repo.save(league)
    # No mapping added

    result = await use_case.execute()

    assert len(result) == 0
    assert len(api.calls) == 0


@pytest.mark.asyncio
async def test_fallback_to_latest_season_when_no_current(repo, api, use_case):
    """Req 5.9: fallback to most recent season by year if no current=true."""
    league = _make_league(current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_league_response(265, [
        _api_season(2023, current=False),
        _api_season(2024, current=False),
    ])

    result = await use_case.execute()

    updated = await repo.get_by_id(league.id)
    assert updated.provider_current_season == 2024


@pytest.mark.asyncio
async def test_api_failure_retains_existing_season(repo, api, use_case):
    """Req 5.9: on API failure, retain existing current_season."""
    league = _make_league(current_season=2025, provider_current_season=2025)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_failure(265)

    result = await use_case.execute()

    updated = await repo.get_by_id(league.id)
    assert updated.current_season == 2025


@pytest.mark.asyncio
async def test_empty_api_response_retains_season(repo, api, use_case):
    """When API returns empty response, retain existing season and update checked_at."""
    league = _make_league(current_season=2025, provider_current_season=2024)
    await repo.save(league)
    await repo.save_mapping(_make_mapping(league.id))
    api.set_empty_response(265)

    result = await use_case.execute()

    updated = await repo.get_by_id(league.id)
    assert updated.current_season == 2025


@pytest.mark.asyncio
async def test_multiple_leagues_checked(repo, api, use_case):
    """Multiple active leagues are all checked."""
    league1 = _make_league(slug="league-a", current_season=2025)
    league2 = _make_league(slug="league-b", current_season=2025)
    await repo.save(league1)
    await repo.save(league2)
    await repo.save_mapping(_make_mapping(league1.id, external_id=100))
    await repo.save_mapping(_make_mapping(league2.id, external_id=200))
    api.set_league_response(100, [_api_season(2025, current=True)])
    api.set_league_response(200, [_api_season(2026, current=True)])

    result = await use_case.execute()

    assert len(result) == 1
    assert result[0].league_slug == "league-b"
    assert len(api.calls) == 2
