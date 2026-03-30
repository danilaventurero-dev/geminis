"""
Backtest de calibracion para selecciones nacionales (sin odds).

Como la API no retiene odds historicas, evaluamos la calidad del modelo
midiendo si las probabilidades predichas se alinean con los resultados reales.

Metricas:
- Brier score por mercado (over/under 2.5, 1.5, 3.5)
- Calibration curve
- Hit rate por bucket de probabilidad
- Comparacion con baseline naive (promedio historico)

Uso:
    py scripts/backtest_nt_calibration.py
    py scripts/backtest_nt_calibration.py --min-date 2025-03-01
"""
import asyncio
import argparse
import os
import sys
import numpy as np
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.domain.services.lambda_calculator import LambdaCalculator
from src.expected_goals_engine import ExpectedGoalsEngine
from src.prediction_models import MatchPredictionRequest, LambdaConfig
from src.domain.services.poisson_model import PoissonModel
from sqlalchemy import text


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-date", default="2025-06-01")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    min_date = datetime.strptime(args.min_date, "%Y-%m-%d")

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'), port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'), user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'), min_pool_size=1, max_pool_size=5))
    await db.initialize()

    limit_clause = f"LIMIT {args.limit}" if args.limit else ""
    async with db._get_session() as session:
        r = await session.execute(text(f"""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_id, m.fecha, m.home_goals, m.away_goals,
                   l.name, l.competition_type, l.season
            FROM matches m
            JOIN leagues l ON m.league_id = l.id
            WHERE l.team_type = 'national_team'
            AND m.status = 'FT' AND m.home_goals IS NOT NULL
            AND m.home_team_id IS NOT NULL AND m.away_team_id IS NOT NULL
            AND m.fecha >= :min_date
            ORDER BY m.fecha {limit_clause}
        """), {"min_date": min_date})
        matches = r.fetchall()

    print(f"\n{'='*70}")
    print(f"BACKTEST CALIBRACION - SELECCIONES NACIONALES")
    print(f"{'='*70}")
    print(f"Partidos desde {min_date.date()}: {len(matches)}\n")

    if not matches:
        await db.close(); return

    lambda_config = LambdaConfig()
    xg_engine = ExpectedGoalsEngine(
        TeamStatisticsService(db), LeagueStatisticsService(db),
        lambda_calculator=LambdaCalculator(lambda_config))

    # For each match, predict and compare with actual result
    predictions = []  # (prob_over_2.5, actual_over_2.5, home, away, total_goals, xg_h, xg_a, comp)
    skipped = 0

    for m in matches:
        mid, home, away, htid, atid, lid, fecha, hg, ag, lname, ctype, season = m
        total = hg + ag

        try:
            request = MatchPredictionRequest(
                match_id=mid, home_team=home, away_team=away,
                home_team_id=htid, away_team_id=atid,
                league_id=lid, reference_date=fecha, season=season)
            xg = await xg_engine.calculate_expected_goals(request)
            if xg.expected_home_goals is None:
                skipped += 1
                continue
        except Exception:
            skipped += 1
            continue

        # Calculate probabilities for multiple lines
        for gl in [1.5, 2.5, 3.5]:
            poisson = PoissonModel.calculate_over_under(
                xg.expected_home_goals, xg.expected_away_goals, gl)
            actual_over = 1 if total > gl else 0
            predictions.append({
                "gl": gl, "prob_over": poisson.prob_over, "actual_over": actual_over,
                "home": home, "away": away, "total": total,
                "xg_h": xg.expected_home_goals, "xg_a": xg.expected_away_goals,
                "comp": ctype,
            })

    print(f"Predicciones generadas: {len(predictions)} (de {len(predictions)//3} partidos)")
    print(f"Skipped (sin datos): {skipped}\n")

    if not predictions:
        await db.close(); return

    # Metrics by goal line
    for gl in [1.5, 2.5, 3.5]:
        preds = [p for p in predictions if p["gl"] == gl]
        if not preds:
            continue
        probs = np.array([p["prob_over"] for p in preds])
        actuals = np.array([p["actual_over"] for p in preds])
        brier = float(np.mean((probs - actuals) ** 2))
        naive_rate = actuals.mean()
        brier_naive = float(np.mean((naive_rate - actuals) ** 2))

        print(f"--- Over {gl} ({len(preds)} partidos) ---")
        print(f"  Brier modelo: {brier:.4f} | Brier naive: {brier_naive:.4f} | Mejora: {brier_naive - brier:+.4f}")
        print(f"  Prob media predicha: {probs.mean():.3f} | Tasa real: {actuals.mean():.3f}")

        # Calibration by buckets
        print(f"  Calibracion:")
        for lo, hi, name in [(0, 0.3, "<30%"), (0.3, 0.5, "30-50%"), (0.5, 0.7, "50-70%"), (0.7, 1.01, "70%+")]:
            mask = (probs >= lo) & (probs < hi)
            if mask.sum() == 0:
                continue
            avg_pred = probs[mask].mean()
            avg_real = actuals[mask].mean()
            n = mask.sum()
            gap = abs(avg_pred - avg_real)
            print(f"    {name}: pred={avg_pred:.3f} real={avg_real:.3f} gap={gap:.3f} n={n}")
        print()

    # By competition type
    print("--- Por tipo de competicion ---")
    for ctype in set(p["comp"] for p in predictions):
        preds_ct = [p for p in predictions if p["comp"] == ctype and p["gl"] == 2.5]
        if not preds_ct:
            continue
        probs = np.array([p["prob_over"] for p in preds_ct])
        actuals = np.array([p["actual_over"] for p in preds_ct])
        brier = float(np.mean((probs - actuals) ** 2))
        print(f"  {ctype}: {len(preds_ct)} partidos | Brier: {brier:.4f} | Pred: {probs.mean():.3f} | Real: {actuals.mean():.3f}")

    print(f"\n{'='*70}\n")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
