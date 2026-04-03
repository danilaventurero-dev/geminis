"""
Servicio de dominio para cálculo de métricas del scorecard sandbox.

Servicio puro sin dependencias de infraestructura.
Calcula Brier Score, ROI, hit rate, odds coverage y advertencias
a partir de datos de picks sandbox.
"""

from datetime import datetime
from typing import List, Optional, Tuple

from src.domain.models.sandbox_models import SandboxPickData, ScorecardMetrics


class SandboxScorecardService:
    """
    Calcula métricas de observación para ligas en sandbox.

    Todos los métodos son estáticos — no hay estado interno.
    Las métricas son informativas para revisión manual del analista.
    """

    @staticmethod
    def calculate_brier_score(predictions: List[Tuple[float, int]]) -> float:
        """
        Brier Score: mean((probability - outcome)^2).

        Args:
            predictions: Lista de (probabilidad_modelo, outcome).
                         outcome = 1 si ganó, 0 si perdió.

        Returns:
            Brier Score entre 0 (perfecto) y 1 (peor posible).

        Raises:
            ValueError: Si la lista está vacía.
        """
        if not predictions:
            raise ValueError("Cannot calculate Brier Score with empty predictions")

        total = sum((prob - outcome) ** 2 for prob, outcome in predictions)
        return total / len(predictions)

    @staticmethod
    def calculate_roi(picks: List[SandboxPickData]) -> Optional[float]:
        """
        ROI: sum(profit_loss) / sum(stakes) con unit stake (1.0).

        Para cada pick resuelto con odds:
          - Si ganó: profit = (market_odds - 1) * 1.0
          - Si perdió: profit = -1.0

        Args:
            picks: Lista de picks (solo se usan resueltos con odds).

        Returns:
            ROI como fracción (0.1 = 10%), o None si no hay picks válidos.
        """
        resolved = [
            p for p in picks
            if p.result in ("won", "lost") and p.market_odds is not None
        ]

        if not resolved:
            return None

        total_profit = 0.0
        total_staked = 0.0

        for pick in resolved:
            stake = 1.0
            total_staked += stake
            if pick.result == "won":
                total_profit += (pick.market_odds - 1) * stake
            else:
                total_profit -= stake

        return total_profit / total_staked

    @staticmethod
    def calculate_scorecard(
        picks: List[SandboxPickData],
        total_matches: int,
        matches_with_odds: int,
        league_name: str = "",
        league_external_id: int = 0,
    ) -> ScorecardMetrics:
        """
        Calcula el scorecard completo para una liga sandbox.

        Args:
            picks: Todos los picks de la liga.
            total_matches: Total de partidos de la liga.
            matches_with_odds: Partidos con odds disponibles.
            league_name: Nombre de la liga.
            league_external_id: ID externo de la liga.

        Returns:
            ScorecardMetrics con todas las métricas calculadas.
        """
        total_picks = len(picks)

        resolved = [p for p in picks if p.result in ("won", "lost")]
        resolved_picks = len(resolved)
        won = sum(1 for p in resolved if p.result == "won")
        lost = sum(1 for p in resolved if p.result == "lost")

        # Hit rate: won / resolved_picks
        hit_rate: Optional[float] = None
        if resolved_picks > 0:
            hit_rate = won / resolved_picks

        # ROI
        roi = SandboxScorecardService.calculate_roi(picks)

        # Brier Score: solo picks resueltos
        brier_score: Optional[float] = None
        predictions = []
        for p in resolved:
            outcome = 1 if p.result == "won" else 0
            predictions.append((p.model_probability, outcome))
        if predictions:
            brier_score = SandboxScorecardService.calculate_brier_score(predictions)

        # Odds coverage: matches_with_odds / total_matches
        odds_coverage: Optional[float] = None
        if total_matches > 0:
            odds_coverage = matches_with_odds / total_matches

        # Days inactive: días desde el último pick hasta ahora
        days_inactive = 0
        if picks:
            last_pick_date = max(p.match_date for p in picks)
            delta = datetime.now() - last_pick_date
            days_inactive = delta.days

        # Sample warning: True si resolved_picks < 15
        sample_warning = resolved_picks < 15

        # Pipeline version del último pick, o "D" por defecto
        pipeline_version = "D"
        if picks:
            pipeline_version = picks[-1].pipeline_version

        return ScorecardMetrics(
            league_name=league_name,
            league_external_id=league_external_id,
            total_picks=total_picks,
            resolved_picks=resolved_picks,
            won=won,
            lost=lost,
            hit_rate=hit_rate,
            roi=roi,
            brier_score=brier_score,
            odds_coverage=odds_coverage,
            days_inactive=days_inactive,
            sample_warning=sample_warning,
            generated_at=datetime.now(),
            pipeline_version=pipeline_version,
        )
