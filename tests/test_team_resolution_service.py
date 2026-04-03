"""
Unit tests for TeamResolutionService.

Verifies resolution strategy, naming drift detection, ambiguous team flagging,
and new team creation.

Requirements: 9.3, 9.4, 10.3, 10.4, 10.5, 11.2
"""

from typing import Dict, List, Optional
from uuid import UUID, uuid4

import pytest

from src.domain.models.canonical_identity import (
    CanonicalTeam,
    TeamAlias,
    TeamSourceMapping,
)
from src.domain.repositories.canonical_team_repository import (
    CanonicalTeamRepository,
)
from src.domain.services.team_resolution_service import TeamResolutionService


# --- In-memory repository for testing ---


class InMemoryCanonicalTeamRepository(CanonicalTeamRepository):
    """In-memory implementation for unit testing."""

    def __init__(self):
        self.teams: Dict[UUID, CanonicalTeam] = {}
        self.mappings: List[TeamSourceMapping] = []
        self.aliases: List[TeamAlias] = []

    async def get_by_id(self, team_id: UUID) -> Optional[CanonicalTeam]:
        return self.teams.get(team_id)

    async def get_by_slug(self, slug: str) -> Optional[CanonicalTeam]:
        for team in self.teams.values():
            if team.slug == slug:
                return team
        return None

    async def save(self, team: CanonicalTeam) -> None:
        self.teams[team.id] = team

    async def find_mapping(
        self, source: str, external_id: str, season: int
    ) -> Optional[TeamSourceMapping]:
        for m in self.mappings:
            if m.source == source and m.external_id == external_id and m.season == season:
                return m
        return None

    async def find_mapping_any_season(
        self, source: str, external_id: str
    ) -> Optional[TeamSourceMapping]:
        for m in self.mappings:
            if m.source == source and m.external_id == external_id:
                return m
        return None

    async def save_mapping(self, mapping: TeamSourceMapping) -> None:
        self.mappings.append(mapping)

    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str, new_normalized: str
    ) -> None:
        for i, m in enumerate(self.mappings):
            if m.id == mapping_id:
                self.mappings[i] = TeamSourceMapping(
                    id=m.id,
                    canonical_team_id=m.canonical_team_id,
                    source=m.source,
                    external_id=m.external_id,
                    season=m.season,
                    provider_team_name=new_name,
                    provider_team_name_normalized=new_normalized,
                )
                return

    async def find_alias_by_normalized(
        self, normalized_name: str
    ) -> Optional[TeamAlias]:
        for a in self.aliases:
            if a.alias_name_normalized == normalized_name:
                return a
        return None

    async def save_alias(self, alias: TeamAlias) -> None:
        self.aliases.append(alias)


# --- Fixtures ---


def _make_team(
    team_id: UUID | None = None,
    slug: str = "colo-colo-chile",
    display_name: str = "Colo-Colo",
    country: str = "Chile",
) -> CanonicalTeam:
    return CanonicalTeam(
        id=team_id or uuid4(),
        slug=slug,
        display_name=display_name,
        country=country,
        is_active=True,
    )


def _make_mapping(
    canonical_team_id: UUID,
    source: str = "api_football",
    external_id: str = "1234",
    season: int = 2025,
    provider_team_name: str = "Colo-Colo",
    provider_team_name_normalized: str = "COLO-COLO",
) -> TeamSourceMapping:
    return TeamSourceMapping(
        id=uuid4(),
        canonical_team_id=canonical_team_id,
        source=source,
        external_id=external_id,
        season=season,
        provider_team_name=provider_team_name,
        provider_team_name_normalized=provider_team_name_normalized,
    )


@pytest.fixture
def repo():
    return InMemoryCanonicalTeamRepository()


@pytest.fixture
def service(repo):
    return TeamResolutionService(repo)


# --- Tests: resolve() with exact mapping ---


@pytest.mark.asyncio
async def test_resolve_exact_mapping(repo, service):
    """Resolves team when exact (source, external_id, season) mapping exists."""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(team.id, season=2025)
    await repo.save_mapping(mapping)

    result = await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")

    assert result is not None
    assert result.id == team.id


@pytest.mark.asyncio
async def test_resolve_exact_mapping_returns_same_team(repo, service):
    """Same (source, external_id, season) always returns the same canonical team."""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(team.id, season=2025)
    await repo.save_mapping(mapping)

    result1 = await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")
    result2 = await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")

    assert result1.id == result2.id


# --- Tests: resolve() with fallback (cross-season) ---


@pytest.mark.asyncio
async def test_resolve_fallback_creates_new_mapping(repo, service):
    """Creates new mapping when only a different season exists. (Req 10.5)"""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(team.id, season=2024)
    await repo.save_mapping(mapping)

    result = await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")

    assert result is not None
    assert result.id == team.id
    # Verify new mapping was created for the new season
    new_mapping = await repo.find_mapping("api_football", "1234", 2025)
    assert new_mapping is not None
    assert new_mapping.canonical_team_id == team.id
    assert new_mapping.season == 2025


@pytest.mark.asyncio
async def test_resolve_cross_season_same_canonical_team(repo, service):
    """Resolving same external_id in different seasons yields same canonical team. (Req 9.3)"""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(team.id, season=2024)
    await repo.save_mapping(mapping)

    result_2025 = await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")
    result_2026 = await service.resolve("api_football", "1234", 2026, "Colo-Colo", "Chile")

    assert result_2025.id == team.id
    assert result_2026.id == team.id


# --- Tests: resolve() creates new team ---


@pytest.mark.asyncio
async def test_resolve_unknown_creates_new_team(repo, service):
    """Creates new CanonicalTeam + mapping when no mapping exists. (Req 10.4)"""
    result = await service.resolve(
        "api_football", "9999", 2025, "New Team FC", "Argentina"
    )

    assert result is not None
    assert result.display_name == "New Team FC"
    assert result.country == "Argentina"
    assert result.is_active is True
    # Verify mapping was created
    mapping = await repo.find_mapping("api_football", "9999", 2025)
    assert mapping is not None
    assert mapping.canonical_team_id == result.id


@pytest.mark.asyncio
async def test_resolve_always_returns_team(repo, service):
    """TeamResolutionService ALWAYS returns a CanonicalTeam, never None."""
    result = await service.resolve(
        "api_football", "5555", 2025, "Unknown FC", "Brazil"
    )

    assert result is not None
    assert isinstance(result, CanonicalTeam)


@pytest.mark.asyncio
async def test_resolve_new_team_slug_includes_country(repo, service):
    """Slug for new team includes country for uniqueness."""
    result = await service.resolve(
        "api_football", "7777", 2025, "Nacional", "Uruguay"
    )

    assert "uruguay" in result.slug
    assert "nacional" in result.slug


# --- Tests: naming drift ---


@pytest.mark.asyncio
async def test_naming_drift_updates_mapping_and_creates_alias(repo, service):
    """Detects naming drift: updates mapping name and creates alias for old name. (Req 11.2)"""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(
        team.id,
        provider_team_name="Colo Colo",
        provider_team_name_normalized="COLO COLO",
    )
    await repo.save_mapping(mapping)

    result = await service.resolve(
        "api_football", "1234", 2025, "Colo-Colo", "Chile"
    )

    assert result is not None
    assert result.id == team.id
    # Mapping should have new name
    updated_mapping = await repo.find_mapping("api_football", "1234", 2025)
    assert updated_mapping.provider_team_name == "Colo-Colo"
    # Alias should exist for old name
    assert len(repo.aliases) == 1
    assert repo.aliases[0].alias_name == "Colo Colo"
    assert repo.aliases[0].canonical_team_id == team.id


@pytest.mark.asyncio
async def test_no_drift_when_name_unchanged(repo, service):
    """No alias created when provider name hasn't changed."""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(team.id, provider_team_name="Colo-Colo")
    await repo.save_mapping(mapping)

    await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")

    assert len(repo.aliases) == 0


@pytest.mark.asyncio
async def test_naming_drift_on_fallback_mapping(repo, service):
    """Detects naming drift when resolving via fallback (different season)."""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(
        team.id,
        season=2024,
        provider_team_name="Colo Colo",
        provider_team_name_normalized="COLO COLO",
    )
    await repo.save_mapping(mapping)

    result = await service.resolve(
        "api_football", "1234", 2025, "Colo-Colo", "Chile"
    )

    assert result.id == team.id
    # Alias should exist for old name from the fallback mapping
    assert any(a.alias_name == "Colo Colo" for a in repo.aliases)


# --- Tests: ambiguous team flagging ---


@pytest.mark.asyncio
async def test_ambiguous_team_flagged_not_merged(repo, service):
    """Different external_id but same normalized name + country → flag, don't merge. (Req 9.4)"""
    # Create first team with an alias
    team1 = _make_team(slug="nacional-uruguay-1", display_name="Nacional")
    await repo.save(team1)
    mapping1 = _make_mapping(
        team1.id,
        external_id="100",
        provider_team_name="Nacional",
        provider_team_name_normalized="NACIONAL",
    )
    await repo.save_mapping(mapping1)
    # Create an alias for team1 with normalized name
    alias = TeamAlias(
        id=uuid4(),
        canonical_team_id=team1.id,
        alias_name="Nacional",
        alias_name_normalized="NACIONAL",
        source="api_football",
    )
    await repo.save_alias(alias)

    # Resolve a different external_id with same name
    result = await service.resolve(
        "api_football", "200", 2025, "Nacional", "Uruguay"
    )

    # Should create a SEPARATE canonical team, not merge
    assert result.id != team1.id
    assert result.display_name == "Nacional"
    # Both teams should exist
    assert len(repo.teams) == 2


@pytest.mark.asyncio
async def test_no_ambiguity_when_same_external_id(repo, service):
    """Same external_id across seasons is NOT ambiguous — it's the same team."""
    team = _make_team()
    await repo.save(team)
    mapping = _make_mapping(team.id, season=2024)
    await repo.save_mapping(mapping)

    result = await service.resolve("api_football", "1234", 2025, "Colo-Colo", "Chile")

    assert result.id == team.id
    # Only one team should exist
    assert len(repo.teams) == 1
