"""
MigrationService — Migra datos existentes al modelo canónico.

Capa: Application (use case). Orquesta lectura de tablas legacy
y escritura al modelo canónico via repositorios.

Liga (execute):
1. Agrupar leagues por external_id → crear CanonicalLeague por grupo
2. Crear LeagueSourceMapping por cada (external_id, season)
3. Crear LeagueAlias desde league_names distintos en matches
4. Migrar league_mapping → aliases
5. Backfill matches.canonical_league_id

Equipos (execute_team_migration):
1. Agrupar team_external_mappings por external_id → crear CanonicalTeam por grupo
2. Crear TeamSourceMapping por cada (external_id, season)
3. Actualizar matches.home_team_id / away_team_id → canonical_teams.id
4. Crear TeamAlias desde nombres distintos en matches

Requisitos: 4.1-4.6, 12.1-12.3, 12.5, 11.4
"""

import asyncio
import os
import re
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import structlog
from sqlalchemy import text

from src.database_manager import DatabaseManager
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
from src.name_normalizer import normalize_name
from src.season_utils import CALENDAR_LEAGUES

logger = structlog.get_logger(__name__)

SOURCE = "api_football"


@dataclass
class MigrationStats:
    """Estadísticas de la migración de ligas."""

    canonical_leagues_created: int = 0
    source_mappings_created: int = 0
    aliases_created: int = 0
    matches_backfilled: int = 0
    league_mapping_migrated: int = 0
    unresolvable_matches: int = 0
    errors: int = 0


@dataclass
class TeamMigrationStats:
    """Estadísticas de la migración de equipos."""

    canonical_teams_created: int = 0
    source_mappings_created: int = 0
    aliases_created: int = 0
    matches_updated: int = 0
    unresolvable_records: int = 0
    errors: int = 0


def _generate_slug(name: str, country: str) -> str:
    """Generate a URL-friendly slug from league name and country.

    Examples:
        >>> _generate_slug("Primera División", "Chile")
        'primera-division-chile'
        >>> _generate_slug("Premier League", "England")
        'premier-league-england'
    """
    import unicodedata

    raw = f"{name}-{country}"
    # Remove accents
    nfd = unicodedata.normalize("NFD", raw)
    without_accents = "".join(
        ch for ch in nfd if unicodedata.category(ch) != "Mn"
    )
    # Lowercase, replace non-alphanumeric with hyphens, collapse multiples
    slug = re.sub(r"[^a-z0-9]+", "-", without_accents.lower()).strip("-")
    return slug


class MigrationService:
    """Migra datos existentes al modelo canónico (ligas y equipos)."""

    def __init__(
        self,
        db: DatabaseManager,
        league_repo: CanonicalLeagueRepository,
        team_repo: Optional[CanonicalTeamRepository] = None,
    ):
        self.db = db
        self.league_repo = league_repo
        self.team_repo = team_repo

    async def execute(self) -> MigrationStats:
        """Run the full league migration pipeline.

        Returns:
            MigrationStats with counts of created/migrated records.
        """
        stats = MigrationStats()

        logger.info("migration_started")

        # Step 1+2: Create CanonicalLeagues and LeagueSourceMappings
        ext_to_canonical = await self._migrate_leagues(stats)

        # Step 3: Create LeagueAliases from distinct match league_names
        await self._create_aliases_from_matches(ext_to_canonical, stats)

        # Step 4: Migrate legacy league_mapping table
        await self._migrate_league_mapping(ext_to_canonical, stats)

        # Step 5: Backfill matches.canonical_league_id
        await self._backfill_matches(stats)

        logger.info(
            "migration_complete",
            canonical_leagues=stats.canonical_leagues_created,
            source_mappings=stats.source_mappings_created,
            aliases=stats.aliases_created,
            matches_backfilled=stats.matches_backfilled,
            league_mapping_migrated=stats.league_mapping_migrated,
            unresolvable=stats.unresolvable_matches,
            errors=stats.errors,
        )

        return stats

    # ------------------------------------------------------------------
    # Step 1+2: Leagues → CanonicalLeague + LeagueSourceMapping
    # ------------------------------------------------------------------

    async def _migrate_leagues(
        self, stats: MigrationStats
    ) -> Dict[int, UUID]:
        """Group leagues by external_id, create canonical + mappings.

        Returns:
            Mapping of external_id → canonical_league_id.
        """
        ext_to_canonical: Dict[int, UUID] = {}

        async with self.db._get_session() as session:
            # Get all leagues grouped by external_id, ordered by season DESC
            # so the first row per group is the most recent season.
            result = await session.execute(
                text("""
                    SELECT
                        external_id, season, name, country,
                        competition_type, team_type, importance,
                        COALESCE(is_sandbox, false) AS is_sandbox
                    FROM leagues
                    ORDER BY external_id, season DESC
                """)
            )
            rows = result.fetchall()

        if not rows:
            logger.warning("migration_no_leagues_found")
            return ext_to_canonical

        # Group rows by external_id
        groups: Dict[int, List] = {}
        for row in rows:
            ext_id = row[0]
            if ext_id not in groups:
                groups[ext_id] = []
            groups[ext_id].append(row)

        logger.info(
            "migration_leagues_grouped",
            total_rows=len(rows),
            distinct_external_ids=len(groups),
        )

        for ext_id, group_rows in groups.items():
            try:
                await self._create_canonical_from_group(
                    ext_id, group_rows, ext_to_canonical, stats
                )
            except Exception as exc:
                stats.errors += 1
                logger.error(
                    "migration_league_error",
                    external_id=ext_id,
                    error=str(exc),
                    error_type=type(exc).__name__,
                )

        return ext_to_canonical

    async def _create_canonical_from_group(
        self,
        ext_id: int,
        group_rows: List,
        ext_to_canonical: Dict[int, UUID],
        stats: MigrationStats,
    ) -> None:
        """Create one CanonicalLeague + N LeagueSourceMappings for a group."""
        # Most recent row (first, since ordered by season DESC)
        latest = group_rows[0]
        name = latest[2]
        country = latest[3]
        competition_type = latest[4]
        team_type = latest[5]
        importance = latest[6]

        # Max season across all rows in the group
        max_season = max(r[1] for r in group_rows)

        slug = _generate_slug(name, country)
        season_type = "calendar" if ext_id in CALENDAR_LEAGUES else "cross_year"

        canonical_id = uuid4()

        canonical = CanonicalLeague(
            id=canonical_id,
            slug=slug,
            display_name=name,
            country=country,
            season_type=season_type,
            current_season=max_season,
            provider_current_season=None,
            season_last_checked_at=None,
            competition_type=competition_type,
            team_type=team_type,
            importance=importance,
            is_active=True,
        )

        # Save via repository (upsert on slug)
        await self.league_repo.save(canonical)
        stats.canonical_leagues_created += 1
        ext_to_canonical[ext_id] = canonical_id

        logger.info(
            "migration_canonical_created",
            slug=slug,
            external_id=ext_id,
            seasons=len(group_rows),
            current_season=max_season,
        )

        # Create one LeagueSourceMapping per (external_id, season)
        for row in group_rows:
            season = row[1]
            provider_name = row[2]

            mapping = LeagueSourceMapping(
                id=uuid4(),
                canonical_league_id=canonical_id,
                source=SOURCE,
                external_id=ext_id,
                season=season,
                provider_league_name=provider_name,
                last_reconciled_at=None,
            )
            await self.league_repo.save_mapping(mapping)
            stats.source_mappings_created += 1

    # ------------------------------------------------------------------
    # Step 3: Aliases from distinct match league_names
    # ------------------------------------------------------------------

    async def _create_aliases_from_matches(
        self,
        ext_to_canonical: Dict[int, UUID],
        stats: MigrationStats,
    ) -> None:
        """Create LeagueAlias for match league_names that differ from display_name."""
        async with self.db._get_session() as session:
            # Get distinct (league_name, external_id) pairs from matches → leagues
            result = await session.execute(
                text("""
                    SELECT DISTINCT m.league_name, l.external_id
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE m.league_name IS NOT NULL
                """)
            )
            rows = result.fetchall()

        if not rows:
            logger.info("migration_no_match_aliases_found")
            return

        # Build a set of display_names per canonical league for comparison
        display_names: Dict[UUID, str] = {}
        for ext_id, canonical_id in ext_to_canonical.items():
            league = await self.league_repo.get_by_id(canonical_id)
            if league:
                display_names[canonical_id] = league.display_name

        for row in rows:
            league_name = row[0]
            ext_id = row[1]

            canonical_id = ext_to_canonical.get(ext_id)
            if canonical_id is None:
                continue

            display_name = display_names.get(canonical_id, "")
            if league_name == display_name:
                continue

            # Check if alias already exists
            existing = await self.league_repo.find_alias(league_name)
            if existing is not None:
                continue

            alias = LeagueAlias(
                id=uuid4(),
                canonical_league_id=canonical_id,
                alias_name=league_name,
                source="migration",
            )
            try:
                await self.league_repo.save_alias(alias)
                stats.aliases_created += 1
                logger.debug(
                    "migration_alias_created",
                    alias=league_name,
                    canonical_id=str(canonical_id),
                )
            except Exception as exc:
                logger.warning(
                    "migration_alias_conflict",
                    alias=league_name,
                    error=str(exc),
                )

    # ------------------------------------------------------------------
    # Step 4: Migrate legacy league_mapping table
    # ------------------------------------------------------------------

    async def _migrate_league_mapping(
        self,
        ext_to_canonical: Dict[int, UUID],
        stats: MigrationStats,
    ) -> None:
        """Migrate league_mapping entries to LeagueAlias records."""
        # Check if league_mapping table exists
        async with self.db._get_session() as session:
            table_check = await session.execute(
                text("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_name = 'league_mapping'
                    )
                """)
            )
            exists = table_check.scalar()

        if not exists:
            logger.info("migration_league_mapping_table_not_found")
            return

        async with self.db._get_session() as session:
            result = await session.execute(
                text("""
                    SELECT lm.canonical_league_name, l.external_id
                    FROM league_mapping lm
                    JOIN leagues l ON lm.league_id = l.id
                """)
            )
            rows = result.fetchall()

        if not rows:
            logger.info("migration_no_league_mapping_entries")
            return

        for row in rows:
            canonical_name = row[0]
            ext_id = row[1]

            canonical_id = ext_to_canonical.get(ext_id)
            if canonical_id is None:
                logger.warning(
                    "migration_league_mapping_unresolvable",
                    canonical_name=canonical_name,
                    external_id=ext_id,
                )
                continue

            # Get the display_name to check if alias is needed
            league = await self.league_repo.get_by_id(canonical_id)
            if league and canonical_name == league.display_name:
                stats.league_mapping_migrated += 1
                continue

            # Check if alias already exists
            existing = await self.league_repo.find_alias(canonical_name)
            if existing is not None:
                stats.league_mapping_migrated += 1
                continue

            alias = LeagueAlias(
                id=uuid4(),
                canonical_league_id=canonical_id,
                alias_name=canonical_name,
                source="migration",
            )
            try:
                await self.league_repo.save_alias(alias)
                stats.aliases_created += 1
                stats.league_mapping_migrated += 1
                logger.debug(
                    "migration_league_mapping_alias",
                    alias=canonical_name,
                    canonical_id=str(canonical_id),
                )
            except Exception as exc:
                logger.warning(
                    "migration_league_mapping_alias_conflict",
                    alias=canonical_name,
                    error=str(exc),
                )
                stats.league_mapping_migrated += 1

    # ------------------------------------------------------------------
    # Step 5: Backfill matches.canonical_league_id
    # ------------------------------------------------------------------

    async def _backfill_matches(self, stats: MigrationStats) -> None:
        """Backfill matches.canonical_league_id via leagues → source mappings."""
        async with self.db._get_session() as session:
            # Single UPDATE joining matches → leagues → league_source_mappings
            result = await session.execute(
                text("""
                    UPDATE matches m
                    SET canonical_league_id = lsm.canonical_league_id
                    FROM leagues l
                    JOIN league_source_mappings lsm
                        ON lsm.external_id = l.external_id
                        AND lsm.season = l.season
                        AND lsm.source = :source
                    WHERE m.league_id = l.id
                      AND m.canonical_league_id IS NULL
                """),
                {"source": SOURCE},
            )
            backfilled = result.rowcount or 0
            stats.matches_backfilled = backfilled

            # Count remaining unresolvable
            unresolved = await session.execute(
                text("""
                    SELECT COUNT(*)
                    FROM matches
                    WHERE canonical_league_id IS NULL
                """)
            )
            stats.unresolvable_matches = unresolved.scalar() or 0

            await session.commit()

        if stats.unresolvable_matches > 0:
            logger.warning(
                "migration_unresolvable_matches",
                count=stats.unresolvable_matches,
            )
        else:
            logger.info(
                "migration_backfill_complete",
                backfilled=backfilled,
            )

    # ==================================================================
    # Team Migration
    # ==================================================================

    async def execute_team_migration(self) -> TeamMigrationStats:
        """Run the full team migration pipeline.

        Requires team_repo to be set on __init__.

        Returns:
            TeamMigrationStats with counts of created/migrated records.
        """
        if self.team_repo is None:
            raise RuntimeError(
                "team_repo is required for team migration. "
                "Pass a CanonicalTeamRepository to MigrationService.__init__."
            )

        stats = TeamMigrationStats()
        logger.info("team_migration_started")

        # Step 1+2: Create CanonicalTeams and TeamSourceMappings
        old_to_canonical = await self._migrate_teams(stats)

        # Step 3: Update matches.home_team_id / away_team_id
        await self._update_match_team_ids(old_to_canonical, stats)

        # Step 4: Create TeamAliases from distinct team names in matches
        await self._create_team_aliases_from_matches(old_to_canonical, stats)

        logger.info(
            "team_migration_complete",
            canonical_teams=stats.canonical_teams_created,
            source_mappings=stats.source_mappings_created,
            aliases=stats.aliases_created,
            matches_updated=stats.matches_updated,
            unresolvable=stats.unresolvable_records,
            errors=stats.errors,
        )

        return stats

    # ------------------------------------------------------------------
    # Team Step 1+2: team_external_mappings → CanonicalTeam + TeamSourceMapping
    # ------------------------------------------------------------------

    async def _migrate_teams(
        self, stats: TeamMigrationStats
    ) -> Dict[UUID, UUID]:
        """Group team_external_mappings by external_id, create canonical + mappings.

        Returns:
            Mapping of old internal_team_id → canonical_team_id.
        """
        old_to_canonical: Dict[UUID, UUID] = {}

        async with self.db._get_session() as session:
            # Get all team_external_mappings grouped by external_id,
            # ordered by season DESC so first row per group is most recent.
            result = await session.execute(
                text("""
                    SELECT
                        internal_team_id, source, external_id,
                        team_name, team_name_normalized, season
                    FROM team_external_mappings
                    WHERE source = 'api_football'
                      AND external_id ~ '^[0-9]+$'
                    ORDER BY external_id, season DESC
                """)
            )
            rows = result.fetchall()

        if not rows:
            logger.warning("team_migration_no_mappings_found")
            return old_to_canonical

        # Group rows by external_id
        groups: Dict[str, List] = {}
        for row in rows:
            ext_id = row[2]
            if ext_id not in groups:
                groups[ext_id] = []
            groups[ext_id].append(row)

        logger.info(
            "team_migration_grouped",
            total_rows=len(rows),
            distinct_external_ids=len(groups),
        )

        for ext_id, group_rows in groups.items():
            try:
                await self._create_canonical_team_from_group(
                    ext_id, group_rows, old_to_canonical, stats
                )
            except Exception as exc:
                stats.errors += 1
                logger.error(
                    "team_migration_error",
                    external_id=ext_id,
                    error=str(exc),
                    error_type=type(exc).__name__,
                )

        return old_to_canonical

    async def _create_canonical_team_from_group(
        self,
        ext_id: str,
        group_rows: List,
        old_to_canonical: Dict[UUID, UUID],
        stats: TeamMigrationStats,
    ) -> None:
        """Create one CanonicalTeam + N TeamSourceMappings for a group."""
        # Most recent row (first, since ordered by season DESC)
        latest = group_rows[0]
        team_name = latest[3]
        team_name_normalized = latest[4]

        # Resolve country from matches via any internal_team_id in this group
        country = await self._resolve_team_country(group_rows)

        slug = _generate_slug(team_name, country)
        canonical_id = uuid4()

        canonical = CanonicalTeam(
            id=canonical_id,
            slug=slug,
            display_name=team_name,
            country=country,
            is_active=True,
        )

        await self.team_repo.save(canonical)
        stats.canonical_teams_created += 1

        logger.info(
            "team_migration_canonical_created",
            slug=slug,
            external_id=ext_id,
            seasons=len(group_rows),
        )

        # Create one TeamSourceMapping per (external_id, season)
        # and build old_internal_team_id → canonical_team_id mapping
        for row in group_rows:
            internal_team_id = row[0]
            source = row[1]
            season = row[5]
            provider_name = row[3]
            provider_normalized = row[4]

            mapping = TeamSourceMapping(
                id=uuid4(),
                canonical_team_id=canonical_id,
                source=source,
                external_id=ext_id,
                season=season,
                provider_team_name=provider_name,
                provider_team_name_normalized=provider_normalized,
            )
            await self.team_repo.save_mapping(mapping)
            stats.source_mappings_created += 1

            # Map old UUID → canonical UUID
            old_to_canonical[internal_team_id] = canonical_id

    async def _resolve_team_country(self, group_rows: List) -> str:
        """Resolve country for a team by looking at matches it played in.

        Falls back to 'Unknown' if no match is found.
        """
        # Collect all internal_team_ids from the group
        internal_ids = [str(row[0]) for row in group_rows]

        async with self.db._get_session() as session:
            # Try to find country from leagues via matches
            result = await session.execute(
                text("""
                    SELECT DISTINCT l.country
                    FROM matches m
                    JOIN leagues l ON m.league_id = l.id
                    WHERE m.home_team_id = ANY(:ids)
                       OR m.away_team_id = ANY(:ids)
                    LIMIT 1
                """),
                {"ids": internal_ids},
            )
            row = result.fetchone()

        if row and row[0]:
            return row[0]

        logger.debug(
            "team_migration_country_unknown",
            external_id=group_rows[0][2],
            team_name=group_rows[0][3],
        )
        return "Unknown"

    # ------------------------------------------------------------------
    # Team Step 3: Update matches.home_team_id / away_team_id
    # ------------------------------------------------------------------

    async def _update_match_team_ids(
        self,
        old_to_canonical: Dict[UUID, UUID],
        stats: TeamMigrationStats,
    ) -> None:
        """Update matches.home_team_id and away_team_id to canonical UUIDs."""
        if not old_to_canonical:
            logger.info("team_migration_no_mappings_to_update")
            return

        updated_total = 0

        async with self.db._get_session() as session:
            # Update home_team_id
            home_result = await session.execute(
                text("""
                    UPDATE matches m
                    SET home_team_id = tsm.canonical_team_id
                    FROM team_external_mappings tem
                    JOIN team_source_mappings tsm
                        ON tsm.source = tem.source
                        AND tsm.external_id = tem.external_id
                        AND tsm.season = tem.season
                    WHERE m.home_team_id = tem.internal_team_id
                      AND tem.source = 'api_football'
                      AND m.home_team_id != tsm.canonical_team_id
                """)
            )
            home_updated = home_result.rowcount or 0

            # Update away_team_id
            away_result = await session.execute(
                text("""
                    UPDATE matches m
                    SET away_team_id = tsm.canonical_team_id
                    FROM team_external_mappings tem
                    JOIN team_source_mappings tsm
                        ON tsm.source = tem.source
                        AND tsm.external_id = tem.external_id
                        AND tsm.season = tem.season
                    WHERE m.away_team_id = tem.internal_team_id
                      AND tem.source = 'api_football'
                      AND m.away_team_id != tsm.canonical_team_id
                """)
            )
            away_updated = away_result.rowcount or 0

            await session.commit()

        updated_total = home_updated + away_updated
        stats.matches_updated = updated_total

        # Count unresolvable (matches with team_ids not in canonical)
        async with self.db._get_session() as session:
            unresolved = await session.execute(
                text("""
                    SELECT COUNT(*)
                    FROM matches m
                    WHERE m.home_team_id IS NOT NULL
                      AND NOT EXISTS (
                          SELECT 1 FROM canonical_teams ct
                          WHERE ct.id = m.home_team_id
                      )
                """)
            )
            stats.unresolvable_records = unresolved.scalar() or 0

        logger.info(
            "team_migration_matches_updated",
            home_updated=home_updated,
            away_updated=away_updated,
            total=updated_total,
            unresolvable=stats.unresolvable_records,
        )

    # ------------------------------------------------------------------
    # Team Step 4: TeamAliases from distinct team names in matches
    # ------------------------------------------------------------------

    async def _create_team_aliases_from_matches(
        self,
        old_to_canonical: Dict[UUID, UUID],
        stats: TeamMigrationStats,
    ) -> None:
        """Create TeamAlias for match team names that differ from display_name."""
        async with self.db._get_session() as session:
            # Get distinct team names from matches that have canonical team_ids
            result = await session.execute(
                text("""
                    SELECT DISTINCT name_val, ct.id, ct.display_name
                    FROM (
                        SELECT m.home_team AS name_val, m.home_team_id AS team_id
                        FROM matches m
                        WHERE m.home_team IS NOT NULL
                        UNION
                        SELECT m.away_team AS name_val, m.away_team_id AS team_id
                        FROM matches m
                        WHERE m.away_team IS NOT NULL
                    ) names
                    JOIN canonical_teams ct ON ct.id = names.team_id
                    WHERE names.name_val != ct.display_name
                """)
            )
            rows = result.fetchall()

        if not rows:
            logger.info("team_migration_no_aliases_needed")
            return

        for row in rows:
            alias_name = row[0]
            canonical_team_id = row[1]
            display_name = row[2]

            alias_normalized = normalize_name(alias_name)

            # Skip if normalized form matches display_name normalized
            if alias_normalized == normalize_name(display_name):
                continue

            # Check if alias already exists
            existing = await self.team_repo.find_alias_by_normalized(
                alias_normalized
            )
            if existing is not None:
                continue

            alias = TeamAlias(
                id=uuid4(),
                canonical_team_id=canonical_team_id,
                alias_name=alias_name,
                alias_name_normalized=alias_normalized,
                source="migration",
            )
            try:
                await self.team_repo.save_alias(alias)
                stats.aliases_created += 1
                logger.debug(
                    "team_migration_alias_created",
                    alias=alias_name,
                    canonical_team_id=str(canonical_team_id),
                )
            except Exception as exc:
                logger.warning(
                    "team_migration_alias_conflict",
                    alias=alias_name,
                    error=str(exc),
                )



# ------------------------------------------------------------------
# Script entry point
# ------------------------------------------------------------------

async def _run_migration() -> None:
    """Run the migration as a standalone script.

    Supports flags:
        --leagues-only   Run only league migration
        --teams-only     Run only team migration
        (default)        Run both league and team migration
    """
    from dotenv import load_dotenv

    from src.config_models import DatabaseConfig
    from src.infrastructure.database.canonical_league_repository import (
        CanonicalLeagueRepositoryImpl,
    )
    from src.infrastructure.database.canonical_team_repository import (
        CanonicalTeamRepositoryImpl,
    )

    load_dotenv()

    run_leagues = "--teams-only" not in sys.argv
    run_teams = "--leagues-only" not in sys.argv

    db = DatabaseManager(
        DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=5,
        )
    )
    await db.initialize()

    try:
        league_repo = CanonicalLeagueRepositoryImpl(db)
        team_repo = CanonicalTeamRepositoryImpl(db)
        service = MigrationService(db, league_repo, team_repo)

        if run_leagues:
            league_result = await service.execute()
            print("\n=== League Migration Results ===")
            print(f"  Canonical leagues created: {league_result.canonical_leagues_created}")
            print(f"  Source mappings created:   {league_result.source_mappings_created}")
            print(f"  Aliases created:           {league_result.aliases_created}")
            print(f"  Matches backfilled:        {league_result.matches_backfilled}")
            print(f"  League mapping migrated:   {league_result.league_mapping_migrated}")
            print(f"  Unresolvable matches:      {league_result.unresolvable_matches}")
            print(f"  Errors:                    {league_result.errors}")

        if run_teams:
            team_result = await service.execute_team_migration()
            print("\n=== Team Migration Results ===")
            print(f"  Canonical teams created:   {team_result.canonical_teams_created}")
            print(f"  Source mappings created:    {team_result.source_mappings_created}")
            print(f"  Aliases created:            {team_result.aliases_created}")
            print(f"  Matches updated:            {team_result.matches_updated}")
            print(f"  Unresolvable records:       {team_result.unresolvable_records}")
            print(f"  Errors:                     {team_result.errors}")
    finally:
        await db.close()


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    ))))
    asyncio.run(_run_migration())
