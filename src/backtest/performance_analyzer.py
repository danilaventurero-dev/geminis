"""
PerformanceAnalyzer — Mide rendimiento del modelo segmentado por liga y mercado.

Muestra TODAS las combinaciones, marcando las que tienen
muestra insuficiente según min_sample_size configurable.

Capa: Application (procesa resultados de walk-forward).
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

from src.backtest.calibration import CalibrationAnalyzer
from src.backtest.walk_forward import WalkForwardPick, WalkForwardResult

logger = logging.getLogger(__name__)


@dataclass
class SegmentMetrics:
    """Métricas para un segmento (liga, mercado, o cruce)."""
    segment_name: str
    picks_count: int
    brier_score: Optional[float] = None
    ece: Optional[float] = None
    roi: Optional[float] = None
    hit_rate: Optional[float] = None
    total_profit: float = 0.0
    total_staked: float = 0.0
    avg_edge: float = 0.0
    is_sufficient: bool = True  # False si picks < min_sample_size
    status: str = "significativa"  # "significativa" o "muestra insuficiente"


class PerformanceAnalyzer:
    """
    Mide rendimiento del modelo segmentado por liga y mercado.

    Muestra TODAS las combinaciones, marcando las que tienen
    muestra insuficiente según min_sample_size configurable.
    """

    def __init__(self, min_sample_size: int = 20):
        self.min_sample_size = min_sample_size
        self.calibration = CalibrationAnalyzer()

    def _calculate_segment_metrics(
        self,
        segment_name: str,
        picks: List[WalkForwardPick],
        stake: float = 5000.0,
    ) -> SegmentMetrics:
        """Calcula métricas para un segmento de picks."""
        count = len(picks)
        is_sufficient = count >= self.min_sample_size
        status = "significativa" if is_sufficient else "muestra insuficiente"

        if count == 0:
            return SegmentMetrics(
                segment_name=segment_name,
                picks_count=0,
                is_sufficient=False,
                status="muestra insuficiente",
            )

        # Calibración
        predicted = np.array([p.model_prob for p in picks])
        actual = np.array([1 if p.result == "won" else 0 for p in picks])
        cal_result = self.calibration.analyze(predicted, actual)

        # Financieras
        total_staked = count * stake
        total_profit = sum(p.profit_loss for p in picks if p.profit_loss is not None)
        roi = total_profit / total_staked if total_staked > 0 else None

        won_count = sum(1 for p in picks if p.result == "won")
        hit_rate = won_count / count if count > 0 else None

        avg_edge = float(np.mean([p.edge for p in picks])) if picks else 0.0

        return SegmentMetrics(
            segment_name=segment_name,
            picks_count=count,
            brier_score=cal_result.brier_score,
            ece=cal_result.ece,
            roi=roi,
            hit_rate=hit_rate,
            total_profit=total_profit,
            total_staked=total_staked,
            avg_edge=avg_edge,
            is_sufficient=is_sufficient,
            status=status,
        )

    def analyze_by_league(
        self, picks: List[WalkForwardPick], stake: float = 5000.0
    ) -> List[SegmentMetrics]:
        """Métricas agrupadas por liga.

        TODO: Group by canonical_league_id / slug instead of league_name
        once WalkForwardPick includes canonical_league_id. Currently
        league_name is the only available identifier on the pick dataclass.
        See: canonical-league-identity spec, task 13.3.
        """
        groups: Dict[str, List[WalkForwardPick]] = {}
        for p in picks:
            groups.setdefault(p.league_name, []).append(p)

        results = []
        for league_name in sorted(groups.keys()):
            results.append(
                self._calculate_segment_metrics(league_name, groups[league_name], stake)
            )
        return results

    def analyze_by_market(
        self, picks: List[WalkForwardPick], stake: float = 5000.0
    ) -> List[SegmentMetrics]:
        """Métricas agrupadas por mercado (bet_type + goal_line)."""
        groups: Dict[str, List[WalkForwardPick]] = {}
        for p in picks:
            key = f"{p.bet_type} {p.goal_line}"
            groups.setdefault(key, []).append(p)

        results = []
        for market in sorted(groups.keys()):
            results.append(
                self._calculate_segment_metrics(market, groups[market], stake)
            )
        return results

    def analyze_cross(
        self, picks: List[WalkForwardPick], stake: float = 5000.0
    ) -> List[SegmentMetrics]:
        """
        Tabla cruce liga × mercado.

        Muestra TODAS las combinaciones.
        Marca como "muestra insuficiente" si picks < min_sample_size.

        TODO: Use canonical_league_id / slug for grouping key instead of
        league_name once WalkForwardPick includes it. See task 13.3.
        """
        groups: Dict[str, List[WalkForwardPick]] = {}
        for p in picks:
            market = f"{p.bet_type} {p.goal_line}"
            key = f"{p.league_name} | {market}"
            groups.setdefault(key, []).append(p)

        results = []
        for combo in sorted(groups.keys()):
            results.append(
                self._calculate_segment_metrics(combo, groups[combo], stake)
            )
        return results

    def generate_report(
        self, result: WalkForwardResult, stake: float = 5000.0
    ) -> str:
        """
        Genera reporte completo de performance.

        Incluye:
        - Métricas globales (Brier Score, ECE, ROI, hit rate)
        - Tabla por liga
        - Tabla por mercado
        - Tabla cruce liga × mercado con columna de estado
        - Recomendación go/no-go para Sprint 3
        """
        picks = result.picks
        lines = []
        lines.append("=" * 70)
        lines.append("REPORTE DE PERFORMANCE — SPRINT 2")
        lines.append("=" * 70)

        # Global
        global_metrics = self._calculate_segment_metrics("GLOBAL", picks, stake)
        lines.append(f"\nTotal picks: {global_metrics.picks_count}")
        lines.append(f"Brier Score: {global_metrics.brier_score:.4f}" if global_metrics.brier_score is not None else "Brier Score: N/A")
        lines.append(f"ECE: {global_metrics.ece:.4f}" if global_metrics.ece is not None else "ECE: N/A")
        lines.append(f"ROI: {global_metrics.roi:.2%}" if global_metrics.roi is not None else "ROI: N/A")
        lines.append(f"Hit Rate: {global_metrics.hit_rate:.2%}" if global_metrics.hit_rate is not None else "Hit Rate: N/A")
        lines.append(f"Profit: {global_metrics.total_profit:,.0f} CLP")

        # Por liga
        lines.append("\n" + "-" * 70)
        lines.append("POR LIGA")
        lines.append("-" * 70)
        lines.append(f"{'Liga':<30} {'Picks':>6} {'Brier':>8} {'ROI':>8} {'Hit%':>6} {'Estado'}")
        by_league = self.analyze_by_league(picks, stake)
        for m in by_league:
            brier_str = f"{m.brier_score:.4f}" if m.brier_score is not None else "N/A"
            roi_str = f"{m.roi:.2%}" if m.roi is not None else "N/A"
            hit_str = f"{m.hit_rate:.0%}" if m.hit_rate is not None else "N/A"
            lines.append(f"{m.segment_name:<30} {m.picks_count:>6} {brier_str:>8} {roi_str:>8} {hit_str:>6} {m.status}")

        # Por mercado
        lines.append("\n" + "-" * 70)
        lines.append("POR MERCADO")
        lines.append("-" * 70)
        lines.append(f"{'Mercado':<20} {'Picks':>6} {'Brier':>8} {'ROI':>8} {'Hit%':>6} {'Estado'}")
        by_market = self.analyze_by_market(picks, stake)
        for m in by_market:
            brier_str = f"{m.brier_score:.4f}" if m.brier_score is not None else "N/A"
            roi_str = f"{m.roi:.2%}" if m.roi is not None else "N/A"
            hit_str = f"{m.hit_rate:.0%}" if m.hit_rate is not None else "N/A"
            lines.append(f"{m.segment_name:<20} {m.picks_count:>6} {brier_str:>8} {roi_str:>8} {hit_str:>6} {m.status}")

        # Cruce liga × mercado
        lines.append("\n" + "-" * 70)
        lines.append("CRUCE LIGA × MERCADO")
        lines.append("-" * 70)
        lines.append(f"{'Combinación':<45} {'Picks':>6} {'Brier':>8} {'Estado'}")
        cross = self.analyze_cross(picks, stake)
        for m in cross:
            brier_str = f"{m.brier_score:.4f}" if m.brier_score is not None else "N/A"
            lines.append(f"{m.segment_name:<45} {m.picks_count:>6} {brier_str:>8} {m.status}")

        # Go/No-Go
        lines.append("\n" + "=" * 70)
        lines.append("RECOMENDACIÓN GO/NO-GO SPRINT 3")
        lines.append("=" * 70)

        go = False
        if global_metrics.brier_score is not None and global_metrics.brier_score < 0.25:
            # Al menos un mercado con Brier < 0.25
            markets_ok = [m for m in by_market if m.brier_score is not None and m.brier_score < 0.25 and m.is_sufficient]
            leagues_positive = [m for m in by_league if m.roi is not None and m.roi > 0 and m.is_sufficient]
            if markets_ok and leagues_positive:
                go = True

        if go:
            lines.append("✅ PROCEDER a Sprint 3")
            lines.append(f"   Brier Score global: {global_metrics.brier_score:.4f} (< 0.25)")
            lines.append(f"   Mercados con señal: {', '.join(m.segment_name for m in markets_ok)}")
            lines.append(f"   Ligas con ROI+: {', '.join(m.segment_name for m in leagues_positive)}")
        else:
            lines.append("❌ NO PROCEDER a Sprint 3")
            if global_metrics.brier_score is not None:
                lines.append(f"   Brier Score global: {global_metrics.brier_score:.4f}")
            lines.append("   No se cumplen criterios: Brier < 0.25 en mercado + liga con señal positiva")

        return "\n".join(lines)
