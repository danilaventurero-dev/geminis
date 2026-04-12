"""
CanonicalLeagueRepositoryImpl — PostgreSQL implementation.

Implementa CanonicalLeagueRepository usando raw SQL con text()
y el patrón DatabaseManager._get_session().

Tablas: canonical_leagues, league_source_mappings, league_aliases.
Requisitos: 8.3
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy import text

from src.database_manager import DatabaseManager
from src.domain.models.canonical_identity import (
    CanonicalLeague,
    LeagueAlias,
    LeagueSourceMapping,
)
from src.domain.repositories.canonical_league_repository import (
    CanonicalLeagueRepository,
)


class CanonicalLeagueRepositoryImpl(CanonicalLeagueRepository):
    """PostgreSQL implementation of CanonicalLeagueRepository."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_league(row) -> CanonicalLeague:
        from src.domain.models.league_lifecycle import LeagueState
        return CanonicalLeague(
            id=row[0],
            slug=row[1],
            display_name=row[2],
            country=row[3],
            season_type=row[4],
            current_season=row[5],
            provider_current_season=row[6],
            season_last_checked_at=row[7],
            competition_type=row[8],
            team_type=row[9],
            importance=row[10],
            is_active=row[11],
            league_state=LeagueState(row[12]) if len(row) > 12 and row[12] else LeagueState.ACTIVE,
        )

    @staticmethod
    def _row_to_mapping(row) -> LeagueSourceMapping:
        return LeagueSourceMapping(
            id=row[0],
            canonical_league_id=row[1],
            source=row[2],
            external_id=row[3],
            season=row[4],
            provider_league_name=row[5],
            last_reconciled_at=row[6],
        )

    @staticmethod
    def _row_to_alias(row) -> LeagueAlias:
        return LeagueAlias(
            id=row[0],
            canonical_league_id=row[1],
            alias_name=row[2],
            source=row[3],
        )

    # ------------------------------------------------------------------
    # Canonical League CRUD
    # ------------------------------------------------------------------

    _LEAGUE_COLS = """
        id, slug, display_name, country, season_type,
        current_season, provider_current_season, season_last_checked_at,
        competition_type, team_type, importance, is_active, league_state
    """

    async def get_by_id(self, league_id: UUID) -> Optional[CanonicalLeague]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"SELECT {self._LEAGUE_COLS} FROM canonical_leagues WHERE id = :id"),
                {"id": str(league_id)},
            )
            row = result.fetchone()
            return self._row_to_league(row) if row else None

    async def get_by_slug(self, slug: str) -> Optional[CanonicalLeague]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"SELECT {self._LEAGUE_COLS} FROM canonical_leagues WHERE slug = :slug"),
                {"slug": slug},
            )
            row = result.fetchone()
            return self._row_to_league(row) if row else None

    async def get_active_leagues(self) -> List[CanonicalLeague]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._LEAGUE_COLS}
                    FROM canonical_leagues
                    WHERE is_active = true
                    ORDER BY display_name
                """),
            )
            return [self._row_to_league(row) for row in result.fetchall()]

    async def find_by_display_name(self, display_name: str) -> Optional[CanonicalLeague]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"SELECT {self._LEAGUE_COLS} FROM canonical_leagues WHERE display_name = :name"),
                {"name": display_name},
            )
            row = result.fetchone()
            return self._row_to_league(row) if row else None

    async def save(self, league: CanonicalLeague) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO canonical_leagues (
                        id, slug, display_name, country, season_type,
                        current_season, provider_current_season,
                        season_last_checked_at, competition_type,
                        team_type, importance, is_active, league_state
                    ) VALUES (
                        :id, :slug, :display_name, :country, :season_type,
                        :current_season, :provider_current_season,
                        :season_last_checked_at, :competition_type,
                        :team_type, :importance, :is_active, :league_state
                    )
                    ON CONFLICT (slug) DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        country = EXCLUDED.country,
                        season_type = EXCLUDED.season_type,
                        current_season = EXCLUDED.current_season,
                        provider_current_season = EXCLUDED.provider_current_season,
                        season_last_checked_at = EXCLUDED.season_last_checked_at,
                        competition_type = EXCLUDED.competition_type,
                        team_type = EXCLUDED.team_type,
                        importance = EXCLUDED.importance,
                        is_active = EXCLUDED.is_active,
                        league_state = EXCLUDED.league_state,
                        updated_at = NOW()
                """),
                {
                    "id": str(league.id),
                    "slug": league.slug,
                    "display_name": league.display_name,
                    "country": league.country,
                    "season_type": league.season_type,
                    "current_season": league.current_season,
                    "provider_current_season": league.provider_current_season,
                    "season_last_checked_at": league.season_last_checked_at,
                    "competition_type": league.competition_type,
                    "team_type": league.team_type,
                    "importance": league.importance,
                    "is_active": league.is_active,
                    "league_state": league.league_state.value,
                },
            )
            await session.commit()

    async def update_current_season(self, league_id: UUID, season: int) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE canonical_leagues
                    SET current_season = :season, updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": str(league_id), "season": season},
            )
            await session.commit()

    async def update_provider_season(
        self, league_id: UUID, provider_season: int, checked_at: datetime
    ) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE canonical_leagues
                    SET provider_current_season = :provider_season,
                        season_last_checked_at = :checked_at,
                        updated_at = NOW()
                    WHERE id = :id
                """),
                {
                    "id": str(league_id),
                    "provider_season": provider_season,
                    "checked_at": checked_at,
                },
            )
            await session.commit()

    async def set_active(self, league_id: UUID, is_active: bool) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE canonical_leagues
                    SET is_active = :is_active, updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": str(league_id), "is_active": is_active},
            )
            await session.commit()

    # ------------------------------------------------------------------
    # Source Mappings
    # ------------------------------------------------------------------

    _MAPPING_COLS = """
        id, canonical_league_id, source, external_id,
        season, provider_league_name, last_reconciled_at
    """

    async def get_latest_mapping_for_league(
        self, canonical_league_id: UUID
    ) -> Optional[LeagueSourceMapping]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._MAPPING_COLS}
                    FROM league_source_mappings
                    WHERE canonical_league_id = :canonical_league_id
                    ORDER BY season DESC
                    LIMIT 1
                """),
                {"canonical_league_id": str(canonical_league_id)},
            )
            row = result.fetchone()
            return self._row_to_mapping(row) if row else None

    async def find_mapping(
        self, source: str, external_id: int, season: int
    ) -> Optional[LeagueSourceMapping]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._MAPPING_COLS}
                    FROM league_source_mappings
                    WHERE source = :source
                      AND external_id = :external_id
                      AND season = :season
                """),
                {"source": source, "external_id": external_id, "season": season},
            )
            row = result.fetchone()
            return self._row_to_mapping(row) if row else None

    async def find_mapping_any_season(
        self, source: str, external_id: int
    ) -> Optional[LeagueSourceMapping]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._MAPPING_COLS}
                    FROM league_source_mappings
                    WHERE source = :source
                      AND external_id = :external_id
                    ORDER BY season DESC
                    LIMIT 1
                """),
                {"source": source, "external_id": external_id},
            )
            row = result.fetchone()
            return self._row_to_mapping(row) if row else None

    async def save_mapping(self, mapping: LeagueSourceMapping) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO league_source_mappings (
                        id, canonical_league_id, source, external_id,
                        season, provider_league_name, last_reconciled_at
                    ) VALUES (
                        :id, :canonical_league_id, :source, :external_id,
                        :season, :provider_league_name, :last_reconciled_at
                    )
                    ON CONFLICT (source, external_id, season) DO UPDATE SET
                        canonical_league_id = EXCLUDED.canonical_league_id,
                        provider_league_name = EXCLUDED.provider_league_name,
                        last_reconciled_at = EXCLUDED.last_reconciled_at,
                        updated_at = NOW()
                """),
                {
                    "id": str(mapping.id),
                    "canonical_league_id": str(mapping.canonical_league_id),
                    "source": mapping.source,
                    "external_id": mapping.external_id,
                    "season": mapping.season,
                    "provider_league_name": mapping.provider_league_name,
                    "last_reconciled_at": mapping.last_reconciled_at,
                },
            )
            await session.commit()

    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str
    ) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE league_source_mappings
                    SET provider_league_name = :new_name, updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": str(mapping_id), "new_name": new_name},
            )
            await session.commit()

    async def update_mapping_reconciled_at(
        self, mapping_id: UUID, reconciled_at: datetime
    ) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE league_source_mappings
                    SET last_reconciled_at = :reconciled_at, updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": str(mapping_id), "reconciled_at": reconciled_at},
            )
            await session.commit()

    # ------------------------------------------------------------------
    # Aliases
    # ------------------------------------------------------------------

    _ALIAS_COLS = "id, canonical_league_id, alias_name, source"

    async def find_alias(self, alias_name: str) -> Optional[LeagueAlias]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._ALIAS_COLS}
                    FROM league_aliases
                    WHERE alias_name = :alias_name
                """),
                {"alias_name": alias_name},
            )
            row = result.fetchone()
            return self._row_to_alias(row) if row else None

    async def save_alias(self, alias: LeagueAlias) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO league_aliases (
                        id, canonical_league_id, alias_name, source
                    ) VALUES (
                        :id, :canonical_league_id, :alias_name, :source
                    )
                    ON CONFLICT (alias_name) DO NOTHING
                """),
                {
                    "id": str(alias.id),
                    "canonical_league_id": str(alias.canonical_league_id),
                    "alias_name": alias.alias_name,
                    "source": alias.source,
                },
            )
            await session.commit()

    async def get_aliases_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueAlias]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._ALIAS_COLS}
                    FROM league_aliases
                    WHERE canonical_league_id = :canonical_league_id
                    ORDER BY alias_name
                """),
                {"canonical_league_id": str(canonical_league_id)},
            )
            return [self._row_to_alias(row) for row in result.fetchall()]

    async def get_mappings_for_league(
        self, canonical_league_id: UUID
    ) -> List[LeagueSourceMapping]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._MAPPING_COLS}
                    FROM league_source_mappings
                    WHERE canonical_league_id = :canonical_league_id
                    ORDER BY season DESC
                """),
                {"canonical_league_id": str(canonical_league_id)},
            )
            return [self._row_to_mapping(row) for row in result.fetchall()]
