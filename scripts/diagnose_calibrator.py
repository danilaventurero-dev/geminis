"""Diagnostico del calibrador: distribucion raw vs calibrated, buckets, muestra."""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.domain.services.platt_calibrator import CalibrationManager


def main():
    mgr = CalibrationManager.load()
    print(f"Version: {mgr.version}")
    print(f"Trained at: {mgr.trained_at}")
    print(f"Resolved picks at training: {mgr.resolved_picks_at_training}\n")

    # 1. Parametros de cada calibrador
    print("=" * 70)
    print("1. PARAMETROS DE CALIBRADORES")
    print("=" * 70)
    for key, cal in sorted(mgr.calibrators.items()):
        p = cal.params
        fitted = "FITTED" if cal.is_fitted else "NOT FITTED"
        brier = f"Brier {p.brier_raw:.4f}->{p.brier_calibrated:.4f}" if p.brier_raw else "no metrics"
        print(f"  {key}: {fitted} | N={p.n_samples} | a={p.a:.4f} b={p.b:.4f} | {brier}")
    print()

    # 2. Transformacion por rango para cada calibrador fitted
    print("=" * 70)
    print("2. TRANSFORMACION RAW -> CALIBRATED POR RANGO")
    print("=" * 70)
    test_probs = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45,
                  0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]

    for key, cal in sorted(mgr.calibrators.items()):
        if not cal.is_fitted:
            continue
        print(f"\n  {key} (a={cal.params.a:.4f}, b={cal.params.b:.4f}, N={cal.params.n_samples}):")
        print(f"  {'Raw':>6} -> {'Cal':>6}  {'Diff':>7}  {'Direction':>10}")
        print(f"  {'-'*40}")
        for p in test_probs:
            p_cal = cal.predict(p)
            diff = p_cal - p
            direction = "UP" if diff > 0.005 else "DOWN" if diff < -0.005 else "~SAME"
            print(f"  {p:>5.1%} -> {p_cal:>5.1%}  {diff:>+6.1%}  {direction:>10}")

    # 3. Calibrate via manager (con fallback)
    print(f"\n{'='*70}")
    print("3. CALIBRATE VIA MANAGER (con fallback hierarchy)")
    print("=" * 70)
    for bt in ["over", "under"]:
        for gl in [1.5, 2.5, 3.5]:
            print(f"\n  {bt.upper()} {gl}:")
            print(f"  {'Raw':>6} -> {'Cal':>6}  {'Method':<20}")
            print(f"  {'-'*40}")
            for p in [0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80]:
                p_cal, method = mgr.calibrate(p, bt, gl)
                print(f"  {p:>5.1%} -> {p_cal:>5.1%}  {method:<20}")

    # 4. El caso especifico: over 2.5 con raw=24.1%
    print(f"\n{'='*70}")
    print("4. CASO ESPECIFICO: OVER 2.5 con raw=24.1%")
    print("=" * 70)
    p_raw = 0.241
    p_cal, method = mgr.calibrate(p_raw, "over", 2.5)
    print(f"  Input: p_raw={p_raw}")
    print(f"  Output: p_cal={p_cal:.6f}")
    print(f"  Method: {method}")

    # Desglose manual
    from src.domain.services.platt_calibrator import _safe_logit, _sigmoid
    cal_specific = mgr.calibrators.get("over_2.5")
    if cal_specific and cal_specific.is_fitted:
        logit_p = _safe_logit(p_raw)
        z = cal_specific.params.a + cal_specific.params.b * logit_p
        p_out = _sigmoid(z)
        print(f"\n  Desglose manual (over_2.5):")
        print(f"    logit({p_raw}) = {logit_p:.4f}")
        print(f"    z = a + b * logit(p) = {cal_specific.params.a:.4f} + {cal_specific.params.b:.4f} * {logit_p:.4f} = {z:.4f}")
        print(f"    sigmoid(z) = {p_out:.6f}")
        print(f"    clamp(0.01, 0.99) = {max(0.01, min(0.99, p_out)):.6f}")


if __name__ == "__main__":
    main()
