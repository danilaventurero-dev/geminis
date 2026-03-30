"""
CalibrationAnalyzer — Analiza calibración del modelo predictivo.

Capa: Domain-like (lógica pura, sin I/O). Recibe arrays numpy
y retorna métricas de calibración.

Métricas en orden de prioridad para decisiones:
1. Brier Score (calibración probabilística — métrica principal)
2. ECE (Expected Calibration Error — complemento)
"""

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np


@dataclass
class CalibrationBin:
    """Un bin del reliability diagram."""

    bin_start: float
    bin_end: float
    mean_predicted: float
    observed_frequency: float
    count: int
    is_sufficient: bool  # True si count >= 10


@dataclass
class CalibrationResult:
    """Resultado completo de calibración."""

    brier_score: float
    ece: float
    bins: List[CalibrationBin] = field(default_factory=list)
    total_predictions: int = 0
    market_type: Optional[str] = None
    league_name: Optional[str] = None


class CalibrationAnalyzer:
    """
    Analiza calibración comparando probabilidades predichas
    vs frecuencias observadas.
    """

    def __init__(self, n_bins: int = 10):
        self.n_bins = n_bins

    def analyze(
        self,
        predicted_probs: np.ndarray,
        actual_outcomes: np.ndarray,
        market_type: Optional[str] = None,
        league_name: Optional[str] = None,
    ) -> CalibrationResult:
        """
        Calcula métricas de calibración.

        Args:
            predicted_probs: Array de probabilidades predichas [0, 1]
            actual_outcomes: Array binario de resultados (0 o 1)
            market_type: Tipo de mercado para etiquetado
            league_name: Liga para etiquetado

        Returns:
            CalibrationResult con Brier Score, ECE, y bins
        """
        predicted = np.asarray(predicted_probs, dtype=float)
        actual = np.asarray(actual_outcomes, dtype=float)

        brier = self._calculate_brier_score(predicted, actual)
        bins = self._build_bins(predicted, actual)
        ece = self._calculate_ece(predicted, actual)

        return CalibrationResult(
            brier_score=brier,
            ece=ece,
            bins=bins,
            total_predictions=len(predicted),
            market_type=market_type,
            league_name=league_name,
        )

    def _calculate_brier_score(
        self, predicted: np.ndarray, actual: np.ndarray
    ) -> float:
        """
        Brier Score = (1/N) * Σ(predicted_i - actual_i)²

        Rango: [0, 1]. Menor es mejor.
        0.25 = modelo aleatorio para eventos 50/50.
        """
        if len(predicted) == 0:
            return 0.0
        return float(np.mean((predicted - actual) ** 2))

    def _calculate_ece(
        self, predicted: np.ndarray, actual: np.ndarray
    ) -> float:
        """
        ECE = Σ (|bin| / N) * |mean_predicted - observed_frequency|

        Error promedio ponderado por tamaño de bin.
        """
        if len(predicted) == 0:
            return 0.0

        n = len(predicted)
        ece = 0.0
        bin_edges = np.linspace(0.0, 1.0, self.n_bins + 1)

        for i in range(self.n_bins):
            lo, hi = bin_edges[i], bin_edges[i + 1]
            if i < self.n_bins - 1:
                mask = (predicted >= lo) & (predicted < hi)
            else:
                mask = (predicted >= lo) & (predicted <= hi)

            count = int(mask.sum())
            if count == 0:
                continue

            mean_pred = float(predicted[mask].mean())
            obs_freq = float(actual[mask].mean())
            ece += (count / n) * abs(mean_pred - obs_freq)

        return ece

    def _build_bins(
        self, predicted: np.ndarray, actual: np.ndarray
    ) -> List[CalibrationBin]:
        """Agrupa predicciones en bins de ancho uniforme."""
        bins: List[CalibrationBin] = []
        bin_edges = np.linspace(0.0, 1.0, self.n_bins + 1)

        for i in range(self.n_bins):
            lo, hi = float(bin_edges[i]), float(bin_edges[i + 1])
            if i < self.n_bins - 1:
                mask = (predicted >= lo) & (predicted < hi)
            else:
                mask = (predicted >= lo) & (predicted <= hi)

            count = int(mask.sum())
            if count > 0:
                mean_pred = float(predicted[mask].mean())
                obs_freq = float(actual[mask].mean())
            else:
                mean_pred = (lo + hi) / 2
                obs_freq = 0.0

            bins.append(
                CalibrationBin(
                    bin_start=lo,
                    bin_end=hi,
                    mean_predicted=mean_pred,
                    observed_frequency=obs_freq,
                    count=count,
                    is_sufficient=count >= 10,
                )
            )

        return bins

    def generate_reliability_diagram_data(
        self, result: CalibrationResult
    ) -> dict:
        """
        Genera datos para plotear reliability diagram.

        Returns:
            dict con 'x' (mean_predicted), 'y' (observed_frequency),
            'diagonal' (calibración perfecta), 'counts' por bin
        """
        x = [b.mean_predicted for b in result.bins if b.count > 0]
        y = [b.observed_frequency for b in result.bins if b.count > 0]
        counts = [b.count for b in result.bins if b.count > 0]
        diagonal = [0.0, 1.0]

        return {
            "x": x,
            "y": y,
            "diagonal": diagonal,
            "counts": counts,
        }
