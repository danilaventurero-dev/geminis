"""
CanonicalTeamRepositoryImpl — PostgreSQL implementation.

Implementa CanonicalTeamRepository usando raw SQL con text()
y el patrón DatabaseManager._get_session().

Tablas: canonical_teams, team_source_mappings, team_aliases.
Requisitos: 8.3
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import text

from src.database_manager import DatabaseManager
from src.domain.models.canonical_identity import (
    CanonicalTeam,
    TeamAlias,
    TeamSourceMapping,
)
from src.domain.repositories.canonical_team_repository import (
    CanonicalTeamRepository,
)


class CanonicalTeamRepositoryImpl(CanonicalTeamRepository):
    """PostgreSQL implementation of CanonicalTeamRepository."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_team(row) -> CanonicalTeam:
        return CanonicalTeam(
            id=row[0],
            slug=row[1],
            display_name=row[2],
            country=row[3],
            is_active=row[4],
        )

    @staticmethod
    def _row_to_mapping(row) -> TeamSourceMapping:
        return TeamSourceMapping(
            id=row[0],
            canonical_team_id=row[1],
            source=row[2],
            external_id=row[3],
            season=row[4],
            provider_team_name=row[5],
            provider_team_name_normalized=row[6],
        )

    @staticmethod
    def _row_to_alias(row) -> TeamAlias:
        return TeamAlias(
            id=row[0],
            canonical_team_id=row[1],
            alias_name=row[2],
            alias_name_normalized=row[3],
            source=row[4],
        )

    # ------------------------------------------------------------------
    # Canonical Team CRUD
    # ------------------------------------------------------------------

    _TEAM_COLS = "id, slug, display_name, country, is_active"

    async def get_by_id(self, team_id: UUID) -> Optional[CanonicalTeam]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"SELECT {self._TEAM_COLS} FROM canonical_teams WHERE id = :id"),
                {"id": str(team_id)},
            )
            row = result.fetchone()
            return self._row_to_team(row) if row else None

    async def get_by_slug(self, slug: str) -> Optional[CanonicalTeam]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"SELECT {self._TEAM_COLS} FROM canonical_teams WHERE slug = :slug"),
                {"slug": slug},
            )
            row = result.fetchone()
            return self._row_to_team(row) if row else None

    async def save(self, team: CanonicalTeam) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO canonical_teams (
                        id, slug, display_name, country, is_active
                    ) VALUES (
                        :id, :slug, :display_name, :country, :is_active
                    )
                    ON CONFLICT (slug) DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        country = EXCLUDED.country,
                        is_active = EXCLUDED.is_active,
                        updated_at = NOW()
                """),
                {
                    "id": str(team.id),
                    "slug": team.slug,
                    "display_name": team.display_name,
                    "country": team.country,
                    "is_active": team.is_active,
                },
            )
            await session.commit()

    # ------------------------------------------------------------------
    # Source Mappings
    # ------------------------------------------------------------------

    _MAPPING_COLS = """
        id, canonical_team_id, source, external_id,
        season, provider_team_name, provider_team_name_normalized
    """

    async def find_mapping(
        self, source: str, external_id: str, season: int
    ) -> Optional[TeamSourceMapping]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._MAPPING_COLS}
                    FROM team_source_mappings
                    WHERE source = :source
                      AND external_id = :external_id
                      AND season = :season
                """),
                {"source": source, "external_id": external_id, "season": season},
            )
            row = result.fetchone()
            return self._row_to_mapping(row) if row else None

    async def find_mapping_any_season(
        self, source: str, external_id: str
    ) -> Optional[TeamSourceMapping]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._MAPPING_COLS}
                    FROM team_source_mappings
                    WHERE source = :source
                      AND external_id = :external_id
                    ORDER BY season DESC
                    LIMIT 1
                """),
                {"source": source, "external_id": external_id},
            )
            row = result.fetchone()
            return self._row_to_mapping(row) if row else None

    async def save_mapping(self, mapping: TeamSourceMapping) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO team_source_mappings (
                        id, canonical_team_id, source, external_id,
                        season, provider_team_name, provider_team_name_normalized
                    ) VALUES (
                        :id, :canonical_team_id, :source, :external_id,
                        :season, :provider_team_name, :provider_team_name_normalized
                    )
                    ON CONFLICT (source, external_id, season) DO UPDATE SET
                        canonical_team_id = EXCLUDED.canonical_team_id,
                        provider_team_name = EXCLUDED.provider_team_name,
                        provider_team_name_normalized = EXCLUDED.provider_team_name_normalized,
                        updated_at = NOW()
                """),
                {
                    "id": str(mapping.id),
                    "canonical_team_id": str(mapping.canonical_team_id),
                    "source": mapping.source,
                    "external_id": mapping.external_id,
                    "season": mapping.season,
                    "provider_team_name": mapping.provider_team_name,
                    "provider_team_name_normalized": mapping.provider_team_name_normalized,
                },
            )
            await session.commit()

    async def update_mapping_provider_name(
        self, mapping_id: UUID, new_name: str, new_normalized: str
    ) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    UPDATE team_source_mappings
                    SET provider_team_name = :new_name,
                        provider_team_name_normalized = :new_normalized,
                        updated_at = NOW()
                    WHERE id = :id
                """),
                {
                    "id": str(mapping_id),
                    "new_name": new_name,
                    "new_normalized": new_normalized,
                },
            )
            await session.commit()

    # ------------------------------------------------------------------
    # Aliases
    # ------------------------------------------------------------------

    _ALIAS_COLS = "id, canonical_team_id, alias_name, alias_name_normalized, source"

    async def find_alias_by_normalized(
        self, normalized_name: str
    ) -> Optional[TeamAlias]:
        async with self.db._get_session() as session:
            result = await session.execute(
                text(f"""
                    SELECT {self._ALIAS_COLS}
                    FROM team_aliases
                    WHERE alias_name_normalized = :normalized_name
                """),
                {"normalized_name": normalized_name},
            )
            row = result.fetchone()
            return self._row_to_alias(row) if row else None

    async def save_alias(self, alias: TeamAlias) -> None:
        async with self.db._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO team_aliases (
                        id, canonical_team_id, alias_name,
                        alias_name_normalized, source
                    ) VALUES (
                        :id, :canonical_team_id, :alias_name,
                        :alias_name_normalized, :source
                    )
                    ON CONFLICT (alias_name_normalized) DO NOTHING
                """),
                {
                    "id": str(alias.id),
                    "canonical_team_id": str(alias.canonical_team_id),
                    "alias_name": alias.alias_name,
                    "alias_name_normalized": alias.alias_name_normalized,
                    "source": alias.source,
                },
            )
            await session.commit()
