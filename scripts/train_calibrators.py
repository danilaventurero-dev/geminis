"""
Entrena calibradores Platt Scaling desde picks históricos en DB.

Construye dataset: p_raw, result, bet_type, goal_line
Entrena calibradores por segmento y global.
Valida con Brier score y calibration curve.
Guarda en calibrators/platt_calibrators.json.

Uso:
    py scripts/train_calibrators.py [--min-samples 30] [--dry-run]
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
from sqlalchemy import text


def calibration_curve_report(probs, outcomes, n_bins=5):
    """Genera reporte de calibration curve por bins."""
    bins = np.linspace(0, 1, n_bins + 1)
    lines = []
    for i in range(n_bins):
        mask = (probs >= bins[i]) & (probs < bins[i + 1])
        if mask.sum() == 0:
            continue
        avg_pred = probs[mask].mean()
        avg_real = outcomes[mask].mean()
        n = mask.sum()
        gap = abs(avg_pred - avg_real)
        lines.append(f"  [{bins[i]:.2f}-{bins[i+1]:.2f}] pred={avg_pred:.3f} real={avg_real:.3f} gap={gap:.3f} n={n}")
    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description="Train Platt calibrators")
    parser.add_argument("--min-samples", type=int, default=50, help="Min samples for specific calibrators")
    parser.add_argument("--min-samples-global", type=int, default=30, help="Min samples for global calibrators")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    db = DatabaseManager(config_manager._config.database)
    await db.initialize()

    try:
        async with db._get_session() as session:
            result = await session.execute(text("""
                SELECT bet_type, goal_line, model_probability, result
                FROM value_picks
                WHERE result IN ('won', 'lost')
                AND model_probability IS NOT NULL
                ORDER BY match_date
            """))
            rows = result.fetchall()

        print(f"Total picks resueltos: {len(rows)}")
        if not rows:
            print("No hay datos para entrenar.")
            return

        # Construir dataset
        records = []
        for row in rows:
            records.append({
                "bet_type": row[0],
                "goal_line": float(row[1]),
                "p_raw": float(row[2]),
                "result": 1 if row[3] == "won" else 0,
            })

        # Stats
        over_recs = [r for r in records if r["bet_type"] == "over"]
        under_recs = [r for r in records if r["bet_type"] == "under"]
        print(f"  Over: {len(over_recs)} picks (won: {sum(r['result'] for r in over_recs)})")
        print(f"  Under: {len(under_recs)} picks (won: {sum(r['result'] for r in under_recs)})")

        # Entrenar
        from src.domain.services.platt_calibrator import CalibrationManager

        mgr = CalibrationManager()
        results = mgr.train_from_dataset(
            records,
            min_samples_specific=args.min_samples,
            min_samples_global=args.min_samples_global,
        )

        print(f"\n{'='*60}")
        print("RESULTADOS DE ENTRENAMIENTO")
        print(f"{'='*60}")
        print(mgr.summary())

        # Calibration curve para calibradores fitted
        print(f"\n{'='*60}")
        print("CALIBRATION CURVES")
        print(f"{'='*60}")

        for key, cal in mgr.calibrators.items():
            if not cal.is_fitted:
                continue

            # Filtrar records para este segmento
            if "_global" in key:
                bt = key.replace("_global", "")
                seg_recs = [r for r in records if r["bet_type"] == bt]
            else:
                parts = key.rsplit("_", 1)
                bt, gl = parts[0], float(parts[1])
                seg_recs = [r for r in records if r["bet_type"] == bt and r["goal_line"] == gl]

            if not seg_recs:
                continue

            probs_raw = np.array([r["p_raw"] for r in seg_recs])
            outcomes = np.array([r["result"] for r in seg_recs])
            probs_cal = np.array([cal.predict(p) for p in probs_raw])

            print(f"\n{key} (N={len(seg_recs)}):")
            print("  RAW:")
            print(calibration_curve_report(probs_raw, outcomes))
            print("  CALIBRATED:")
            print(calibration_curve_report(probs_cal, outcomes))

        # Ejemplo de transformación
        print(f"\n{'='*60}")
        print("EJEMPLO DE TRANSFORMACIÓN")
        print(f"{'='*60}")
        test_probs = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75]
        for bt in ["over", "under"]:
            print(f"\n{bt.upper()}:")
            for p in test_probs:
                p_cal, method = mgr.calibrate(p, bt, 2.5)
                diff = p_cal - p
                arrow = "↑" if diff > 0.005 else "↓" if diff < -0.005 else "="
                print(f"  p_raw={p:.2f} → p_cal={p_cal:.3f} ({arrow}{abs(diff):.3f}) [{method}]")

        if not args.dry_run:
            path = mgr.save()
            print(f"\n✓ Calibradores guardados en {path}")
        else:
            print("\n(DRY RUN - nada guardado)")

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
