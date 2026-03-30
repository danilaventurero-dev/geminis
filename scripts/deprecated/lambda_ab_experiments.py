"""
Experimentos A/B de Lambda — Domar la capa reciente.

Baseline: config actual (v1.0.0)
Exp A: Solo clamp reciente [0.75, 1.35]
Exp B: Clamp reciente + peso 80/20
Exp C: Clamp reciente + peso 80/20 + smoothing reciente fw=6
Exp D: Exp C + clamp estructural [0.60, 1.60]

Metricas por experimento:
- Brier raw, Brier calibrado (isotonic WF)
- ROI, hit rate, picks generados
- Distribucion de lambdas (avg, >2.2, >2.5)
- Distribucion de probabilidades raw
- Buckets de calibracion
- ROI por liga

Uso:
    py scripts/lambda_ab_experiments.py [--season 2025]
"""

import asyncio
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

import numpy as np
from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.backtest.config import BacktestConfig
from src.backtest.walk_forward import WalkForwardBacktester, WalkForwardResult
from src.prediction_models import LambdaConfig


EXPERIMENTS = {
    "BASELINE": LambdaConfig(
        season_weight=0.70, recent_weight=0.30,
        fallback_weight=5.0, fallback_weight_recent=3.0,
        ratio_min=0.50, ratio_max=1.80,
        ratio_min_recent=0.50, ratio_max_recent=1.80,  # sin clamp extra
        model_version="baseline_v1.0.0",
    ),
    "EXP_A": LambdaConfig(
        season_weight=0.70, recent_weight=0.30,
        fallback_weight=5.0, fallback_weight_recent=3.0,
        ratio_min=0.50, ratio_max=1.80,
        ratio_min_recent=0.75, ratio_max_recent=1.35,  # clamp reciente
        model_version="exp_a_clamp_recent",
    ),
    "EXP_B": LambdaConfig(
        season_weight=0.80, recent_weight=0.20,  # bajar peso reciente
        fallback_weight=5.0, fallback_weight_recent=3.0,
        ratio_min=0.50, ratio_max=1.80,
        ratio_min_recent=0.75, ratio_max_recent=1.35,
        model_version="exp_b_clamp+weight",
    ),
    "EXP_C": LambdaConfig(
        season_weight=0.80, recent_weight=0.20,
        fallback_weight=5.0, fallback_weight_recent=6.0,  # mas smoothing reciente
        ratio_min=0.50, ratio_max=1.80,
        ratio_min_recent=0.75, ratio_max_recent=1.35,
        model_version="exp_c_clamp+weight+smooth",
    ),
    "EXP_D": LambdaConfig(
        season_weight=0.80, recent_weight=0.20,
        fallback_weight=5.0, fallback_weight_recent=6.0,
        ratio_min=0.60, ratio_max=1.60,  # clamp estructural mas apretado
        ratio_min_recent=0.75, ratio_max_recent=1.35,
        model_version="exp_d_full",
    ),
}


def brier(pred, act):
    return float(np.mean((pred - act) ** 2))


def print_experiment_results(name, raw_result, cal_result):
    """Imprime metricas de un experimento."""
    picks = raw_result.picks
    n = len(picks)
    if n == 0:
        print(f"\n  {name}: 0 picks generados")
        return

    pred = np.array([p.model_prob for p in picks])
    act = np.array([1.0 if p.result == "won" else 0.0 for p in picks])
    lambdas_h = np.array([p.lambda_home for p in picks if p.lambda_home])
    lambdas_a = np.array([p.lambda_away for p in picks if p.lambda_away])
    all_lambdas = np.concatenate([lambdas_h, lambdas_a])

    b_raw = brier(pred, act)
    roi = sum(p.profit_loss or 0 for p in picks) / (n * 5000) * 100
    hit = sum(1 for p in picks if p.result == "won") / n * 100

    # Calibrado
    cal_picks = [p for p in cal_result.picks if p.model_prob_calibrated is not None]
    if cal_picks:
        cal_pred = np.array([p.model_prob_calibrated for p in cal_picks])
        cal_act = np.array([1.0 if p.result == "won" else 0.0 for p in cal_picks])
        b_cal = brier(cal_pred, cal_act)
        roi_cal = sum(p.profit_loss or 0 for p in cal_picks) / (len(cal_picks) * 5000) * 100
        # Picks que pierden edge tras calibracion
        lost_edge = sum(1 for p in cal_picks if p.edge <= 0)
        pct_lost = lost_edge / len(cal_picks) * 100
    else:
        b_cal = None
        roi_cal = None
        lost_edge = 0
        pct_lost = 0

    print(f"\n{'='*70}")
    print(f"  {name}")
    print(f"{'='*70}")
    print(f"  Picks: {n}  |  Brier RAW: {b_raw:.4f}  |  ROI: {roi:+.2f}%  |  Hit: {hit:.1f}%")
    if b_cal is not None:
        print(f"  Brier CAL: {b_cal:.4f}  |  ROI CAL: {roi_cal:+.2f}%  |  Pierden edge: {lost_edge}/{len(cal_picks)} ({pct_lost:.0f}%)")
    print(f"  Prob RAW: avg={pred.mean():.1%}, med={np.median(pred):.1%}, [{pred.min():.1%}, {pred.max():.1%}]")
    if len(all_lambdas) > 0:
        print(f"  Lambdas: avg={all_lambdas.mean():.3f}, >2.2={np.sum(all_lambdas > 2.2)}, >2.5={np.sum(all_lambdas > 2.5)}")

    # Buckets
    buckets = [(0.00, 0.50, "<50%"), (0.50, 0.55, "50-55"), (0.55, 0.60, "55-60"),
               (0.60, 0.65, "60-65"), (0.65, 0.70, "65-70"), (0.70, 1.01, "70+")]
    print(f"  {'Bucket':<8} {'N':>4} {'Prob':>6} {'Win':>6} {'Gap':>7}")
    for lo, hi, label in buckets:
        mask = (pred >= lo) & (pred < hi)
        nn = mask.sum()
        if nn == 0:
            continue
        avg_p = pred[mask].mean()
        win_r = act[mask].mean()
        gap = avg_p - win_r
        print(f"  {label:<8} {nn:>4} {avg_p:>5.1%} {win_r:>5.1%} {gap:>+6.1%}")

    # ROI por liga
    by_lg = {}
    for p in picks:
        by_lg.setdefault(p.league_name, []).append(p)
    print(f"  {'Liga':<25} {'N':>4} {'ROI':>8} {'Hit':>6} {'Brier':>7}")
    for lg in sorted(by_lg.keys()):
        lp = by_lg[lg]
        nl = len(lp)
        lp_pred = np.array([p.model_prob for p in lp])
        lp_act = np.array([1.0 if p.result == "won" else 0.0 for p in lp])
        lr = sum(p.profit_loss or 0 for p in lp) / (nl * 5000) * 100
        lh = sum(1 for p in lp if p.result == "won") / nl * 100
        lb = brier(lp_pred, lp_act)
        print(f"  {lg:<25} {nl:>4} {lr:>+7.1f}% {lh:>5.1f}% {lb:>6.4f}")


def print_comparison_table(results):
    """Tabla resumen comparativa de todos los experimentos."""
    print(f"\n{'='*90}")
    print("  TABLA COMPARATIVA")
    print(f"{'='*90}")
    hdr = f"  {'Exp':<12} {'Picks':>5} {'Brier_R':>8} {'Brier_C':>8} {'ROI_R':>8} {'ROI_C':>8} {'Hit%':>6} {'%Lost':>6} {'Avg_P':>7} {'Avg_L':>6}"
    print(hdr)
    print("  " + "-" * (len(hdr) - 2))

    for name, (raw_r, cal_r) in results.items():
        picks = raw_r.picks
        n = len(picks)
        if n == 0:
            print(f"  {name:<12} {'0':>5}")
            continue
        pred = np.array([p.model_prob for p in picks])
        act = np.array([1.0 if p.result == "won" else 0.0 for p in picks])
        b_raw = brier(pred, act)
        roi_r = sum(p.profit_loss or 0 for p in picks) / (n * 5000) * 100
        hit = sum(1 for p in picks if p.result == "won") / n * 100
        avg_p = pred.mean() * 100
        lams = [p.lambda_home for p in picks if p.lambda_home] + [p.lambda_away for p in picks if p.lambda_away]
        avg_l = np.mean(lams) if lams else 0

        cal_picks = [p for p in cal_r.picks if p.model_prob_calibrated is not None]
        if cal_picks:
            cp = np.array([p.model_prob_calibrated for p in cal_picks])
            ca = np.array([1.0 if p.result == "won" else 0.0 for p in cal_picks])
            b_cal = brier(cp, ca)
            roi_c = sum(p.profit_loss or 0 for p in cal_picks) / (len(cal_picks) * 5000) * 100
            pct_lost = sum(1 for p in cal_picks if p.edge <= 0) / len(cal_picks) * 100
        else:
            b_cal = 0
            roi_c = 0
            pct_lost = 0

        print(f"  {name:<12} {n:>5} {b_raw:>7.4f} {b_cal:>7.4f} {roi_r:>+7.1f}% {roi_c:>+7.1f}% {hit:>5.1f}% {pct_lost:>5.0f}% {avg_p:>6.1f}% {avg_l:>5.3f}")


async def main():
    parser = argparse.ArgumentParser(description="Lambda A/B Experiments")
    parser.add_argument("--season", type=int, default=2025)
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()

    try:
        backtest_config = BacktestConfig()
        results = {}

        print("=" * 70)
        print(f"LAMBDA A/B EXPERIMENTS (season={args.season})")
        print("=" * 70)

        for exp_name, lambda_cfg in EXPERIMENTS.items():
            print(f"\n>>> Ejecutando {exp_name} ({lambda_cfg.model_version})...")

            # RAW
            bt_raw = WalkForwardBacktester(db, backtest_config, lambda_cfg,
                                           enable_calibration=False)
            raw_r = await bt_raw.run(season=args.season)

            # CALIBRADO
            bt_cal = WalkForwardBacktester(db, backtest_config, lambda_cfg,
                                           enable_calibration=True,
                                           calibration_min_samples=30)
            cal_r = await bt_cal.run(season=args.season)

            results[exp_name] = (raw_r, cal_r)
            print_experiment_results(exp_name, raw_r, cal_r)

        # Tabla comparativa final
        print_comparison_table(results)

        # Recomendacion
        print(f"\n{'='*70}")
        print("  RECOMENDACION")
        print(f"{'='*70}")
        best_name = None
        best_brier = 999
        for name, (raw_r, cal_r) in results.items():
            cal_picks = [p for p in cal_r.picks if p.model_prob_calibrated is not None]
            if cal_picks:
                cp = np.array([p.model_prob_calibrated for p in cal_picks])
                ca = np.array([1.0 if p.result == "won" else 0.0 for p in cal_picks])
                b = brier(cp, ca)
            else:
                pred = np.array([p.model_prob for p in raw_r.picks])
                act = np.array([1.0 if p.result == "won" else 0.0 for p in raw_r.picks])
                b = brier(pred, act) if len(raw_r.picks) > 0 else 999
            if b < best_brier:
                best_brier = b
                best_name = name

        print(f"  Mejor experimento: {best_name} (Brier calibrado: {best_brier:.4f})")
        if best_brier < 0.25:
            print(f"  APROBADO: Brier {best_brier:.4f} < 0.25")
        else:
            print(f"  NO APROBADO: Brier {best_brier:.4f} >= 0.25")

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
