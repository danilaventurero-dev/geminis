"""
Diagnóstico de calibración del modelo.

Genera la tabla de buckets que muestra exactamente dónde falla la calibración:
  bucket | picks | prob_avg | win_rate | gap

Luego aplica isotonic regression y logistic scaling para ver si
recalibrar las probabilidades baja el Brier Score.

Uso:
    py scripts/calibration_diagnosis.py [--season 2025]
"""

import asyncio
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.backtest.config import BacktestConfig
from src.backtest.walk_forward import WalkForwardBacktester
from src.prediction_models import LambdaConfig


def brier_score(predicted, actual):
    return np.mean((predicted - actual) ** 2)


def print_calibration_table(predicted, actual, title=""):
    """Print calibration table with custom buckets focused on >50% range."""
    buckets = [
        (0.00, 0.50, "< 50%"),
        (0.50, 0.55, "50-55%"),
        (0.55, 0.60, "55-60%"),
        (0.60, 0.65, "60-65%"),
        (0.65, 0.70, "65-70%"),
        (0.70, 1.01, "70%+"),
    ]

    if title:
        print(f"\n{'='*65}")
        print(f"  {title}")
        print(f"{'='*65}")

    print(f"{'Bucket':<10} {'Picks':>6} {'Prob Avg':>10} {'Win Rate':>10} {'Gap':>8} {'Dirección'}")
    print("-" * 65)

    for lo, hi, label in buckets:
        mask = (predicted >= lo) & (predicted < hi)
        n = mask.sum()
        if n == 0:
            print(f"{label:<10} {'0':>6} {'—':>10} {'—':>10} {'—':>8}")
            continue
        avg_prob = predicted[mask].mean()
        win_rate = actual[mask].mean()
        gap = avg_prob - win_rate
        direction = "INFLADO" if gap > 0.02 else ("CONSERVADOR" if gap < -0.02 else "OK")
        print(f"{label:<10} {n:>6} {avg_prob:>9.1%} {win_rate:>9.1%} {gap:>+7.1%}  {direction}")

    print("-" * 65)
    print(f"{'TOTAL':<10} {len(predicted):>6} {predicted.mean():>9.1%} {actual.mean():>9.1%} "
          f"{predicted.mean() - actual.mean():>+7.1%}")
    print(f"\nBrier Score: {brier_score(predicted, actual):.4f}")


def apply_isotonic(predicted_train, actual_train, predicted_test=None):
    """Apply isotonic regression calibration."""
    ir = IsotonicRegression(y_min=0.01, y_max=0.99, out_of_bounds='clip')
    ir.fit(predicted_train, actual_train)
    if predicted_test is not None:
        return ir.predict(predicted_test)
    return ir.predict(predicted_train)


def apply_platt_scaling(predicted_train, actual_train, predicted_test=None):
    """Apply Platt scaling (logistic regression on log-odds)."""
    # Transform to log-odds
    eps = 1e-6
    p_clipped = np.clip(predicted_train, eps, 1 - eps)
    log_odds = np.log(p_clipped / (1 - p_clipped)).reshape(-1, 1)

    lr = LogisticRegression(C=1e10, solver='lbfgs', max_iter=1000)
    lr.fit(log_odds, actual_train.astype(int))

    if predicted_test is not None:
        p_test = np.clip(predicted_test, eps, 1 - eps)
        lo_test = np.log(p_test / (1 - p_test)).reshape(-1, 1)
        return lr.predict_proba(lo_test)[:, 1]

    return lr.predict_proba(log_odds)[:, 1]


async def main():
    parser = argparse.ArgumentParser(description="Calibration Diagnosis")
    parser.add_argument("--season", type=int, default=2025)
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()

    try:
        print("⏳ Ejecutando walk-forward...")
        backtester = WalkForwardBacktester(db, BacktestConfig(), LambdaConfig())
        wf_result = await backtester.run(season=args.season)

        picks = wf_result.picks
        if not picks:
            print("❌ No picks generados")
            return

        predicted = np.array([p.model_prob for p in picks])
        actual = np.array([1.0 if p.result == "won" else 0.0 for p in picks])

        # ============================================================
        # PASO 1: Tabla de calibración raw
        # ============================================================
        print_calibration_table(predicted, actual, "PASO 1: CALIBRACIÓN RAW DEL MODELO")

        # Por liga
        leagues = {}
        for p in picks:
            leagues.setdefault(p.league_name, []).append(p)

        for league_name in sorted(leagues.keys()):
            lp = leagues[league_name]
            if len(lp) < 10:
                continue
            lp_pred = np.array([p.model_prob for p in lp])
            lp_act = np.array([1.0 if p.result == "won" else 0.0 for p in lp])
            print_calibration_table(lp_pred, lp_act, f"CALIBRACIÓN: {league_name}")

        # Por mercado
        for bet_type in ["OVER", "UNDER"]:
            mp = [p for p in picks if p.bet_type == bet_type]
            if len(mp) < 10:
                continue
            mp_pred = np.array([p.model_prob for p in mp])
            mp_act = np.array([1.0 if p.result == "won" else 0.0 for p in mp])
            print_calibration_table(mp_pred, mp_act, f"CALIBRACIÓN: {bet_type} 2.5")

        # ============================================================
        # PASO 2: Aplicar calibración probabilística
        # ============================================================
        print(f"\n{'='*65}")
        print("  PASO 2: CALIBRACIÓN PROBABILÍSTICA")
        print(f"{'='*65}")

        brier_raw = brier_score(predicted, actual)
        print(f"\nBrier RAW:       {brier_raw:.4f}")

        # Isotonic (in-sample — para diagnóstico, no producción)
        calibrated_iso = apply_isotonic(predicted, actual)
        brier_iso = brier_score(calibrated_iso, actual)
        print(f"Brier ISOTONIC:  {brier_iso:.4f}  (Δ = {brier_iso - brier_raw:+.4f})")

        # Platt scaling
        calibrated_platt = apply_platt_scaling(predicted, actual)
        brier_platt = brier_score(calibrated_platt, actual)
        print(f"Brier PLATT:     {brier_platt:.4f}  (Δ = {brier_platt - brier_raw:+.4f})")

        # Cross-validated isotonic (más realista)
        print(f"\n--- Cross-validated (5-fold) ---")
        from sklearn.model_selection import KFold
        kf = KFold(n_splits=5, shuffle=True, random_state=42)
        cv_iso_preds = np.zeros_like(predicted)
        cv_platt_preds = np.zeros_like(predicted)

        for train_idx, test_idx in kf.split(predicted):
            cv_iso_preds[test_idx] = apply_isotonic(
                predicted[train_idx], actual[train_idx], predicted[test_idx]
            )
            cv_platt_preds[test_idx] = apply_platt_scaling(
                predicted[train_idx], actual[train_idx], predicted[test_idx]
            )

        brier_cv_iso = brier_score(cv_iso_preds, actual)
        brier_cv_platt = brier_score(cv_platt_preds, actual)
        print(f"Brier CV-ISO:    {brier_cv_iso:.4f}  (Δ = {brier_cv_iso - brier_raw:+.4f})")
        print(f"Brier CV-PLATT:  {brier_cv_platt:.4f}  (Δ = {brier_cv_platt - brier_raw:+.4f})")

        # Tabla post-calibración
        best_name = "ISOTONIC" if brier_cv_iso < brier_cv_platt else "PLATT"
        best_preds = cv_iso_preds if brier_cv_iso < brier_cv_platt else cv_platt_preds
        print_calibration_table(best_preds, actual, f"POST-CALIBRACIÓN ({best_name} CV)")

        # ============================================================
        # PASO 3: Veredicto
        # ============================================================
        best_brier = min(brier_cv_iso, brier_cv_platt)
        print(f"\n{'='*65}")
        print("  PASO 3: VEREDICTO")
        print(f"{'='*65}")
        print(f"\nBrier RAW:          {brier_raw:.4f}")
        print(f"Mejor calibrado:    {best_brier:.4f} ({best_name} CV)")
        print(f"Mejora:             {brier_raw - best_brier:+.4f}")

        if best_brier < 0.25:
            print(f"\n✅ CON CALIBRACIÓN → Brier {best_brier:.4f} < 0.25 → SPRINT 2 APROBADO")
            print("   Siguiente paso: integrar calibrador en el pipeline de predicción")
        elif best_brier < 0.26:
            print(f"\n⚠️  CERCA → Brier {best_brier:.4f}. Calibración ayuda pero no suficiente.")
            print("   Revisar: lambdas, home advantage, attack/defense scaling")
        else:
            print(f"\n❌ CALIBRACIÓN NO SUFICIENTE → Brier {best_brier:.4f}")
            print("   El problema está en los lambdas, no solo en calibración.")
            print("   Revisar: home advantage, normalization, goal distribution")

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
