"""
Optimizador de pesos temporada/reciente para LambdaCalculator.

Evalúa combinaciones de pesos ejecutando walk-forward para cada una
y comparando por Brier Score (métrica principal).
"""

import math
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from src.backtest.calibration import CalibrationAnalyzer
from src.backtest.walk_forward import WalkForwardBacktester, WalkForwardResult
from src.backtest.config import BacktestConfig
from src.database_manager import DatabaseManager
from src.prediction_models import LambdaConfig

logger = logging.getLogger(__name__)


@dataclass
class WeightCombinationResult:
    """Resultado de una combinación de pesos."""
    season_weight: float
    recent_weight: float
    brier_score: float
    log_likelihood: float
    roi: float
    hit_rate: float
    picks_count: int


@dataclass
class WeightOptimizationResult:
    """Resultado completo de la optimización."""
    combinations: List[WeightCombinationResult] = field(default_factory=list)
    best_combination: Optional[WeightCombinationResult] = None
    current_combination: Optional[WeightCombinationResult] = None
    improvement_significant: bool = False
    recommendation: str = ""


class WeightOptimizer:
    """
    Evalúa combinaciones de pesos temporada/reciente.

    PRECONDICIÓN: Solo se ejecuta si Sprint 2 validó calibración razonable
    (Brier Score < 0.25) y hay al menos 100 picks en walk-forward.
    """

    WEIGHT_COMBINATIONS = [
        (0.90, 0.10),
        (0.80, 0.20),
        (0.70, 0.30),
        (0.60, 0.40),
        (0.50, 0.50),
    ]

    BRIER_IMPROVEMENT_THRESHOLD = 0.005

    def __init__(
        self,
        db: DatabaseManager,
        backtest_config: BacktestConfig,
        sprint2_brier_score: float,
        sprint2_picks_count: int,
    ):
        self.db = db
        self.backtest_config = backtest_config
        self.sprint2_brier = sprint2_brier_score
        self.sprint2_picks = sprint2_picks_count
        self.calibration = CalibrationAnalyzer()

    def validate_preconditions(self) -> Optional[str]:
        """
        Valida precondiciones de Sprint 2.

        Returns:
            None si OK, mensaje de error si no se cumplen.
        """
        if self.sprint2_brier >= 0.25:
            return (
                f"Brier Score de Sprint 2 ({self.sprint2_brier:.4f}) >= 0.25. "
                "Base de calibración insuficiente para optimizar pesos."
            )
        if self.sprint2_picks < 100:
            return (
                f"Sprint 2 generó solo {self.sprint2_picks} picks (mínimo 100). "
                "Muestra insuficiente para optimizar pesos."
            )
        return None

    @staticmethod
    def _calculate_log_likelihood(
        predicted_probs: List[float], actual_outcomes: List[int]
    ) -> float:
        """
        Log-likelihood = Σ [oᵢ·log(pᵢ) + (1-oᵢ)·log(1-pᵢ)]

        Mayor es mejor (menos negativo).
        Clampea probabilidades a [1e-10, 1-1e-10] para evitar log(0).
        """
        eps = 1e-10
        ll = 0.0
        for p, o in zip(predicted_probs, actual_outcomes):
            p_clamped = max(eps, min(1.0 - eps, p))
            ll += o * math.log(p_clamped) + (1 - o) * math.log(1.0 - p_clamped)
        return ll

    def _evaluate_walk_forward_result(
        self,
        wf_result: WalkForwardResult,
        season_weight: float,
        recent_weight: float,
    ) -> Optional[WeightCombinationResult]:
        """Calcula métricas para un resultado de walk-forward."""
        picks = wf_result.picks
        if not picks:
            return None

        # Extraer probabilidades y outcomes
        probs = []
        outcomes = []
        total_profit = 0.0
        total_staked = 0.0
        won_count = 0

        for pick in picks:
            prob = pick.model_prob_raw if pick.model_prob_raw is not None else pick.model_prob
            probs.append(prob)
            is_won = 1 if pick.result == "won" else 0
            outcomes.append(is_won)
            won_count += is_won
            if pick.profit_loss is not None:
                total_profit += pick.profit_loss
            total_staked += self.backtest_config.fixed_stake

        import numpy as np
        predicted = np.array(probs)
        actual = np.array(outcomes)

        cal_result = self.calibration.analyze(predicted, actual)
        ll = self._calculate_log_likelihood(probs, outcomes)
        roi = total_profit / total_staked if total_staked > 0 else 0.0
        hit_rate = won_count / len(picks) if picks else 0.0

        return WeightCombinationResult(
            season_weight=season_weight,
            recent_weight=recent_weight,
            brier_score=cal_result.brier_score,
            log_likelihood=ll,
            roi=roi,
            hit_rate=hit_rate,
            picks_count=len(picks),
        )

    async def optimize(
        self,
        season: int,
        league_ids: Optional[List[int]] = None,
    ) -> WeightOptimizationResult:
        """
        Ejecuta walk-forward para cada combinación de pesos.

        Raises:
            RuntimeError si precondiciones no se cumplen.
        """
        error = self.validate_preconditions()
        if error:
            raise RuntimeError(error)

        result = WeightOptimizationResult()

        for sw, rw in self.WEIGHT_COMBINATIONS:
            logger.info("Evaluando pesos: season=%.2f, recent=%.2f", sw, rw)

            config = LambdaConfig(
                season_weight=sw,
                recent_weight=rw,
            )

            backtester = WalkForwardBacktester(
                db=self.db,
                config=self.backtest_config,
                lambda_config=config,
            )

            wf_result = await backtester.run(season=season, league_ids=league_ids)

            combo = self._evaluate_walk_forward_result(wf_result, sw, rw)
            if combo:
                result.combinations.append(combo)

                # Marcar la combinación actual (80/20 = V2.0.0)
                if abs(sw - 0.80) < 1e-9 and abs(rw - 0.20) < 1e-9:
                    result.current_combination = combo

        if not result.combinations:
            result.recommendation = "Sin datos suficientes para evaluar combinaciones."
            return result

        # Mejor por Brier Score (menor es mejor)
        result.best_combination = min(result.combinations, key=lambda c: c.brier_score)

        # Determinar si la mejora es significativa
        if result.current_combination:
            improvement = result.current_combination.brier_score - result.best_combination.brier_score
            result.improvement_significant = improvement > self.BRIER_IMPROVEMENT_THRESHOLD

            if result.improvement_significant:
                best = result.best_combination
                result.recommendation = (
                    f"Cambiar a pesos {best.season_weight:.0%}/{best.recent_weight:.0%}. "
                    f"Brier mejora {improvement:.4f} "
                    f"({result.current_combination.brier_score:.4f} → {best.brier_score:.4f})."
                )
            else:
                result.recommendation = (
                    f"Mantener pesos actuales 80%/20%. "
                    f"Mejor alternativa ({result.best_combination.season_weight:.0%}/"
                    f"{result.best_combination.recent_weight:.0%}) "
                    f"no mejora significativamente (Δ Brier = {improvement:.4f} < {self.BRIER_IMPROVEMENT_THRESHOLD})."
                )
        else:
            best = result.best_combination
            result.recommendation = (
                f"Mejor combinación: {best.season_weight:.0%}/{best.recent_weight:.0%} "
                f"con Brier = {best.brier_score:.4f}."
            )

        return result
