"""Tests para PlattCalibrator y CalibrationManager."""

import json
import math
import os
import tempfile

import numpy as np
import pytest

from src.domain.services.platt_calibrator import (
    CalibrationManager,
    PlattCalibrator,
    PlattParams,
    _safe_logit,
    _sigmoid,
)


class TestHelpers:
    def test_safe_logit_center(self):
        assert abs(_safe_logit(0.5)) < 1e-6

    def test_safe_logit_high(self):
        assert _safe_logit(0.9) > 0

    def test_safe_logit_low(self):
        assert _safe_logit(0.1) < 0

    def test_safe_logit_clamps_zero(self):
        result = _safe_logit(0.0)
        assert math.isfinite(result)

    def test_safe_logit_clamps_one(self):
        result = _safe_logit(1.0)
        assert math.isfinite(result)

    def test_sigmoid_center(self):
        assert abs(_sigmoid(0.0) - 0.5) < 1e-6

    def test_sigmoid_large_positive(self):
        assert _sigmoid(1000) == 1.0

    def test_sigmoid_large_negative(self):
        assert _sigmoid(-1000) == 0.0

    def test_logit_sigmoid_roundtrip(self):
        for p in [0.1, 0.3, 0.5, 0.7, 0.9]:
            assert abs(_sigmoid(_safe_logit(p)) - p) < 1e-5


class TestPlattCalibrator:
    def _make_dataset(self, n=100, seed=42):
        """Genera dataset sintético con sesgo conocido."""
        rng = np.random.RandomState(seed)
        # p_raw inflado: modelo dice 60% pero realidad es ~45%
        p_raw = rng.uniform(0.45, 0.80, n)
        # Resultado real con probabilidad menor que p_raw
        true_prob = p_raw * 0.75  # deflación del 25%
        outcomes = (rng.random(n) < true_prob).astype(float)
        return p_raw, outcomes

    def test_fit_with_sufficient_data(self):
        p_raw, outcomes = self._make_dataset(100)
        cal = PlattCalibrator(segment="over_2.5")
        params = cal.fit(p_raw, outcomes)

        assert cal.is_fitted
        assert params.n_samples == 100
        assert params.brier_raw is not None
        assert params.brier_calibrated is not None
        assert params.segment == "over_2.5"

    def test_fit_insufficient_data(self):
        p_raw = np.array([0.5, 0.6])
        outcomes = np.array([1.0, 0.0])
        cal = PlattCalibrator(segment="test")
        cal.fit(p_raw, outcomes)

        assert not cal.is_fitted

    def test_predict_returns_raw_when_not_fitted(self):
        cal = PlattCalibrator()
        assert cal.predict(0.65) == 0.65

    def test_predict_deflates_inflated_probs(self):
        p_raw, outcomes = self._make_dataset(200)
        cal = PlattCalibrator(segment="over_2.5")
        cal.fit(p_raw, outcomes)

        # Un p_raw alto debería ser deflactado
        p_cal = cal.predict(0.70)
        assert p_cal < 0.70, f"Expected deflation, got {p_cal}"

    def test_predict_bounded(self):
        p_raw, outcomes = self._make_dataset(100)
        cal = PlattCalibrator()
        cal.fit(p_raw, outcomes)

        assert cal.predict(0.001) >= 0.01
        assert cal.predict(0.999) <= 0.99

    def test_calibration_improves_brier(self):
        p_raw, outcomes = self._make_dataset(200)
        cal = PlattCalibrator()
        cal.fit(p_raw, outcomes)

        assert cal.params.brier_calibrated <= cal.params.brier_raw

    def test_to_dict_from_dict_roundtrip(self):
        p_raw, outcomes = self._make_dataset(100)
        cal = PlattCalibrator(segment="under_2.5")
        cal.fit(p_raw, outcomes)

        data = cal.to_dict()
        cal2 = PlattCalibrator.from_dict(data)

        assert cal2.is_fitted
        assert cal2.params.a == cal.params.a
        assert cal2.params.b == cal.params.b
        assert abs(cal2.predict(0.6) - cal.predict(0.6)) < 1e-10


class TestCalibrationManager:
    def _make_records(self, n_over=60, n_under=40, seed=42):
        rng = np.random.RandomState(seed)
        records = []
        for i in range(n_over):
            p = rng.uniform(0.45, 0.80)
            records.append({
                "bet_type": "over",
                "goal_line": 2.5,
                "p_raw": p,
                "result": int(rng.random() < p * 0.75),
            })
        for i in range(n_under):
            p = rng.uniform(0.45, 0.75)
            records.append({
                "bet_type": "under",
                "goal_line": 2.5,
                "p_raw": p,
                "result": int(rng.random() < p * 0.80),
            })
        return records

    def test_train_from_dataset(self):
        records = self._make_records()
        mgr = CalibrationManager()
        results = mgr.train_from_dataset(records, min_samples_specific=30, min_samples_global=30)

        assert "over_2.5" in results
        assert "under_2.5" in results
        assert "over_global" in results
        assert "under_global" in results

    def test_calibrate_uses_specific(self):
        records = self._make_records(n_over=60)
        mgr = CalibrationManager()
        mgr.train_from_dataset(records, min_samples_specific=30)

        p_cal, method = mgr.calibrate(0.65, "over", 2.5)
        assert method == "over_2.5"
        assert p_cal != 0.65  # Should be calibrated

    def test_calibrate_fallback_to_global(self):
        records = self._make_records(n_over=60)
        mgr = CalibrationManager()
        mgr.train_from_dataset(records, min_samples_specific=30)

        # GL 4.5 has no specific calibrator, should fallback to over_global
        p_cal, method = mgr.calibrate(0.65, "over", 4.5)
        assert method == "over_global"

    def test_calibrate_returns_raw_when_no_calibrator(self):
        mgr = CalibrationManager()
        p_cal, method = mgr.calibrate(0.65, "over", 2.5)
        assert p_cal == 0.65
        assert method == "raw"

    def test_save_and_load(self):
        records = self._make_records()
        mgr = CalibrationManager()
        mgr.train_from_dataset(records)

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = f.name

        try:
            mgr.save(path)
            mgr2 = CalibrationManager.load(path)

            assert len(mgr2.calibrators) == len(mgr.calibrators)

            p1, m1 = mgr.calibrate(0.60, "over", 2.5)
            p2, m2 = mgr2.calibrate(0.60, "over", 2.5)
            assert abs(p1 - p2) < 1e-10
            assert m1 == m2
        finally:
            os.unlink(path)

    def test_load_missing_file_returns_empty(self):
        mgr = CalibrationManager.load("/nonexistent/path.json")
        assert len(mgr.calibrators) == 0

    def test_segment_key(self):
        assert CalibrationManager.segment_key("over", 2.5) == "over_2.5"
        assert CalibrationManager.segment_key("UNDER", 3.5) == "under_3.5"
        assert CalibrationManager.segment_key("over") == "over_global"

    def test_summary_output(self):
        records = self._make_records()
        mgr = CalibrationManager()
        mgr.train_from_dataset(records)
        summary = mgr.summary()
        assert "over_2.5" in summary
        assert "fitted" in summary
