"""
Sprint 3 Go/No-Go Report — Mejora del modelo.

Ejecuta las 3 evaluaciones de Sprint 3:
1. Dixon-Coles: compara Poisson independiente vs Dixon-Coles con rho
2. Truncamiento: analiza si MAX_GOALS=8 es suficiente
3. Pesos: evalúa combinaciones de pesos temporada/reciente

Genera recomendación de versión ganadora con justificación por Brier Score.

Uso:
    py scripts/sprint3_report.py [--season 2025] [--rho -0.03]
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
from src.backtest.walk_forward import WalkForwardBacktester
from src.backtest.calibration import CalibrationAnalyzer
from src.backtest.truncation_analyzer import TruncationAnalyzer
from src.backtest.weight_optimizer import WeightOptimizer
from src.prediction_models import LambdaConfig


def brier_score(predicted, actual):
    return float(np.mean((predicted - actual) ** 2))


def picks_metrics(picks, stake=5000.0):
    """Calcula métricas básicas de una lista de picks."""
    if not picks:
        return {"count": 0, "brier": None, "roi": None, "hit": None}

    probs = np.array([p.model_prob_raw if p.model_prob_raw is not None else p.model_prob for p in picks])
    outcomes = np.array([1.0 if p.result == "won" else 0.0 for p in picks])
    total_profit = sum(p.profit_loss or 0 for p in picks)
    total_staked = len(picks) * stake
    won = sum(1 for p in picks if p.result == "won")

    return {
        "count": len(picks),
        "brier": brier_score(probs, outcomes),
        "roi": total_profit / total_staked * 100 if total_staked > 0 else 0,
        "hit": won / len(picks) * 100 if picks else 0,
        "profit": total_profit,
    }


async def run_dixon_coles_comparison(db, backtest_config, season, rho_values):
    """Sección 1: Comparación Poisson independiente vs Dixon-Coles."""
    print("=" * 70)
    print("1. DIXON-COLES: Poisson independiente vs corregido")
    print("=" * 70)

    results = {}

    for rho in [0.0] + rho_values:
        label = "Baseline (rho=0)" if rho == 0.0 else f"Dixon-Coles (rho={rho})"
        print(f"\n  Ejecutando walk-forward: {label}...")

        config = LambdaConfig(rho_dixon_coles=rho)
        bt = WalkForwardBacktester(db, backtest_config, config, enable_calibration=False)
        wf = await bt.run(season=season)

        m = picks_metrics(wf.picks)
        results[rho] = m

        print(f"    Picks: {m['count']}")
        if m['brier'] is not None:
            print(f"    Brier: {m['brier']:.4f}")
            print(f"    ROI:   {m['roi']:+.2f}%")
            print(f"    Hit:   {m['hit']:.1f}%")

    # Tabla comparativa
    print(f"\n  {'Variante':<25} {'Picks':>6} {'Brier':>8} {'ROI':>8} {'Hit':>6}")
    print("  " + "-" * 55)
    for rho, m in results.items():
        label = "Baseline (rho=0)" if rho == 0.0 else f"Dixon-Coles (rho={rho})"
        if m['brier'] is not None:
            print(f"  {label:<25} {m['count']:>6} {m['brier']:>8.4f} {m['roi']:>+7.2f}% {m['hit']:>5.1f}%")
        else:
            print(f"  {label:<25} {m['count']:>6} {'N/A':>8} {'N/A':>8} {'N/A':>6}")

    return results


async def run_truncation_analysis(db, backtest_config, season):
    """Sección 2: Análisis de truncamiento."""
    print("\n" + "=" * 70)
    print("2. TRUNCAMIENTO: Análisis de MAX_GOALS")
    print("=" * 70)

    # Ejecutar walk-forward baseline para obtener lambdas
    print("\n  Ejecutando walk-forward para extraer lambdas...")
    config = LambdaConfig()
    bt = WalkForwardBacktester(db, backtest_config, config, enable_calibration=False)
    wf = await bt.run(season=season)

    lambdas = []
    for pick in wf.picks:
        if pick.lambda_home is not None:
            lambdas.append(pick.lambda_home)
        if pick.lambda_away is not None:
            lambdas.append(pick.lambda_away)

    if not lambdas:
        print("  No hay lambdas disponibles para analizar.")
        return None

    analyzer = TruncationAnalyzer()
    result = analyzer.analyze(lambdas, current_max_goals=8)

    print(f"\n  Lambdas analizados:     {result.total_lambdas_analyzed}")
    print(f"  MAX_GOALS actual:       {result.current_max_goals}")
    print(f"  Masa perdida promedio:  {result.avg_mass_lost:.6f} ({result.avg_mass_lost*100:.4f}%)")
    print(f"  Masa perdida máxima:    {result.max_mass_lost:.6f} ({result.max_mass_lost*100:.4f}%)")
    print(f"  Lambdas > 1% perdida:   {result.lambdas_above_threshold} ({result.pct_above_threshold:.1%})")
    print(f"  Necesita aumento:       {'SÍ' if result.needs_increase else 'NO'}")
    print(f"  MAX_GOALS recomendado:  {result.recommended_max_goals}")
    print(f"  Factor computación:     {result.computation_factor:.2f}x")

    return result


async def run_weight_optimization(db, backtest_config, season, sprint2_brier, sprint2_picks):
    """Sección 3: Optimización de pesos."""
    print("\n" + "=" * 70)
    print("3. PESOS: Optimización temporada/reciente")
    print("=" * 70)

    optimizer = WeightOptimizer(
        db=db,
        backtest_config=backtest_config,
        sprint2_brier_score=sprint2_brier,
        sprint2_picks_count=sprint2_picks,
    )

    error = optimizer.validate_preconditions()
    if error:
        print(f"\n  ⚠ Precondiciones no cumplidas: {error}")
        print("  Saltando optimización de pesos.")
        return None

    print("\n  Ejecutando walk-forward para 5 combinaciones de pesos...")
    print("  (esto puede tomar varios minutos)\n")

    result = await optimizer.optimize(season=season)

    if result.combinations:
        print(f"  {'Pesos':<12} {'Picks':>6} {'Brier':>8} {'LL':>10} {'ROI':>8} {'Hit':>6}")
        print("  " + "-" * 52)
        for c in sorted(result.combinations, key=lambda x: x.brier_score):
            marker = " ◀ actual" if abs(c.season_weight - 0.80) < 1e-9 else ""
            marker = " ◀ MEJOR" if c == result.best_combination else marker
            print(f"  {c.season_weight:.0%}/{c.recent_weight:.0%}      {c.picks_count:>6} {c.brier_score:>8.4f} {c.log_likelihood:>10.1f} {c.roi:>+7.2f}% {c.hit_rate:>5.1%}{marker}")

    print(f"\n  Recomendación: {result.recommendation}")
    return result


async def main():
    parser = argparse.ArgumentParser(description="Sprint 3 Go/No-Go Report")
    parser.add_argument("--season", type=int, default=2025)
    parser.add_argument("--rho", type=float, nargs="+", default=[-0.03, -0.05, -0.10],
                        help="Valores de rho Dixon-Coles a evaluar")
    parser.add_argument("--sprint2-brier", type=float, default=0.2491,
                        help="Brier Score calibrado de Sprint 2")
    parser.add_argument("--sprint2-picks", type=int, default=240,
                        help="Número de picks de Sprint 2")
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()

    try:
        backtest_config = BacktestConfig()

        print("=" * 70)
        print(f"SPRINT 3 — MEJORA DEL MODELO (season={args.season})")
        print(f"Baseline: LambdaConfig V2.0.0 (EXP_B), Brier calibrado={args.sprint2_brier:.4f}")
        print("=" * 70)

        # 1. Dixon-Coles
        dc_results = await run_dixon_coles_comparison(db, backtest_config, args.season, args.rho)

        # 2. Truncamiento
        trunc_result = await run_truncation_analysis(db, backtest_config, args.season)

        # 3. Pesos
        weight_result = await run_weight_optimization(
            db, backtest_config, args.season, args.sprint2_brier, args.sprint2_picks
        )

        # ============================================================
        # RECOMENDACIÓN FINAL
        # ============================================================
        print("\n" + "=" * 70)
        print("RECOMENDACIÓN FINAL SPRINT 3")
        print("=" * 70)

        baseline_brier = dc_results.get(0.0, {}).get("brier")
        changes = []

        # Dixon-Coles
        if dc_results:
            best_rho = min(
                [(rho, m) for rho, m in dc_results.items() if rho != 0.0 and m.get("brier") is not None],
                key=lambda x: x[1]["brier"],
                default=(None, None),
            )
            if best_rho[0] is not None and baseline_brier is not None:
                improvement = baseline_brier - best_rho[1]["brier"]
                if improvement > 0.005:
                    changes.append(f"Adoptar Dixon-Coles rho={best_rho[0]} (Brier mejora {improvement:+.4f})")
                    print(f"\n  ✅ Dixon-Coles rho={best_rho[0]}: mejora Brier {improvement:+.4f}")
                else:
                    print(f"\n  ➖ Dixon-Coles: sin mejora significativa (Δ={improvement:+.4f})")

        # Truncamiento
        if trunc_result:
            if trunc_result.needs_increase:
                changes.append(f"Aumentar MAX_GOALS a {trunc_result.recommended_max_goals}")
                print(f"  ✅ Truncamiento: aumentar MAX_GOALS a {trunc_result.recommended_max_goals}")
            else:
                print(f"  ➖ Truncamiento: MAX_GOALS=8 es suficiente")

        # Pesos
        if weight_result and weight_result.improvement_significant:
            best = weight_result.best_combination
            changes.append(f"Cambiar pesos a {best.season_weight:.0%}/{best.recent_weight:.0%}")
            print(f"  ✅ Pesos: cambiar a {best.season_weight:.0%}/{best.recent_weight:.0%}")
        elif weight_result:
            print(f"  ➖ Pesos: mantener 80%/20% actual")

        if changes:
            print(f"\n  CAMBIOS RECOMENDADOS:")
            for i, c in enumerate(changes, 1):
                print(f"    {i}. {c}")
        else:
            print(f"\n  MANTENER configuración actual (LambdaConfig V2.0.0).")
            print(f"  Ninguna variante mejora significativamente el Brier Score.")

        # Go/No-Go
        print(f"\n  {'='*50}")
        if changes:
            print(f"  RESULTADO: APLICAR CAMBIOS → LambdaConfig V2.1.0")
        else:
            print(f"  RESULTADO: CONGELAR V2.0.0 — modelo validado, sin mejoras significativas")
        print(f"  {'='*50}")

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
