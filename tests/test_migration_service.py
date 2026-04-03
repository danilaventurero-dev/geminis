"""
Unit tests for MigrationService (league portion).

Tests the migration pipeline: grouping leagues by external_id,
creating CanonicalLeague + LeagueSourceMapping + LeagueAlias,
migrating league_mapping, and backfilling matches.

Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6
"""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

from src.application.sync.migration_service import (
    MigrationService,
    MigrationStats,
    TeamMigrationStats,
    _generate_slug,
)
from src.domain.models.canonical_identity import (
    CanonicalLeague,
    CanonicalTeam,
    LeagueAlias,
    LeagueSourceMapping,
    TeamAlias,
    TeamSourceMapping,
)
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)
from src.domain.repositories.canonical_team_repository import (
    CanonicalTeamRepository,
)


# --- In-memory repository ---


class InMemoryLeagueRepo(CanonicalLeagueRepository):
    """Minimal in-memory repo for migration tests."""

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

    async def find_by_display_name(self, display_name: str) -> Optional[CanonicalLeague]:
        for l in self.leagues.values():
            if l.display_name == display_name:
                return l
        return None

    async def save(self, league: CanonicalLeague) -> None:
        self.leagues[league.id] = league

    async def update_current_season(self, league_id: UUID, season: int) -> None:
        pass

    async def update_provider_season(self, league_id: UUID, provider_season: int, checked_at: datetime) -> None:
        pass

    async def get_latest_mapping_for_league(self, canonical_league_id: UUID) -> Optional[LeagueSourceMapping]:
        matches = [m for m in self.mappings if m.canonical_league_id == canonical_league_id]
        return max(matches, key=lambda m: m.season) if matches else None

    async def find_mapping(self, source: str, external_id: int, season: int) -> Optional[LeagueSourceMapping]:
        for m in self.mappings:
            if m.source == source and m.external_id == external_id and m.season == season:
                return m
        return None

    async def find_mapping_any_season(self, source: str, external_id: int) -> Optional[LeagueSourceMapping]:
        for m in self.mappings:
            if m.source == source and m.external_id == external_id:
                return m
        return None

    async def save_mapping(self, mapping: LeagueSourceMapping) -> None:
        self.mappings.append(mapping)

    async def update_mapping_provider_name(self, mapping_id: UUID, new_name: str) -> None:
        pass

    async def update_mapping_reconciled_at(self, mapping_id: UUID, reconciled_at: datetime) -> None:
        pass

    async def find_alias(self, alias_name: str) -> Optional[LeagueAlias]:
        for a in self.aliases:
            if a.alias_name == alias_name:
                return a
        return None

    async def save_alias(self, alias: LeagueAlias) -> None:
        # Enforce unique alias_name like the real DB
        for a in self.aliases:
            if a.alias_name == alias.alias_name:
                return  # ON CONFLICT DO NOTHING
        self.aliases.append(alias)

    async def get_aliases_for_league(self, canonical_league_id: UUID) -> List[LeagueAlias]:
        return [a for a in self.aliases if a.canonical_league_id == canonical_league_id]


# --- Mock DatabaseManager ---


class FakeResult:
    """Fake SQLAlchemy result object."""

    def __init__(self, rows, rowcount=0):
        self._rows = rows
        self.rowcount = rowcount

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def scalar(self):
        if self._rows and self._rows[0]:
            val = self._rows[0][0] if isinstance(self._rows[0], (list, tuple)) else self._rows[0]
            return int(val) if isinstance(val, (int, float)) else val
        return 0


class FakeSession:
    """Fake async session that returns preconfigured results."""

    def __init__(self, query_results: Dict[str, FakeResult]):
        self._query_results = query_results
        self._default = FakeResult([], 0)

    async def execute(self, stmt, params=None):
        query_str = str(stmt.text) if hasattr(stmt, "text") else str(stmt)
        # Match by substring in the query — try longest key first for specificity
        sorted_keys = sorted(self._query_results.keys(), key=len, reverse=True)
        for key in sorted_keys:
            if key in query_str:
                return self._query_results[key]
        return self._default

    async def commit(self):
        pass


def make_mock_db(query_results: Dict[str, FakeResult]):
    """Create a mock DatabaseManager with preconfigured query results."""
    db = MagicMock()
    session = FakeSession(query_results)

    @asynccontextmanager
    async def _get_session():
        yield session

    db._get_session = _get_session
    return db


# --- Slug generation tests ---


def test_generate_slug_basic():
    assert _generate_slug("Premier League", "England") == "premier-league-england"


def test_generate_slug_accents():
    assert _generate_slug("Primera División", "Chile") == "primera-division-chile"


def test_generate_slug_special_chars():
    assert _generate_slug("Ligue 1", "France") == "ligue-1-france"


# --- Migration tests ---


@pytest.mark.asyncio
async def test_migrate_leagues_creates_canonical_and_mappings():
    """Leagues with same external_id across seasons produce one CanonicalLeague."""
    # Two seasons for external_id=265 (Chile Primera División)
    league_rows = [
        # (external_id, season, name, country, competition_type, team_type, importance, is_sandbox)
        (265, 2026, "Primera División Chile", "Chile", "league", "club", "high", False),
        (265, 2025, "Primera División", "Chile", "league", "club", "high", False),
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches": FakeResult([]),  # no match aliases
        "information_schema.tables": FakeResult([(False,)]),  # no league_mapping
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    stats = await service.execute()

    # One canonical league created
    assert stats.canonical_leagues_created == 1
    # Two source mappings (one per season)
    assert stats.source_mappings_created == 2
    # Verify the canonical league
    assert len(repo.leagues) == 1
    league = list(repo.leagues.values())[0]
    assert league.display_name == "Primera División Chile"
    assert league.country == "Chile"
    assert league.current_season == 2026
    assert league.season_type == "calendar"  # 265 is in CALENDAR_LEAGUES
    assert league.is_active is True
    # Verify mappings
    assert len(repo.mappings) == 2
    seasons = {m.season for m in repo.mappings}
    assert seasons == {2025, 2026}
    # All mappings point to same canonical
    assert all(m.canonical_league_id == league.id for m in repo.mappings)


@pytest.mark.asyncio
async def test_migrate_creates_aliases_from_matches():
    """Match league_names that differ from display_name become aliases."""
    ext_id = 39
    league_rows = [
        (ext_id, 2025, "Premier League", "England", "league", "club", "high", False),
    ]

    # Matches have a different league_name
    match_alias_rows = [
        ("Premier League", ext_id),
        ("English Premier League", ext_id),  # differs from display_name
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches": FakeResult(match_alias_rows),
        "information_schema.tables": FakeResult([(False,)]),
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    stats = await service.execute()

    # One alias for "English Premier League" (not for "Premier League" which matches display_name)
    assert stats.aliases_created == 1
    assert len(repo.aliases) == 1
    assert repo.aliases[0].alias_name == "English Premier League"
    assert repo.aliases[0].source == "migration"


@pytest.mark.asyncio
async def test_migrate_league_mapping_table():
    """Legacy league_mapping entries become aliases when name differs."""
    ext_id = 128
    league_rows = [
        (ext_id, 2025, "Liga Profesional Argentina", "Argentina", "league", "club", "high", False),
    ]

    league_mapping_rows = [
        ("Liga Argentina", ext_id),  # differs from display_name
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches\n": FakeResult([]),  # no match aliases
        "information_schema.tables": FakeResult([(True,)]),  # league_mapping exists
        "FROM league_mapping": FakeResult(league_mapping_rows),
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    stats = await service.execute()

    assert stats.league_mapping_migrated == 1
    assert stats.aliases_created == 1
    assert repo.aliases[0].alias_name == "Liga Argentina"


@pytest.mark.asyncio
async def test_backfill_matches():
    """Backfill updates matches and reports unresolvable count."""
    league_rows = [
        (39, 2025, "Premier League", "England", "league", "club", "high", False),
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches": FakeResult([]),
        "information_schema.tables": FakeResult([(False,)]),
        "SET canonical_league_id = lsm": FakeResult([], rowcount=150),
        "canonical_league_id IS NULL": FakeResult([(3,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    stats = await service.execute()

    assert stats.matches_backfilled == 150
    assert stats.unresolvable_matches == 3


@pytest.mark.asyncio
async def test_empty_leagues_table():
    """Migration handles empty leagues table gracefully."""
    query_results = {
        "FROM leagues": FakeResult([]),
        "FROM matches": FakeResult([]),
        "information_schema.tables": FakeResult([(False,)]),
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    stats = await service.execute()

    assert stats.canonical_leagues_created == 0
    assert stats.source_mappings_created == 0
    assert stats.aliases_created == 0


@pytest.mark.asyncio
async def test_multiple_external_ids_create_separate_canonicals():
    """Different external_ids produce separate CanonicalLeagues."""
    league_rows = [
        (39, 2025, "Premier League", "England", "league", "club", "high", False),
        (140, 2025, "La Liga", "Spain", "league", "club", "high", False),
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches": FakeResult([]),
        "information_schema.tables": FakeResult([(False,)]),
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    stats = await service.execute()

    assert stats.canonical_leagues_created == 2
    slugs = {l.slug for l in repo.leagues.values()}
    assert "premier-league-england" in slugs
    assert "la-liga-spain" in slugs


@pytest.mark.asyncio
async def test_cross_year_season_type_for_non_calendar_league():
    """Non-CALENDAR_LEAGUES external_ids get season_type='cross_year'."""
    league_rows = [
        (39, 2025, "Premier League", "England", "league", "club", "high", False),
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches": FakeResult([]),
        "information_schema.tables": FakeResult([(False,)]),
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()
    service = MigrationService(db, repo)

    await service.execute()

    league = list(repo.leagues.values())[0]
    assert league.season_type == "cross_year"


@pytest.mark.asyncio
async def test_error_in_one_group_does_not_block_others():
    """An error processing one external_id group doesn't stop the migration."""
    league_rows = [
        (39, 2025, "Premier League", "England", "league", "club", "high", False),
        (140, 2025, "La Liga", "Spain", "league", "club", "high", False),
    ]

    query_results = {
        "FROM leagues": FakeResult(league_rows),
        "FROM matches": FakeResult([]),
        "information_schema.tables": FakeResult([(False,)]),
        "SET canonical_league_id": FakeResult([], rowcount=0),
        "canonical_league_id IS NULL": FakeResult([(0,)]),
    }

    db = make_mock_db(query_results)
    repo = InMemoryLeagueRepo()

    # Make save fail for the first league only
    call_count = 0
    original_save = repo.save

    async def failing_save(league):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("Simulated DB error")
        await original_save(league)

    repo.save = failing_save
    service = MigrationService(db, repo)

    stats = await service.execute()

    # One succeeded, one failed
    assert stats.canonical_leagues_created == 1
    assert stats.errors == 1


# --- In-memory team repository ---


class InMemoryTeamRepo(CanonicalTeamRepository):
    """Minimal in-memory repo for team migration tests."""

    def __init__(self):
        self.teams: Dict[UUID, CanonicalTeam] = {}
        self.mappings: List[TeamSourceMapping] = []
        self.aliases: List[TeamAlias] = []

    async def get_by_id(self, team_id: UUID) -> Optional[CanonicalTeam]:
        return self.teams.get(team_id)

    async def get_by_slug(self, slug: str) -> Optional[CanonicalTeam]:
        for t in self.teams.values():
            if t.slug == slug:
                return t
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
        pass

    async def find_alias_by_normalized(
        self, normalized_name: str
    ) -> Optional[TeamAlias]:
        for a in self.aliases:
            if a.alias_name_normalized == normalized_name:
                return a
        return None

    async def save_alias(self, alias: TeamAlias) -> None:
        for a in self.aliases:
            if a.alias_name_normalized == alias.alias_name_normalized:
                return  # ON CONFLICT DO NOTHING
        self.aliases.append(alias)


# --- Team migration tests ---


@pytest.mark.asyncio
async def test_team_migration_requires_team_repo():
    """execute_team_migration raises if team_repo is None."""
    db = make_mock_db({})
    league_repo = InMemoryLeagueRepo()
    service = MigrationService(db, league_repo, team_repo=None)

    with pytest.raises(RuntimeError, match="team_repo is required"):
        await service.execute_team_migration()


@pytest.mark.asyncio
async def test_migrate_teams_creates_canonical_and_mappings():
    """Teams with same external_id across seasons produce one CanonicalTeam."""
    team_id_2025 = uuid4()
    team_id_2026 = uuid4()

    # team_external_mappings rows:
    # (internal_team_id, source, external_id, team_name, team_name_normalized, season)
    team_rows = [
        (team_id_2026, "api_football", "2283", "Colo-Colo", "COLO-COLO", 2026),
        (team_id_2025, "api_football", "2283", "Colo-Colo", "COLO-COLO", 2025),
    ]

    query_results = {
        "FROM team_external_mappings": FakeResult(team_rows),
        # Country resolution: matches → leagues
        "JOIN leagues l ON m.league_id": FakeResult([("Chile",)]),
        # Match team_id updates
        "SET home_team_id": FakeResult([], rowcount=10),
        "SET away_team_id": FakeResult([], rowcount=8),
        # Unresolvable check
        "NOT EXISTS": FakeResult([(0,)]),
        # Team aliases from matches
        "canonical_teams ct ON ct.id": FakeResult([]),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.canonical_teams_created == 1
    assert stats.source_mappings_created == 2
    assert len(team_repo.teams) == 1

    team = list(team_repo.teams.values())[0]
    assert team.display_name == "Colo-Colo"
    assert team.country == "Chile"
    assert team.slug == "colo-colo-chile"
    assert team.is_active is True

    # Two mappings, both pointing to same canonical
    assert len(team_repo.mappings) == 2
    seasons = {m.season for m in team_repo.mappings}
    assert seasons == {2025, 2026}
    assert all(m.canonical_team_id == team.id for m in team_repo.mappings)


@pytest.mark.asyncio
async def test_migrate_teams_different_external_ids_create_separate():
    """Different external_ids produce separate CanonicalTeams."""
    tid1 = uuid4()
    tid2 = uuid4()

    team_rows = [
        (tid1, "api_football", "2283", "Colo-Colo", "COLO-COLO", 2025),
        (tid2, "api_football", "2285", "Universidad de Chile", "UNIVERSIDAD DE CHILE", 2025),
    ]

    query_results = {
        "FROM team_external_mappings": FakeResult(team_rows),
        "JOIN leagues l ON m.league_id": FakeResult([("Chile",)]),
        "SET home_team_id": FakeResult([], rowcount=0),
        "SET away_team_id": FakeResult([], rowcount=0),
        "NOT EXISTS": FakeResult([(0,)]),
        "canonical_teams ct ON ct.id": FakeResult([]),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.canonical_teams_created == 2
    assert stats.source_mappings_created == 2
    slugs = {t.slug for t in team_repo.teams.values()}
    assert "colo-colo-chile" in slugs
    assert "universidad-de-chile-chile" in slugs


@pytest.mark.asyncio
async def test_migrate_teams_empty_table():
    """Migration handles empty team_external_mappings gracefully."""
    query_results = {
        "FROM team_external_mappings": FakeResult([]),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.canonical_teams_created == 0
    assert stats.source_mappings_created == 0


@pytest.mark.asyncio
async def test_migrate_teams_unknown_country_fallback():
    """Teams without matches fall back to 'Unknown' country."""
    tid = uuid4()

    team_rows = [
        (tid, "api_football", "9999", "Mystery FC", "MYSTERY FC", 2025),
    ]

    query_results = {
        "FROM team_external_mappings": FakeResult(team_rows),
        # No matches found for country resolution
        "JOIN leagues l ON m.league_id": FakeResult([]),
        "SET home_team_id": FakeResult([], rowcount=0),
        "SET away_team_id": FakeResult([], rowcount=0),
        "NOT EXISTS": FakeResult([(0,)]),
        "canonical_teams ct ON ct.id": FakeResult([]),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.canonical_teams_created == 1
    team = list(team_repo.teams.values())[0]
    assert team.country == "Unknown"
    assert team.slug == "mystery-fc-unknown"


@pytest.mark.asyncio
async def test_migrate_teams_updates_match_ids():
    """Match team_ids are updated and stats reflect the counts."""
    tid = uuid4()

    team_rows = [
        (tid, "api_football", "100", "Team A", "TEAM A", 2025),
    ]

    query_results = {
        "FROM team_external_mappings": FakeResult(team_rows),
        "JOIN leagues l ON m.league_id": FakeResult([("England",)]),
        "SET home_team_id = tsm.canonical_team_id": FakeResult([], rowcount=50),
        "SET away_team_id = tsm.canonical_team_id": FakeResult([], rowcount=45),
        "NOT EXISTS": FakeResult([(2,)]),
        "canonical_teams ct ON ct.id = names.team_id": FakeResult([]),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.matches_updated == 95
    assert stats.unresolvable_records == 2


@pytest.mark.asyncio
async def test_migrate_teams_creates_aliases():
    """Team names in matches that differ from display_name become aliases."""
    tid = uuid4()
    canonical_id = uuid4()

    team_rows = [
        (tid, "api_football", "100", "Arsenal FC", "ARSENAL FC", 2025),
    ]

    # Alias rows: (name_val, canonical_team_id, display_name)
    alias_rows = [
        ("Arsenal", canonical_id, "Arsenal FC"),
    ]

    query_results = {
        "FROM team_external_mappings": FakeResult(team_rows),
        "JOIN leagues l ON m.league_id": FakeResult([("England",)]),
        "SET home_team_id": FakeResult([], rowcount=0),
        "SET away_team_id": FakeResult([], rowcount=0),
        "NOT EXISTS": FakeResult([(0,)]),
        "canonical_teams ct ON ct.id": FakeResult(alias_rows),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.aliases_created == 1
    assert len(team_repo.aliases) == 1
    assert team_repo.aliases[0].alias_name == "Arsenal"
    assert team_repo.aliases[0].source == "migration"


@pytest.mark.asyncio
async def test_migrate_teams_error_in_one_group_continues():
    """An error in one team group doesn't block others."""
    tid1 = uuid4()
    tid2 = uuid4()

    team_rows = [
        (tid1, "api_football", "100", "Team A", "TEAM A", 2025),
        (tid2, "api_football", "200", "Team B", "TEAM B", 2025),
    ]

    query_results = {
        "FROM team_external_mappings": FakeResult(team_rows),
        "JOIN leagues l ON m.league_id": FakeResult([("England",)]),
        "SET home_team_id": FakeResult([], rowcount=0),
        "SET away_team_id": FakeResult([], rowcount=0),
        "NOT EXISTS": FakeResult([(0,)]),
        "canonical_teams ct ON ct.id": FakeResult([]),
    }

    db = make_mock_db(query_results)
    league_repo = InMemoryLeagueRepo()
    team_repo = InMemoryTeamRepo()

    # Make save fail for the first team only
    call_count = 0
    original_save = team_repo.save

    async def failing_save(team):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("Simulated DB error")
        await original_save(team)

    team_repo.save = failing_save
    service = MigrationService(db, league_repo, team_repo)

    stats = await service.execute_team_migration()

    assert stats.canonical_teams_created == 1
    assert stats.errors == 1
