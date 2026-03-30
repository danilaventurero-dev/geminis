"""
Calibrador Platt Scaling por mercado.

Transforma probabilidades raw del Poisson en probabilidades calibradas
usando regresión logística: result ~ logistic(a + b * logit(p_raw)).

Calibradores separados por segmento de mercado (bet_type + goal_line).
Fallback a calibrador global por bet_type si muestra insuficiente.

Pipeline producción:
  PoissonModel → p_raw → PlattCalibrator → p_cal → edge_cal → pick
"""

import json
import logging
import math
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

# Directorio donde se persisten los calibradores entrenados
CALIBRATORS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "calibrators")


def _safe_logit(p: float) -> float:
    """logit(p) = log(p / (1-p)), clamped para evitar inf."""
    p = max(1e-6, min(1 - 1e-6, p))
    return math.log(p / (1 - p))


def _sigmoid(x: float) -> float:
    """sigmoid(x) = 1 / (1 + exp(-x))."""
    if x > 500:
        return 1.0
    if x < -500:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


@dataclass
class PlattParams:
    """Parámetros entrenados de un calibrador Platt."""
    a: float = 0.0  # intercept
    b: float = 1.0  # slope on logit(p_raw)
    n_samples: int = 0
    brier_raw: Optional[float] = None
    brier_calibrated: Optional[float] = None
    trained_at: Optional[str] = None
    segment: str = ""  # e.g. "over_2.5" or "over_global"


class PlattCalibrator:
    """
    Calibrador Platt Scaling individual.

    Entrena: result ~ logistic(a + b * logit(p_raw))
    Predice: p_cal = sigmoid(a + b * logit(p_raw))
    """

    MIN_SAMPLES = 30  # Mínimo para entrenar

    def __init__(self, segment: str = ""):
        self.params = PlattParams(segment=segment)
        self._is_fitted = False

    @property
    def is_fitted(self) -> bool:
        return self._is_fitted

    def fit(self, raw_probs: np.ndarray, outcomes: np.ndarray) -> PlattParams:
        """
        Entrena el calibrador con Platt scaling (logistic regression en logit space).

        Args:
            raw_probs: array de probabilidades raw [0,1]
            outcomes: array binario 0/1 (1=won)

        Returns:
            PlattParams con coeficientes entrenados
        """
        n = len(raw_probs)
        if n < self.MIN_SAMPLES:
            logger.warning("Muestra insuficiente para Platt: %d < %d", n, self.MIN_SAMPLES)
            self._is_fitted = False
            self.params.n_samples = n
            return self.params

        from sklearn.linear_model import LogisticRegression

        X = np.array([_safe_logit(p) for p in raw_probs]).reshape(-1, 1)
        y = outcomes.astype(float)

        model = LogisticRegression(solver="lbfgs", max_iter=1000, C=1e6)
        model.fit(X, y)

        self.params.a = float(model.intercept_[0])
        self.params.b = float(model.coef_[0][0])
        self.params.n_samples = n
        self.params.trained_at = datetime.now().isoformat()

        # Brier scores
        brier_raw = float(np.mean((raw_probs - outcomes) ** 2))
        cal_probs = np.array([self._predict_single(p) for p in raw_probs])
        brier_cal = float(np.mean((cal_probs - outcomes) ** 2))

        self.params.brier_raw = brier_raw
        self.params.brier_calibrated = brier_cal
        self._is_fitted = True

        # Sanity check: rechazar calibradores destructivos
        # Un calibrador sano no deberia colapsar el rango util (0.4-0.7) a menos de 10%
        test_points = [0.40, 0.50, 0.60, 0.70]
        cal_range = [self._predict_single(p) for p in test_points]
        cal_spread = max(cal_range) - min(cal_range)
        raw_spread = max(test_points) - min(test_points)  # 0.30

        if cal_spread < 0.05:
            logger.warning(
                "Sanity check FAILED [%s]: rango calibrado colapsado (spread=%.4f). Deshabilitando.",
                self.params.segment, cal_spread,
            )
            self._is_fitted = False
            return self.params

        # Rechazar si brier calibrado es peor que raw
        if brier_cal > brier_raw:
            logger.warning(
                "Sanity check FAILED [%s]: Brier calibrado (%.4f) peor que raw (%.4f). Deshabilitando.",
                self.params.segment, brier_cal, brier_raw,
            )
            self._is_fitted = False
            return self.params

        logger.info(
            "Platt calibrador [%s] entrenado: N=%d, a=%.4f, b=%.4f, Brier %.4f->%.4f",
            self.params.segment, n, self.params.a, self.params.b, brier_raw, brier_cal,
        )
        return self.params

    def _predict_single(self, p_raw: float) -> float:
        x = _safe_logit(p_raw)
        return _sigmoid(self.params.a + self.params.b * x)

    def predict(self, p_raw: float) -> float:
        """Calibra una probabilidad raw. Si no fitted, retorna p_raw."""
        if not self._is_fitted:
            return p_raw
        result = self._predict_single(p_raw)
        return max(0.01, min(0.99, result))

    def to_dict(self) -> dict:
        return {
            "a": self.params.a,
            "b": self.params.b,
            "n_samples": self.params.n_samples,
            "brier_raw": self.params.brier_raw,
            "brier_calibrated": self.params.brier_calibrated,
            "trained_at": self.params.trained_at,
            "segment": self.params.segment,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PlattCalibrator":
        cal = cls(segment=data.get("segment", ""))
        cal.params = PlattParams(
            a=data["a"],
            b=data["b"],
            n_samples=data.get("n_samples", 0),
            brier_raw=data.get("brier_raw"),
            brier_calibrated=data.get("brier_calibrated"),
            trained_at=data.get("trained_at"),
            segment=data.get("segment", ""),
        )
        # A calibrator is fitted if it was trained (has brier scores)
        cal._is_fitted = cal.params.brier_calibrated is not None
        return cal


class CalibrationManager:
    """
    Gestiona calibradores por segmento de mercado con fallback.

    Jerarquía:
      1. Calibrador específico: over_2.5, under_2.5, over_3.5, etc.
      2. Fallback global: over_global, under_global
      3. Sin calibración: retorna p_raw

    Persistencia en JSON para reproducibilidad.
    """

    def __init__(self):
        self.calibrators: Dict[str, PlattCalibrator] = {}
        self.version: str = "platt_v1"
        self.trained_at: Optional[str] = None
        self.resolved_picks_at_training: int = 0

    @staticmethod
    def segment_key(bet_type: str, goal_line: Optional[float] = None) -> str:
        """Genera clave de segmento: 'over_2.5' o 'over_global'."""
        bt = bet_type.lower()
        if goal_line is not None:
            return f"{bt}_{goal_line}"
        return f"{bt}_global"

    def get_calibrator(self, bet_type: str, goal_line: float) -> Optional[PlattCalibrator]:
        """
        Obtiene el calibrador para un mercado, con fallback.

        Orden: específico → global → None
        """
        specific = self.segment_key(bet_type, goal_line)
        if specific in self.calibrators and self.calibrators[specific].is_fitted:
            return self.calibrators[specific]

        global_key = self.segment_key(bet_type)
        if global_key in self.calibrators and self.calibrators[global_key].is_fitted:
            return self.calibrators[global_key]

        return None

    def calibrate(self, p_raw: float, bet_type: str, goal_line: float) -> Tuple[float, str]:
        """
        Calibra una probabilidad raw.

        Returns:
            (p_cal, method) donde method es el segmento usado o 'raw' si no hay calibrador.
        """
        cal = self.get_calibrator(bet_type, goal_line)
        if cal is None:
            return p_raw, "raw"
        p_cal = cal.predict(p_raw)
        return p_cal, cal.params.segment

    def train_from_dataset(
        self,
        records: List[Dict],
        min_samples_specific: int = 30,
        min_samples_global: int = 30,
    ) -> Dict[str, PlattParams]:
        """
        Entrena calibradores desde un dataset de picks históricos.

        Cada record debe tener: bet_type, goal_line, p_raw, result (1/0).

        Entrena:
          1. Calibradores específicos por (bet_type, goal_line) si N >= min_samples_specific
          2. Calibradores globales por bet_type si N >= min_samples_global
        """
        from collections import defaultdict

        # Agrupar por segmento específico
        by_specific = defaultdict(list)
        by_global = defaultdict(list)

        for r in records:
            bt = r["bet_type"].lower()
            gl = float(r["goal_line"])
            by_specific[(bt, gl)].append(r)
            by_global[bt].append(r)

        results = {}

        # Entrenar específicos
        for (bt, gl), recs in by_specific.items():
            key = self.segment_key(bt, gl)
            probs = np.array([r["p_raw"] for r in recs])
            outcomes = np.array([r["result"] for r in recs])

            cal = PlattCalibrator(segment=key)
            cal.MIN_SAMPLES = min_samples_specific
            params = cal.fit(probs, outcomes)
            self.calibrators[key] = cal
            results[key] = params

        # Entrenar globales
        for bt, recs in by_global.items():
            key = self.segment_key(bt)
            probs = np.array([r["p_raw"] for r in recs])
            outcomes = np.array([r["result"] for r in recs])

            cal = PlattCalibrator(segment=key)
            cal.MIN_SAMPLES = min_samples_global
            params = cal.fit(probs, outcomes)
            self.calibrators[key] = cal
            results[key] = params

        self.trained_at = datetime.now().isoformat()
        self.resolved_picks_at_training = sum(1 for r in records if r["result"] in (0, 1))
        return results

    def save(self, path: Optional[str] = None) -> str:
        """Persiste calibradores a JSON."""
        if path is None:
            os.makedirs(CALIBRATORS_DIR, exist_ok=True)
            path = os.path.join(CALIBRATORS_DIR, "platt_calibrators.json")

        data = {
            "version": self.version,
            "trained_at": self.trained_at,
            "resolved_picks_at_training": self.resolved_picks_at_training,
            "calibrators": {k: v.to_dict() for k, v in self.calibrators.items()},
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

        logger.info("Calibradores guardados en %s", path)
        return path

    @classmethod
    def load(cls, path: Optional[str] = None) -> "CalibrationManager":
        """Carga calibradores desde JSON."""
        if path is None:
            path = os.path.join(CALIBRATORS_DIR, "platt_calibrators.json")

        if not os.path.exists(path):
            logger.warning("No se encontró archivo de calibradores: %s", path)
            return cls()

        with open(path) as f:
            data = json.load(f)

        mgr = cls()
        mgr.version = data.get("version", "platt_v1")
        mgr.trained_at = data.get("trained_at")
        mgr.resolved_picks_at_training = data.get("resolved_picks_at_training", 0)

        for key, cal_data in data.get("calibrators", {}).items():
            mgr.calibrators[key] = PlattCalibrator.from_dict(cal_data)

        logger.info(
            "Calibradores cargados: %d segmentos desde %s",
            len(mgr.calibrators), path,
        )
        return mgr

    def summary(self) -> str:
        """Resumen legible de los calibradores."""
        lines = [f"CalibrationManager v{self.version} (trained: {self.trained_at}, picks_at_training: {self.resolved_picks_at_training})"]
        for key, cal in sorted(self.calibrators.items()):
            p = cal.params
            status = "fitted" if cal.is_fitted else "not fitted"
            brier = f"Brier {p.brier_raw:.4f}->{p.brier_calibrated:.4f}" if p.brier_raw else "no metrics"
            lines.append(f"  {key}: {status}, N={p.n_samples}, a={p.a:.4f}, b={p.b:.4f}, {brier}")
        return "\n".join(lines)
