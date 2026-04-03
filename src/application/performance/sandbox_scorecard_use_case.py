"""
Use case para generación de scorecards de ligas sandbox.

Orquesta la consulta de datos (repositorio) y el cálculo de métricas
(servicio de dominio) para producir scorecards informativos.
Pertenece al dominio de performance porque es una operación de reporte.

Requisitos: 3.1, 3.5, 3.7
"""

from typing import List, Optional, Union
from uuid import UUID

import structlog

from src.domain.models.sandbox_models import ScorecardMetrics
from src.domain.services.sandbox_scorecard_service import SandboxScorecardService
from src.infrastructure.database.sandbox_repository import SandboxRepository

logger = structlog.get_logger(__name__)


class SandboxScorecardUseCase:
    """Orquesta la generación de scorecards para ligas sandbox."""

    def __init__(self, sandbox_repo: SandboxRepository):
        self.sandbox_repo = sandbox_repo

    async def get_scorecard(
        self,
        league_id: Optional[int] = None,
    ) -> Union[ScorecardMetrics, List[ScorecardMetrics]]:
        """
        Generar scorecard(s) de ligas sandbox.

        Args:
            league_id: ID externo de la liga. Si se proporciona, retorna
                       scorecard detallado de esa liga. Si es None, retorna
                       resumen de todas las ligas sandbox ordenado por
                       total_picks descendente.

        Returns:
            ScorecardMetrics para una liga, o lista ordenada para todas.
        """
        if league_id is not None:
            return await self._single_scorecard(league_id)
        return await self._all_scorecards()

    async def _single_scorecard(self, league_id: int) -> ScorecardMetrics:
        """Scorecard detallado para una liga específica."""
        league = await self.sandbox_repo.get_league_by_external_id(league_id)
        if not league:
            raise ValueError(f"Liga con external_id {league_id} no encontrada")
        if not league.get("is_sandbox"):
            raise ValueError(
                f"Liga {league['name']} (ID {league_id}) no está en sandbox"
            )

        internal_id: UUID = league["id"]

        picks = await self.sandbox_repo.get_picks_for_league(internal_id)
        total_matches, matches_with_odds = await self.sandbox_repo.get_matches_count(
            internal_id
        )

        scorecard = SandboxScorecardService.calculate_scorecard(
            picks=picks,
            total_matches=total_matches,
            matches_with_odds=matches_with_odds,
            league_name=league.get("name", ""),
            league_external_id=league.get("external_id", 0),
        )

        logger.info(
            "scorecard_generated",
            league=league["name"],
            external_id=league_id,
            total_picks=scorecard.total_picks,
            resolved_picks=scorecard.resolved_picks,
        )

        return scorecard

    async def _all_scorecards(self) -> List[ScorecardMetrics]:
        """Resumen de todas las ligas sandbox, ordenado por total_picks desc."""
        leagues = await self.sandbox_repo.get_sandbox_leagues()

        if not leagues:
            logger.info("no_sandbox_leagues_found")
            return []

        scorecards: List[ScorecardMetrics] = []

        for league in leagues:
            internal_id: UUID = league["id"]

            picks = await self.sandbox_repo.get_picks_for_league(internal_id)
            total_matches, matches_with_odds = (
                await self.sandbox_repo.get_matches_count(internal_id)
            )

            scorecard = SandboxScorecardService.calculate_scorecard(
                picks=picks,
                total_matches=total_matches,
                matches_with_odds=matches_with_odds,
                league_name=league.get("name", ""),
                league_external_id=league.get("external_id", 0),
            )
            scorecards.append(scorecard)

        # Ordenar por total_picks descendente (Req 3.5)
        scorecards.sort(key=lambda s: s.total_picks, reverse=True)

        logger.info(
            "all_scorecards_generated",
            count=len(scorecards),
        )

        return scorecards
