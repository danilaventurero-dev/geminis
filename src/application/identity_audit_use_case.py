"""
IdentityAuditUseCase — Auditoría de identidad canónica.

Capa: Application (use case).

Genera reportes de salud, detecta anomalías y aplica auto-fixes
conservadores sobre la identidad canónica del sistema.
"""

from datetime import datetime, timedelta
from typing import List
from uuid import UUID

import structlog
from sqlalchemy import text

from src.database_manager import DatabaseManager
from src.domain.models.identity_audit import (
    AuditAnomaly,
    IdentityHealthReport,
    SeasonDriftEntry,
)

logger = structlog.get_logger()


class IdentityAuditUseCase:
    """Use case que ejecuta auditoría de identidad."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def generate_report(self) -> IdentityHealthReport:
        """Genera reporte completo de salud de identidad."""
        async with self.db._get_session() as session:
            # --- Leagues ---
            total_leagues = await self._count(
                session, "SELECT COUNT(*) FROM canonical_leagues"
            )
            leagues_with_mapping = await self._count(
                session,
                """SELECT COUNT(*) FROM canonical_leagues cl
                   WHERE EXISTS (
                       SELECT 1 FROM league_source_mappings lsm
                       WHERE lsm.canonical_league_id = cl.id
                   )""",
            )
            leagues_with_drift = await self._count(
                session,
                """SELECT COUNT(*) FROM canonical_leagues cl
                   WHERE cl.provider_current_season IS NOT NULL
                     AND cl.current_season != cl.provider_current_season""",
            )
            stale_leagues = await self._count(
                session,
                """SELECT COUNT(*) FROM canonical_leagues cl
                   WHERE cl.is_active = true
                     AND NOT EXISTS (
                         SELECT 1 FROM league_source_mappings lsm
                         WHERE lsm.canonical_league_id = cl.id
                           AND lsm.last_reconciled_at > :threshold
                     )""",
                {"threshold": datetime.utcnow() - timedelta(days=30)},
            )

            # --- Teams ---
            total_teams = await self._count(
                session, "SELECT COUNT(*) FROM canonical_teams"
            )
            teams_with_mapping = await self._count(
                session,
                """SELECT COUNT(*) FROM canonical_teams ct
                   WHERE EXISTS (
                       SELECT 1 FROM team_source_mappings tsm
                       WHERE tsm.canonical_team_id = ct.id
                   )""",
            )
            fragmented_teams = await self._count(
                session,
                """SELECT COUNT(*) FROM (
                       SELECT external_id, COUNT(DISTINCT internal_team_id) AS cnt
                       FROM team_external_mappings
                       WHERE source = 'api_football'
                       GROUP BY external_id
                       HAVING COUNT(DISTINCT internal_team_id) > 1
                   ) sub""",
            )

            # --- Matches ---
            total_matches = await self._count(
                session, "SELECT COUNT(*) FROM matches"
            )
            matches_with_ext_mapping = await self._count(
                session,
                """SELECT COUNT(*) FROM matches m
                   WHERE EXISTS (
                       SELECT 1 FROM match_external_mappings mem
                       WHERE mem.internal_match_id = m.id
                   )""",
            )
            matches_with_canonical = await self._count(
                session,
                "SELECT COUNT(*) FROM matches WHERE canonical_league_id IS NOT NULL",
            )
            matches_with_valid_teams = await self._count(
                session,
                """SELECT COUNT(*) FROM matches m
                   WHERE m.home_team_id IS NOT NULL
                     AND m.away_team_id IS NOT NULL
                     AND EXISTS (
                         SELECT 1 FROM canonical_teams ct WHERE ct.id = m.home_team_id
                     )
                     AND EXISTS (
                         SELECT 1 FROM canonical_teams ct WHERE ct.id = m.away_team_id
                     )""",
            )
            ghost_matches = await self._count(
                session,
                """SELECT COUNT(*) FROM matches
                   WHERE status = 'NS'
                     AND fecha < :threshold""",
                {"threshold": datetime.utcnow() - timedelta(days=7)},
            )
            name_mismatches = await self._count(
                session,
                """SELECT COUNT(*) FROM matches m
                   JOIN canonical_leagues cl ON cl.id = m.canonical_league_id
                   WHERE m.league_name != cl.display_name
                     AND NOT EXISTS (
                         SELECT 1 FROM league_aliases la
                         WHERE la.canonical_league_id = cl.id
                           AND la.alias_name = m.league_name
                     )""",
            )

        report = IdentityHealthReport(
            total_canonical_leagues=total_leagues,
            leagues_with_mapping=leagues_with_mapping,
            leagues_with_season_drift=leagues_with_drift,
            stale_leagues=stale_leagues,
            total_canonical_teams=total_teams,
            teams_with_mapping=teams_with_mapping,
            fragmented_teams=fragmented_teams,
            total_matches=total_matches,
            matches_with_external_mapping=matches_with_ext_mapping,
            matches_with_canonical_league=matches_with_canonical,
            matches_with_valid_team_ids=matches_with_valid_teams,
            ghost_matches=ghost_matches,
            league_name_mismatches=name_mismatches,
            generated_at=datetime.utcnow(),
        )

        logger.info("audit_report_generated", report=self._report_to_dict(report))
        return report

    async def detect_anomalies(self) -> List[AuditAnomaly]:
        """Detecta anomalías específicas con detalle."""
        anomalies: List[AuditAnomaly] = []

        async with self.db._get_session() as session:
            # Season drift
            result = await session.execute(
                text(
                    """SELECT cl.slug, cl.display_name,
                              cl.current_season, cl.provider_current_season
                       FROM canonical_leagues cl
                       WHERE cl.provider_current_season IS NOT NULL
                         AND cl.current_season != cl.provider_current_season"""
                )
            )
            for row in result.fetchall():
                anomalies.append(
                    AuditAnomaly(
                        category="league",
                        severity="warning",
                        description=(
                            f"Season drift: {row[0]} — DB season {row[2]}, "
                            f"provider season {row[3]}"
                        ),
                        entity_id=None,
                        auto_fixable=False,
                    )
                )

            # Fragmented teams
            result = await session.execute(
                text(
                    """SELECT external_id, COUNT(DISTINCT internal_team_id) AS cnt
                       FROM team_external_mappings
                       WHERE source = 'api_football'
                       GROUP BY external_id
                       HAVING COUNT(DISTINCT internal_team_id) > 1"""
                )
            )
            for row in result.fetchall():
                anomalies.append(
                    AuditAnomaly(
                        category="team",
                        severity="warning",
                        description=(
                            f"Fragmented team: external_id={row[0]} has "
                            f"{row[1]} distinct internal_team_ids"
                        ),
                        entity_id=None,
                        auto_fixable=False,
                    )
                )

            # Naming drift (matches with league_name != canonical display_name
            # and not a known alias)
            result = await session.execute(
                text(
                    """SELECT m.id, m.league_name, cl.display_name, cl.slug
                       FROM matches m
                       JOIN canonical_leagues cl ON cl.id = m.canonical_league_id
                       WHERE m.league_name != cl.display_name
                         AND NOT EXISTS (
                             SELECT 1 FROM league_aliases la
                             WHERE la.canonical_league_id = cl.id
                               AND la.alias_name = m.league_name
                         )
                       LIMIT 100"""
                )
            )
            for row in result.fetchall():
                anomalies.append(
                    AuditAnomaly(
                        category="match",
                        severity="warning",
                        description=(
                            f"Name mismatch: match league_name='{row[1]}' "
                            f"vs canonical='{row[2]}' ({row[3]})"
                        ),
                        entity_id=row[0],
                        auto_fixable=True,
                    )
                )

            # Orphan matches (no external mapping)
            result = await session.execute(
                text(
                    """SELECT m.id FROM matches m
                       WHERE NOT EXISTS (
                           SELECT 1 FROM match_external_mappings mem
                           WHERE mem.internal_match_id = m.id
                       )
                       LIMIT 100"""
                )
            )
            for row in result.fetchall():
                anomalies.append(
                    AuditAnomaly(
                        category="match",
                        severity="error",
                        description=f"Orphan match: no external mapping",
                        entity_id=row[0],
                        auto_fixable=False,
                    )
                )

            # Ghost matches
            result = await session.execute(
                text(
                    """SELECT id FROM matches
                       WHERE status = 'NS'
                         AND fecha < :threshold
                       LIMIT 100"""
                ),
                {"threshold": datetime.utcnow() - timedelta(days=7)},
            )
            for row in result.fetchall():
                anomalies.append(
                    AuditAnomaly(
                        category="match",
                        severity="warning",
                        description="Ghost match: NS status with fecha > 7 days ago",
                        entity_id=row[0],
                        auto_fixable=True,
                    )
                )

        logger.info("audit_anomalies_detected", count=len(anomalies))
        return anomalies

    async def auto_fix(self) -> List[str]:
        """Intenta corregir anomalías auto-fixables.

        Auto-fixes:
        - league_name mismatch → update to canonical display_name
        - ghost matches → delete NS matches with fecha > 7 days ago

        Returns:
            Lista de descripciones de fixes aplicados.
        """
        fixes: List[str] = []

        async with self.db._get_session() as session:
            # Fix 1: Update league_name to canonical display_name
            result = await session.execute(
                text(
                    """UPDATE matches m
                       SET league_name = cl.display_name
                       FROM canonical_leagues cl
                       WHERE cl.id = m.canonical_league_id
                         AND m.league_name != cl.display_name
                         AND NOT EXISTS (
                             SELECT 1 FROM league_aliases la
                             WHERE la.canonical_league_id = cl.id
                               AND la.alias_name = m.league_name
                         )"""
                )
            )
            name_fixed = result.rowcount
            if name_fixed > 0:
                fixes.append(
                    f"Updated league_name to canonical display_name on {name_fixed} matches"
                )
                logger.info("audit_fix_league_names", count=name_fixed)

            # Fix 2: Remove ghost matches (NS + fecha > 7 days ago)
            result = await session.execute(
                text(
                    """DELETE FROM matches
                       WHERE status = 'NS'
                         AND fecha < :threshold"""
                ),
                {"threshold": datetime.utcnow() - timedelta(days=7)},
            )
            ghosts_removed = result.rowcount
            if ghosts_removed > 0:
                fixes.append(f"Removed {ghosts_removed} ghost matches")
                logger.info("audit_fix_ghost_matches", count=ghosts_removed)

            await session.commit()

        if not fixes:
            fixes.append("No auto-fixable issues found")

        logger.info("audit_auto_fix_complete", fixes=fixes)
        return fixes

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    async def _count(session, query: str, params: dict = None) -> int:
        """Execute a COUNT query and return the scalar result."""
        result = await session.execute(text(query), params or {})
        row = result.fetchone()
        return row[0] if row else 0

    @staticmethod
    def _report_to_dict(report: IdentityHealthReport) -> dict:
        """Convert report to dict for structured logging."""
        return {
            "total_canonical_leagues": report.total_canonical_leagues,
            "leagues_with_mapping": report.leagues_with_mapping,
            "leagues_with_season_drift": report.leagues_with_season_drift,
            "stale_leagues": report.stale_leagues,
            "total_canonical_teams": report.total_canonical_teams,
            "teams_with_mapping": report.teams_with_mapping,
            "fragmented_teams": report.fragmented_teams,
            "total_matches": report.total_matches,
            "matches_with_external_mapping": report.matches_with_external_mapping,
            "matches_with_canonical_league": report.matches_with_canonical_league,
            "matches_with_valid_team_ids": report.matches_with_valid_team_ids,
            "ghost_matches": report.ghost_matches,
            "league_name_mismatches": report.league_name_mismatches,
        }
