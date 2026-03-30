"""
Sprint 2 Go/No-Go Report — Validación estadística del modelo.

Ejecuta WalkForwardBacktester en dos modos:
1. RAW: sin calibración (baseline)
2. CALIBRADO: con isotonic regression walk-forward (sin leakage)

Genera las 5 verificaciones requeridas:
1. Recalcular edge con probabilidad calibrada
2. Comparar selección de picks raw vs calibrado
3. Medir por buckets después de calibrar
4. Validar que isotonic no sobreajusta (estabilidad)
5. Versionar el calibrador

Uso:
    py scripts/sprint2_report.py [--season 2025]
"""

import asyncio
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.backtest.config import BacktestConfig
from src.backtest.walk_forward import WalkForwardBacktester, WalkForwardResult
from src.backtest.calibration import CalibrationAnalyzer
from src.backtest.performance_analyzer import PerformanceAnalyzer
from src.prediction_models import LambdaConfig

import numpy as np


def brier_score(predicted, actual):
    return float(np.mean((predicted - actual) ** 2))


def print_calibration_buckets(predicted, actual, title=""):
    """Tabla de calibración con buckets enfocados en rango >50%."""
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
    print(f"{'Bucket':<10} {'Picks':>6} {'Prob Avg':>10} {'Win Rate':>10} {'Gap':>8} {'Dir'}")
    print("-" * 60)
    for lo, hi, label in buckets:
        mask = (predicted >= lo) & (predicted < hi)
        n = mask.sum()
        if n == 0:
            continue
        avg_p = predicted[mask].mean()
        win_r = actual[mask].mean()
        gap = avg_p - win_r
        d = "INFLADO" if gap > 0.02 else ("CONSERV" if gap < -0.02 else "OK")
        print(f"{label:<10} {n:>6} {avg_p:>9.1%} {win_r:>9.1%} {gap:>+7.1%}  {d}")
    print("-" * 60)
    total_gap = predicted.mean() - actual.mean()
    print(f"{'TOTAL':<10} {len(predicted):>6} {predicted.mean():>9.1%} {actual.mean():>9.1%} {total_gap:>+7.1%}")
    print(f"Brier Score: {brier_score(predicted, actual):.4f}")


def print_league_comparison(raw_result, cal_result):
    """Comparación por liga: raw vs calibrado."""
    print(f"\n{'='*80}")
    print("  COMPARACION POR LIGA: RAW vs CALIBRADO")
    print(f"{'='*80}")
    cal_picks = [p for p in cal_result.picks if p.model_prob_calibrated is not None]
    raw_picks = raw_result.picks
    raw_by_league = {}
    for p in raw_picks:
        raw_by_league.setdefault(p.league_name, []).append(p)
    cal_by_league = {}
    for p in cal_picks:
        cal_by_league.setdefault(p.league_name, []).append(p)
    all_leagues = sorted(set(list(raw_by_league.keys()) + list(cal_by_league.keys())))
    print(f"\n{'Liga':<25} {'N_raw':>6} {'N_cal':>6} {'Brier_R':>8} {'Brier_C':>8} {'ROI_R':>8} {'ROI_C':>8} {'Hit_R':>7} {'Hit_C':>7}")
    print("-" * 100)
    for league in all_leagues:
        rp = raw_by_league.get(league, [])
        cp = cal_by_league.get(league, [])
        n_raw, n_cal = len(rp), len(cp)
        if n_raw > 0:
            r_pred = np.array([p.model_prob_raw or p.model_prob for p in rp])
            r_act = np.array([1.0 if p.result == "won" else 0.0 for p in rp])
            brier_r = brier_score(r_pred, r_act)
            roi_r = sum(p.profit_loss or 0 for p in rp) / (n_raw * 5000) * 100
            hit_r = sum(1 for p in rp if p.result == "won") / n_raw * 100
        else:
            brier_r = roi_r = hit_r = 0
        if n_cal > 0:
            c_pred = np.array([p.model_prob_calibrated for p in cp])
            c_act = np.array([1.0 if p.result == "won" else 0.0 for p in cp])
            brier_c = brier_score(c_pred, c_act)
            roi_c = sum(p.profit_loss or 0 for p in cp) / (n_cal * 5000) * 100
            hit_c = sum(1 for p in cp if p.result == "won") / n_cal * 100
        else:
            brier_c = roi_c = hit_c = 0
        print(f"{league:<25} {n_raw:>6} {n_cal:>6} {brier_r:>7.4f} {brier_c:>7.4f} {roi_r:>+7.1f}% {roi_c:>+7.1f}% {hit_r:>6.1f}% {hit_c:>6.1f}%")


def print_pick_survival(raw_result, cal_result):
    """Verificacion 2: Comparar seleccion de picks raw vs calibrado."""
    print(f"\n{'='*65}")
    print("  VERIFICACION 2: SUPERVIVENCIA DE PICKS (RAW vs CALIBRADO)")
    print(f"{'='*65}")
    raw_ids = {p.match_id for p in raw_result.picks}
    cal_picks = [p for p in cal_result.picks if p.model_prob_calibrated is not None]
    cal_ids = {p.match_id for p in cal_picks}
    cal_pos = [p for p in cal_picks if p.edge > 0]
    cal_strong = [p for p in cal_picks if p.edge >= 0.10]
    print(f"\n  Picks RAW totales:                    {len(raw_ids)}")
    print(f"  Picks con calibracion aplicada:       {len(cal_ids)}")
    print(f"  Picks con edge calibrado > 0%:        {len(cal_pos)}")
    print(f"  Picks con edge calibrado >= 10%:      {len(cal_strong)}")
    print(f"  Picks que desaparecen (edge <= 0):    {len(cal_ids) - len(cal_pos)}")
    if cal_pos:
        roi = sum(p.profit_loss or 0 for p in cal_pos) / (len(cal_pos) * 5000) * 100
        hit = sum(1 for p in cal_pos if p.result == "won") / len(cal_pos) * 100
        print(f"\n  ROI picks edge_cal > 0%:              {roi:+.2f}%")
        print(f"  Hit rate picks edge_cal > 0%:         {hit:.1f}%")
    if cal_strong:
        roi = sum(p.profit_loss or 0 for p in cal_strong) / (len(cal_strong) * 5000) * 100
        hit = sum(1 for p in cal_strong if p.result == "won") / len(cal_strong) * 100
        print(f"\n  ROI picks edge_cal >= 10%:            {roi:+.2f}%")
        print(f"  Hit rate picks edge_cal >= 10%:       {hit:.1f}%")
    if cal_picks:
        edges = np.array([p.edge for p in cal_picks])
        print(f"\n  Edge calibrado: media={edges.mean():+.1%}, mediana={np.median(edges):+.1%}, "
              f"min={edges.min():+.1%}, max={edges.max():+.1%}")


def print_stability(cal_result):
    """Verificacion 4: Validar que isotonic no sobreajusta."""
    print(f"\n{'='*65}")
    print("  VERIFICACION 4: ESTABILIDAD DEL CALIBRADOR")
    print(f"{'='*65}")
    cal_picks = [p for p in cal_result.picks if p.model_prob_calibrated is not None]
    if not cal_picks:
        print("  No hay picks calibrados.")
        return
    n = len(cal_picks)
    t = n // 3
    periods = [
        ("Periodo 1 (inicio)", cal_picks[:t]),
        ("Periodo 2 (medio)", cal_picks[t:2*t]),
        ("Periodo 3 (final)", cal_picks[2*t:]),
    ]
    print(f"\n{'Periodo':<25} {'N':>5} {'Brier_raw':>10} {'Brier_cal':>10} {'Delta':>8} {'Hit%':>7}")
    print("-" * 70)
    improvements = []
    for name, picks in periods:
        if not picks:
            continue
        raw = np.array([p.model_prob_raw for p in picks])
        cal = np.array([p.model_prob_calibrated for p in picks])
        act = np.array([1.0 if p.result == "won" else 0.0 for p in picks])
        b_raw = brier_score(raw, act)
        b_cal = brier_score(cal, act)
        hit = sum(1 for p in picks if p.result == "won") / len(picks) * 100
        improvements.append(b_cal < b_raw)
        print(f"{name:<25} {len(picks):>5} {b_raw:>9.4f} {b_cal:>9.4f} {b_cal - b_raw:>+7.4f} {hit:>6.1f}%")
    all_cal = np.array([p.model_prob_calibrated for p in cal_picks])
    all_raw = np.array([p.model_prob_raw for p in cal_picks])
    print(f"\n  Rango prob RAW:        [{all_raw.min():.3f}, {all_raw.max():.3f}]")
    print(f"  Rango prob CALIBRADA:  [{all_cal.min():.3f}, {all_cal.max():.3f}]")
    print(f"  Valores unicos cal:    {len(np.unique(np.round(all_cal, 4)))}")
    rango_raw = all_raw.max() - all_raw.min()
    rango_cal = all_cal.max() - all_cal.min()
    print(f"  Compresion de rango:   {rango_raw - rango_cal:.3f}")
    if all(improvements):
        print(f"\n  OK: Calibracion mejora Brier en TODOS los periodos")
    else:
        print(f"\n  WARN: Calibracion NO mejora en todos los periodos")


def print_league_comparison(raw_result, cal_result):
    """Comparacion por liga: raw vs calibrado."""
    print(f"\n{'='*80}")
    print("  COMPARACION POR LIGA: RAW vs CALIBRADO")
    print(f"{'='*80}")
    cal_picks = [p for p in cal_result.picks if p.model_prob_calibrated is not None]
    raw_picks = raw_result.picks
    raw_by_lg = {}
    for p in raw_picks:
        raw_by_lg.setdefault(p.league_name, []).append(p)
    cal_by_lg = {}
    for p in cal_picks:
        cal_by_lg.setdefault(p.league_name, []).append(p)
    all_lg = sorted(set(list(raw_by_lg.keys()) + list(cal_by_lg.keys())))
    hdr = f"{'Liga':<25} {'N_raw':>6} {'N_cal':>6} {'Brier_R':>8} {'Brier_C':>8} {'ROI_R':>8} {'ROI_C':>8} {'Hit_R':>7} {'Hit_C':>7}"
    print(f"\n{hdr}")
    print("-" * len(hdr))
    for lg in all_lg:
        rp = raw_by_lg.get(lg, [])
        cp = cal_by_lg.get(lg, [])
        nr, nc = len(rp), len(cp)
        if nr > 0:
            rpr = np.array([p.model_prob_raw or p.model_prob for p in rp])
            ract = np.array([1.0 if p.result == "won" else 0.0 for p in rp])
            br = brier_score(rpr, ract)
            roir = sum(p.profit_loss or 0 for p in rp) / (nr * 5000) * 100
            hitr = sum(1 for p in rp if p.result == "won") / nr * 100
        else:
            br = roir = hitr = 0
        if nc > 0:
            cpr = np.array([p.model_prob_calibrated for p in cp])
            cact = np.array([1.0 if p.result == "won" else 0.0 for p in cp])
            bc = brier_score(cpr, cact)
            roic = sum(p.profit_loss or 0 for p in cp) / (nc * 5000) * 100
            hitc = sum(1 for p in cp if p.result == "won") / nc * 100
        else:
            bc = roic = hitc = 0
        print(f"{lg:<25} {nr:>6} {nc:>6} {br:>7.4f} {bc:>7.4f} {roir:>+7.1f}% {roic:>+7.1f}% {hitr:>6.1f}% {hitc:>6.1f}%")


async def main():
    parser = argparse.ArgumentParser(description="Sprint 2 Go/No-Go Report")
    parser.add_argument("--season", type=int, default=2025)
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()

    try:
        backtest_config = BacktestConfig()
        lambda_config = LambdaConfig()

        print("=" * 70)
        print(f"SPRINT 2 — VALIDACION ESTADISTICA (season={args.season})")
        print("=" * 70)

        # ============================================================
        # PASO 1: Walk-forward RAW (sin calibracion)
        # ============================================================
        print("\n[1/4] Ejecutando walk-forward RAW...")
        bt_raw = WalkForwardBacktester(db, backtest_config, lambda_config,
                                       enable_calibration=False)
        raw_result = await bt_raw.run(season=args.season)

        print(f"   Partidos evaluados: {raw_result.total_matches_evaluated}")
        print(f"   Picks generados:    {len(raw_result.picks)}")
        print(f"   Skipped (datos):    {raw_result.skipped_insufficient_data}")
        print(f"   Skipped (sin odds): {raw_result.skipped_no_odds}")

        if not raw_result.picks:
            print("\nNo se generaron picks. No se puede continuar.")
            return

        # Metricas RAW
        raw_pred = np.array([p.model_prob for p in raw_result.picks])
        raw_act = np.array([1.0 if p.result == "won" else 0.0 for p in raw_result.picks])
        brier_raw = brier_score(raw_pred, raw_act)
        roi_raw = sum(p.profit_loss or 0 for p in raw_result.picks) / (len(raw_result.picks) * 5000) * 100
        hit_raw = sum(1 for p in raw_result.picks if p.result == "won") / len(raw_result.picks) * 100

        print(f"\n   Brier RAW:   {brier_raw:.4f}")
        print(f"   ROI RAW:     {roi_raw:+.2f}%")
        print(f"   Hit Rate:    {hit_raw:.1f}%")

        # Verificacion 3: Buckets RAW
        print_calibration_buckets(raw_pred, raw_act, "VERIFICACION 3a: BUCKETS RAW")

        # ============================================================
        # PASO 2: Walk-forward CALIBRADO (isotonic walk-forward)
        # ============================================================
        print("\n[2/4] Ejecutando walk-forward CALIBRADO (isotonic)...")
        bt_cal = WalkForwardBacktester(db, backtest_config, lambda_config,
                                       enable_calibration=True,
                                       calibration_min_samples=30)
        cal_result = await bt_cal.run(season=args.season)

        cal_picks_with_cal = [p for p in cal_result.picks if p.model_prob_calibrated is not None]
        print(f"   Picks totales:      {len(cal_result.picks)}")
        print(f"   Picks calibrados:   {len(cal_picks_with_cal)}")

        if cal_picks_with_cal:
            cal_pred = np.array([p.model_prob_calibrated for p in cal_picks_with_cal])
            cal_act = np.array([1.0 if p.result == "won" else 0.0 for p in cal_picks_with_cal])
            brier_cal = brier_score(cal_pred, cal_act)
            roi_cal = sum(p.profit_loss or 0 for p in cal_picks_with_cal) / (len(cal_picks_with_cal) * 5000) * 100
            hit_cal = sum(1 for p in cal_picks_with_cal if p.result == "won") / len(cal_picks_with_cal) * 100

            print(f"\n   Brier CALIBRADO: {brier_cal:.4f}")
            print(f"   ROI CALIBRADO:   {roi_cal:+.2f}%")
            print(f"   Hit Rate:        {hit_cal:.1f}%")
            print(f"   Mejora Brier:    {brier_raw - brier_cal:+.4f}")

            # Verificacion 3b: Buckets post-calibracion
            print_calibration_buckets(cal_pred, cal_act, "VERIFICACION 3b: BUCKETS POST-CALIBRACION")
        else:
            brier_cal = None
            print("\n   No hay picks calibrados suficientes.")

        # ============================================================
        # PASO 3: Verificaciones detalladas
        # ============================================================
        print("\n[3/4] Verificaciones detalladas...")

        # V1: Edge recalculado (ya hecho en walk-forward calibrado)
        print(f"\n{'='*65}")
        print("  VERIFICACION 1: EDGE RECALCULADO CON PROB CALIBRADA")
        print(f"{'='*65}")
        if cal_picks_with_cal:
            raw_edges = np.array([p.model_prob_raw - (1.0 / p.market_odds) for p in cal_picks_with_cal])
            cal_edges = np.array([p.edge for p in cal_picks_with_cal])
            print(f"  Edge RAW:        media={raw_edges.mean():+.1%}, mediana={np.median(raw_edges):+.1%}")
            print(f"  Edge CALIBRADO:  media={cal_edges.mean():+.1%}, mediana={np.median(cal_edges):+.1%}")
            print(f"  Reduccion media: {raw_edges.mean() - cal_edges.mean():+.1%}")

        # V2: Supervivencia de picks
        print_pick_survival(raw_result, cal_result)

        # V4: Estabilidad
        print_stability(cal_result)

        # V5: Version del calibrador
        print(f"\n{'='*65}")
        print("  VERIFICACION 5: VERSIONAMIENTO DEL CALIBRADOR")
        print(f"{'='*65}")
        if cal_picks_with_cal:
            last = cal_picks_with_cal[-1]
            print(f"  Ultimo calibrador: {last.calibration_version}")
            print(f"  Metodo:            {last.calibration_method}")
            if cal_result.calibration_metadata:
                meta = cal_result.calibration_metadata
                print(f"  Training samples:  {meta.training_samples}")
                if meta.brier_raw is not None:
                    print(f"  Brier in-sample:   raw={meta.brier_raw:.4f}, cal={meta.brier_calibrated:.4f}")

        # Comparacion por liga
        print_league_comparison(raw_result, cal_result)

        # ============================================================
        # PASO 4: Performance report y Go/No-Go
        # ============================================================
        print("\n[4/4] Performance report...")
        perf = PerformanceAnalyzer()
        report = perf.generate_report(raw_result)
        print(report)

        # Go/No-Go final
        print(f"\n{'='*70}")
        print("  VEREDICTO SPRINT 2")
        print(f"{'='*70}")
        print(f"\n  Brier RAW:        {brier_raw:.4f}")
        if brier_cal is not None:
            print(f"  Brier CALIBRADO:  {brier_cal:.4f}")
            print(f"  Mejora:           {brier_raw - brier_cal:+.4f}")
            best = min(brier_raw, brier_cal)
            method = "calibrado" if brier_cal < brier_raw else "raw"
        else:
            best = brier_raw
            method = "raw"

        print(f"\n  Mejor Brier:      {best:.4f} ({method})")

        if best < 0.25:
            print(f"\n  PROCEDER a Sprint 3 (Brier {best:.4f} < 0.25)")
            if method == "calibrado":
                print("  Recomendacion: integrar calibrador isotonic en pipeline de produccion")
        elif best < 0.26:
            print(f"\n  CERCA del umbral (Brier {best:.4f}). Revisar lambdas y calibracion.")
        else:
            print(f"\n  NO PROCEDER (Brier {best:.4f} >= 0.25)")
            if brier_cal is not None and brier_cal < brier_raw:
                print("  La calibracion ayuda pero no es suficiente.")
                print("  Revisar: lambdas, home advantage, attack/defense scaling")

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
