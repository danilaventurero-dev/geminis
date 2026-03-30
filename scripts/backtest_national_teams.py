"""
Backtest de selecciones nacionales.

Simula el pipeline completo sobre partidos historicos FT:
1. Para cada partido, calcula xG usando solo datos anteriores
2. Obtiene odds de la API (si disponibles)
3. Calcula edge y simula apuesta
4. Reporta metricas

Uso:
    py scripts/backtest_national_teams.py
    py scripts/backtest_national_teams.py --limit 50
    py scripts/backtest_national_teams.py --check-odds-only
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
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.domain.services.lambda_calculator import LambdaCalculator
from src.expected_goals_engine import ExpectedGoalsEngine
from src.prediction_models import MatchPredictionRequest, LambdaConfig
from src.domain.services.poisson_model import PoissonModel
from src.domain.services.platt_calibrator import CalibrationManager
from src.domain.models.competitive_context import get_rules_for_context, CompetitiveContext
from src.workflow.margin_remover import MarginRemover
from src.odds_extractor import OddsExtractor
from sqlalchemy import text

STAKE = 5000.0


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Limit matches to process")
    parser.add_argument("--check-odds-only", action="store_true", help="Solo verificar disponibilidad de odds")
    parser.add_argument("--min-date", default="2025-06-01", help="Fecha minima (YYYY-MM-DD)")
    args = parser.parse_args()
    min_date = datetime.strptime(args.min_date, "%Y-%m-%d")

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'), port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'), user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'), min_pool_size=1, max_pool_size=5))
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY', os.getenv('API_KEY', '')),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30, timeout=30.0))
    await db.initialize()

    # Load matches
    limit_clause = f"LIMIT {args.limit}" if args.limit else ""
    async with db._get_session() as session:
        r = await session.execute(text(f"""
            SELECT m.id, m.external_id, m.home_team, m.away_team,
                   m.home_team_id, m.away_team_id, m.league_id,
                   m.fecha, m.home_goals, m.away_goals,
                   l.name as league_name, l.competition_type, l.season
            FROM matches m
            JOIN leagues l ON m.league_id = l.id
            WHERE l.team_type = 'national_team'
            AND m.status = 'FT'
            AND m.home_goals IS NOT NULL
            AND m.home_team_id IS NOT NULL
            AND m.away_team_id IS NOT NULL
            AND m.fecha >= :min_date
            ORDER BY m.fecha
            {limit_clause}
        """), {"min_date": min_date})
        matches = r.fetchall()

    print(f"\n{'='*70}")
    print(f"BACKTEST SELECCIONES NACIONALES")
    print(f"{'='*70}")
    print(f"Partidos FT disponibles (desde {min_date.date()}): {len(matches)}\n")

    if not matches:
        print("No hay partidos para backtest")
        await api.close(); await db.close()
        return

    if args.check_odds_only:
        # Solo verificar cuantos tienen odds
        print("Verificando disponibilidad de odds...\n")
        has_odds = 0
        no_odds = 0
        for i, m in enumerate(matches[:30]):
            fid = m[1]
            resp = await api._make_request("GET", "/odds", params={"fixture": str(fid)})
            if resp.success and resp.data:
                odds_list = resp.data.get("response", [])
                if odds_list and odds_list[0].get("bookmakers"):
                    has_odds += 1
                    print(f"  {m[2]} vs {m[3]}: OK ({len(odds_list[0]['bookmakers'])} bookmakers)")
                else:
                    no_odds += 1
                    print(f"  {m[2]} vs {m[3]}: sin odds")
            else:
                no_odds += 1
        print(f"\nCon odds: {has_odds}/{has_odds+no_odds}")
        await api.close(); await db.close()
        return

    # Full backtest
    lambda_config = LambdaConfig()
    team_stats = TeamStatisticsService(db)
    league_stats = LeagueStatisticsService(db)
    lambda_calc = LambdaCalculator(lambda_config)
    xg_engine = ExpectedGoalsEngine(team_stats, league_stats, lambda_calculator=lambda_calc)
    margin_remover = MarginRemover()
    cal_mgr = CalibrationManager.load()
    context_rules = get_rules_for_context(CompetitiveContext("national_team", "qualifier", "medium"))
    min_edge = context_rules.min_edge_threshold

    results = []
    skipped_no_odds = 0
    skipped_no_xg = 0
    processed = 0

    for i, m in enumerate(matches):
        mid, fid, home, away, htid, atid, lid, fecha, hg, ag, lname, ctype, season = m
        total_goals = hg + ag

        # 1. Calculate xG (using only data before this match)
        try:
            request = MatchPredictionRequest(
                match_id=mid, home_team=home, away_team=away,
                home_team_id=htid, away_team_id=atid,
                league_id=lid, reference_date=fecha, season=season)
            xg = await xg_engine.calculate_expected_goals(request)
            if xg.expected_home_goals is None:
                skipped_no_xg += 1
                continue
        except Exception:
            skipped_no_xg += 1
            continue

        # 2. Get odds from API
        resp = await api._make_request("GET", "/odds", params={"fixture": str(fid)})
        if not resp.success or not resp.data:
            skipped_no_odds += 1
            continue
        odds_list = resp.data.get("response", [])
        if not odds_list or not odds_list[0].get("bookmakers"):
            skipped_no_odds += 1
            continue

        totals = OddsExtractor.extract_totals_odds(odds_list[0])
        if not totals:
            skipped_no_odds += 1
            continue

        # 3. Find best pick for this match
        best_pick = None
        for odds in totals:
            gl = odds["goal_line"]
            poisson = PoissonModel.calculate_over_under(
                xg.expected_home_goals, xg.expected_away_goals, gl,
                rho=lambda_config.rho_dixon_coles)

            p_cal_over, _ = cal_mgr.calibrate(poisson.prob_over, "over", gl)
            p_cal_under, _ = cal_mgr.calibrate(poisson.prob_under, "under", gl)
            mkt_over, mkt_under = margin_remover.remove_margin(odds["over_odds"], odds["under_odds"])

            edge_over = p_cal_over - mkt_over
            edge_under = p_cal_under - mkt_under

            for bt, edge, p_cal, o in [("over", edge_over, p_cal_over, odds["over_odds"]),
                                        ("under", edge_under, p_cal_under, odds["under_odds"])]:
                if edge >= min_edge:
                    ev = (p_cal * o - 1) * STAKE
                    if best_pick is None or ev > best_pick["ev"]:
                        won = (bt == "over" and total_goals > gl) or (bt == "under" and total_goals < gl)
                        pl = STAKE * (o - 1) if won else -STAKE
                        best_pick = {
                            "home": home, "away": away, "gl": gl, "bt": bt,
                            "odds": o, "edge": edge, "p_cal": p_cal, "ev": ev,
                            "xg_h": xg.expected_home_goals, "xg_a": xg.expected_away_goals,
                            "total_goals": total_goals, "won": won, "pl": pl,
                            "comp": lname, "fecha": fecha,
                        }

        if best_pick:
            results.append(best_pick)
            processed += 1
            sym = "W" if best_pick["won"] else "L"
            if processed <= 30 or processed % 10 == 0:
                print(f"  [{sym}] {best_pick['home']} vs {best_pick['away']} GL{best_pick['gl']} {best_pick['bt'].upper()} @ {best_pick['odds']:.2f} | Edge {best_pick['edge']:.1%} | {hg}-{ag}")

    # Report
    print(f"\n{'='*70}")
    print("RESULTADOS")
    print(f"{'='*70}\n")
    print(f"Partidos evaluados: {len(matches)}")
    print(f"Sin xG suficiente: {skipped_no_xg}")
    print(f"Sin odds: {skipped_no_odds}")
    print(f"Picks generados: {len(results)}\n")

    if not results:
        print("No se generaron picks")
        await api.close(); await db.close()
        return

    won = sum(1 for r in results if r["won"])
    lost = len(results) - won
    profit = sum(r["pl"] for r in results)
    staked = STAKE * len(results)
    hr = round(100 * won / len(results), 1)
    roi = round(100 * profit / staked, 2)
    avg_edge = round(100 * np.mean([r["edge"] for r in results]), 1)
    avg_odds = round(np.mean([r["odds"] for r in results]), 2)

    print(f"Won: {won} | Lost: {lost} | HR: {hr}%")
    print(f"Profit: {profit:+,.0f} CLP | ROI: {roi}%")
    print(f"Edge avg: {avg_edge}% | Odds avg: {avg_odds}")
    print(f"Staked: {staked:,.0f} CLP\n")

    # By competition
    by_comp = {}
    for r in results:
        c = r["comp"]
        if c not in by_comp:
            by_comp[c] = []
        by_comp[c].append(r)

    print("Por competicion:")
    for comp, picks in sorted(by_comp.items(), key=lambda x: -len(x[1])):
        w = sum(1 for p in picks if p["won"])
        l = len(picks) - w
        p = sum(p["pl"] for p in picks)
        h = round(100 * w / len(picks), 1)
        ro = round(100 * p / (STAKE * len(picks)), 1)
        print(f"  {comp}: {len(picks)} picks | W:{w} L:{l} | HR:{h}% | Profit:{p:+,.0f} | ROI:{ro}%")

    # By edge bucket
    print("\nPor edge:")
    for name, lo, hi in [("12-15%", 0.12, 0.15), ("15-20%", 0.15, 0.20), ("20%+", 0.20, 9.99)]:
        bp = [r for r in results if lo <= r["edge"] < hi]
        if not bp:
            continue
        w = sum(1 for p in bp if p["won"])
        p = sum(p["pl"] for p in bp)
        h = round(100 * w / len(bp), 1) if bp else 0
        ro = round(100 * p / (STAKE * len(bp)), 1)
        print(f"  {name}: {len(bp)} picks | HR:{h}% | Profit:{p:+,.0f} | ROI:{ro}%")

    print(f"\n{'='*70}\n")

    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
