"""
Calibrador de probabilidades post-modelo.

Capa explícita de post-procesamiento que transforma probabilidades raw
del modelo Poisson en probabilidades calibradas usando isotonic regression.

Pipeline:
  LambdaCalculator → PoissonModel → RawProbability → IsotonicCalibrator → CalibratedProbability

IMPORTANTE:
- Mantener separadas prob_raw y prob_calibrated (nunca mezclar)
- Entrenar SOLO con datos previos al momento de predicción (sin leakage)
- Versionar cada calibrador entrenado
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Tuple

import numpy as np
from sklearn.isotonic import IsotonicRegression

logger = logging.getLogger(__name__)


@dataclass
class CalibrationMetadata:
    """Metadata del calibrador entrenado."""
    method: str = "isotonic"
    version: str = "isotonic_v1"
    training_samples: int = 0
    training_cutoff_date: Optional[datetime] = None
    brier_raw: Optional[float] = None
    brier_calibrated: Optional[float] = None


class IsotonicCalibrator:
    """
    Calibrador isotónico para probabilidades del modelo.
    
    Isotonic regression es preferible a Platt scaling porque:
    - No asume relación lineal en log-odds
    - Se adapta mejor a patrones de inflación no uniformes
    - Mejor performance empírica en nuestros datos (0.2362 vs 0.2406)
    
    Uso en walk-forward:
        calibrator = IsotonicCalibrator()
        calibrator.fit(historical_probs, historical_outcomes)
        calibrated_prob = calibrator.predict(new_raw_prob)
    """

    def __init__(self, min_training_samples: int = 30):
        """
        Args:
            min_training_samples: Mínimo de picks históricos para entrenar.
                Si hay menos, predict() retorna la probabilidad raw sin calibrar.
        """
        self.min_training_samples = min_training_samples
        self._model: Optional[IsotonicRegression] = None
        self.metadata = CalibrationMetadata()
        self._is_fitted = False

    @property
    def is_fitted(self) -> bool:
        return self._is_fitted

    def fit(
        self,
        raw_probs: np.ndarray,
        outcomes: np.ndarray,
        cutoff_date: Optional[datetime] = None,
    ) -> CalibrationMetadata:
        """
        Entrena el calibrador con datos históricos.
        
        Args:
            raw_probs: Probabilidades raw del modelo (array 1D)
            outcomes: Resultados binarios 0/1 (array 1D)
            cutoff_date: Fecha hasta la cual se usaron datos (para auditoría)
        
        Returns:
            CalibrationMetadata con info del entrenamiento
        """
        n = len(raw_probs)
        
        if n < self.min_training_samples:
            logger.warning(
                "Muestra insuficiente para calibrar: %d < %d",
                n, self.min_training_samples,
            )
            self._is_fitted = False
            self.metadata.training_samples = n
            return self.metadata

        self._model = IsotonicRegression(
            y_min=0.01, y_max=0.99, out_of_bounds='clip'
        )
        self._model.fit(raw_probs, outcomes)
        self._is_fitted = True

        # Metadata
        brier_raw = float(np.mean((raw_probs - outcomes) ** 2))
        calibrated = self._model.predict(raw_probs)
        brier_cal = float(np.mean((calibrated - outcomes) ** 2))

        self.metadata = CalibrationMetadata(
            method="isotonic",
            version="isotonic_v1",
            training_samples=n,
            training_cutoff_date=cutoff_date,
            brier_raw=brier_raw,
            brier_calibrated=brier_cal,
        )

        logger.info(
            "Calibrador entrenado: N=%d, Brier raw=%.4f → calibrated=%.4f",
            n, brier_raw, brier_cal,
        )
        return self.metadata

    def predict(self, raw_prob: float) -> float:
        """
        Calibra una probabilidad raw.
        
        Si el calibrador no está entrenado (muestra insuficiente),
        retorna la probabilidad raw sin modificar.
        
        Args:
            raw_prob: Probabilidad raw del modelo [0, 1]
        
        Returns:
            Probabilidad calibrada [0.01, 0.99]
        """
        if not self._is_fitted or self._model is None:
            return raw_prob
        
        result = self._model.predict(np.array([raw_prob]))[0]
        return float(np.clip(result, 0.01, 0.99))

    def predict_batch(self, raw_probs: np.ndarray) -> np.ndarray:
        """Calibra un array de probabilidades."""
        if not self._is_fitted or self._model is None:
            return raw_probs
        return self._model.predict(raw_probs)
