"""
Backtest comparativo: A (baseline) vs B (calibracion) vs C (calibracion + contexto).

Evalua las 3 variantes sobre el mismo universo de picks historicos resueltos.
"""
import asyncio
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.domain.services.platt_calibrator import CalibrationManager
from src.domain.models.competitive_context import CompetitiveContext, get_rules_for_context
from sqlalchemy import text


def brier_score(probs, outcomes):
    """Brier score: mean squared error of probability predictions."""
    return float(np.mean((np.array(probs) - np.array(outcomes)) ** 2))


def evaluate_variant(picks, label):
    """Evaluate a list of picks and print metrics."""
    if not picks:
        print(f"\n  {label}: 0 picks (sin cobertura)")
        return {}

    total = len(picks)
    won = sum(1 for p in picks if p['result'] == 'won')
    lost = sum(1 for p in picks if p['result'] == 'lost')
    resolved = won + lost
    hr = round(100.0 * won / resolved, 1) if resolved else 0
    profit = sum(p['profit_loss'] for p in picks)
    staked = sum(p['stake'] for p in picks)
    roi = round(100.0 * profit / staked, 2) if staked else 0
    avg_edge = round(100.0 * np.mean([p['edge'] for p in picks]), 1)
    avg_odds = round(np.mean([p['odds'] for p in picks]), 2)
    avg_prob = round(100.0 * np.mean([p['prob'] for p in picks]), 1)

    probs = [p['prob'] for p in picks]
    outcomes = [1 if p['result'] == 'won' else 0 for p in picks]
    bs = round(brier_score(probs, outcomes), 4)

    print(f"\n  {label}:")
    print(f"    Picks: {total} | W:{won} L:{lost} | HR: {hr}%")
    print(f"    Profit: {profit:+,.0f} CLP | ROI: {roi}%")
    print(f"    Edge avg: {avg_edge}% | Odds avg: {avg_odds} | Prob avg: {avg_prob}%")
    print(f"    Brier: {bs}")

    return {
        'label': label, 'picks': total, 'won': won, 'lost': lost,
        'hr': hr, 'profit': profit, 'roi': roi, 'avg_edge': avg_edge,
        'avg_odds': avg_odds, 'avg_prob': avg_prob, 'brier': bs,
    }


def print_edge_buckets(picks, label):
    """Print performance by edge buckets."""
    buckets = [
        ('00-05%', 0.00, 0.05),
        ('05-10%', 0.05, 0.10),
        ('10-15%', 0.10, 0.15),
        ('15-20%', 0.15, 0.20),
        ('20%+',   0.20, 9.99),
    ]
    print(f"\n  {label} - Por buckets de edge:")
    print(f"    {'Bucket':<10} {'Picks':>6} {'W':>4} {'L':>4} {'HR%':>6} {'Profit':>12} {'ROI%':>7}")
    print(f"    {'-'*55}")
    for name, lo, hi in buckets:
        bp = [p for p in picks if lo <= p['edge'] < hi]
        if not bp:
            continue
        w = sum(1 for p in bp if p['result'] == 'won')
        l = sum(1 for p in bp if p['result'] == 'lost')
        hr = round(100.0 * w / (w + l), 1) if (w + l) else 0
        profit = sum(p['profit_loss'] for p in bp)
        staked = sum(p['stake'] for p in bp)
        roi = round(100.0 * profit / staked, 1) if staked else 0
        print(f"    {name:<10} {len(bp):>6} {w:>4} {l:>4} {hr:>5.1f}% {profit:>+11,.0f} {roi:>6.1f}%")


def print_prob_buckets(picks, label):
    """Print performance by probability buckets."""
    buckets = [
        ('<50%',  0.00, 0.50),
        ('50-60%', 0.50, 0.60),
        ('60-70%', 0.60, 0.70),
        ('70-80%', 0.70, 0.80),
        ('80%+',   0.80, 1.01),
    ]
    print(f"\n  {label} - Por buckets de probabilidad:")
    print(f"    {'Bucket':<10} {'Picks':>6} {'W':>4} {'L':>4} {'HR%':>6} {'AvgProb':>8} {'ROI%':>7}")
    print(f"    {'-'*55}")
    for name, lo, hi in buckets:
        bp = [p for p in picks if lo <= p['prob'] < hi]
        if not bp:
            continue
        w = sum(1 for p in bp if p['result'] == 'won')
        l = sum(1 for p in bp if p['result'] == 'lost')
        hr = round(100.0 * w / (w + l), 1) if (w + l) else 0
        avg_p = round(100.0 * np.mean([p['prob'] for p in bp]), 1)
        staked = sum(p['stake'] for p in bp)
        profit = sum(p['profit_loss'] for p in bp)
        roi = round(100.0 * profit / staked, 1) if staked else 0
        print(f"    {name:<10} {len(bp):>6} {w:>4} {l:>4} {hr:>5.1f}% {avg_p:>7.1f}% {roi:>6.1f}%")


def print_calibrator_breakdown(picks, label):
    """Print breakdown by calibrator method used."""
    methods = {}
    for p in picks:
        m = p.get('cal_method', 'raw')
        if m not in methods:
            methods[m] = []
        methods[m].append(p)

    print(f"\n  {label} - Por calibrador usado:")
    for method, mp in sorted(methods.items(), key=lambda x: -len(x[1])):
        w = sum(1 for p in mp if p['result'] == 'won')
        l = sum(1 for p in mp if p['result'] == 'lost')
        hr = round(100.0 * w / (w + l), 1) if (w + l) else 0
        profit = sum(p['profit_loss'] for p in mp)
        staked = sum(p['stake'] for p in mp)
        roi = round(100.0 * profit / staked, 1) if staked else 0
        print(f"    {method}: {len(mp)} picks | HR:{hr}% | Profit:{profit:+,.0f} | ROI:{roi}%")


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1, max_pool_size=3,
    ))
    await db.initialize()

    # Load calibrator
    cal_mgr = CalibrationManager.load()

    # Load all resolved picks with raw data
    async with db._get_session() as session:
        r = await session.execute(text("""
            SELECT
                vp.pick_id, vp.home_team, vp.away_team, vp.competition,
                vp.goal_line, vp.bet_type, vp.opening_odds, vp.market_probability,
                vp.model_probability_raw, vp.edge_raw,
                vp.result, vp.profit_loss, vp.stake,
                l.competition_type, l.team_type, l.importance
            FROM value_picks vp
            LEFT JOIN matches m ON vp.match_id = m.id
            LEFT JOIN leagues l ON m.league_id = l.id
            WHERE vp.result IN ('won', 'lost')
            AND vp.model_probability_raw IS NOT NULL
            ORDER BY vp.match_date
        """))
        rows = r.fetchall()

    await db.close()

    print(f"\n{'='*80}")
    print("BACKTEST COMPARATIVO: A vs B vs C (penalty) vs D (filtro)")
    print(f"{'='*80}")
    print(f"\nPicks resueltos con datos raw: {len(rows)}\n")

    if not rows:
        print("No hay datos para backtest.")
        return

    # Build universe of picks with all variants
    STAKE = 5000.0
    BASELINE_EDGE_MIN = 0.10

    picks_a = []  # Baseline: raw prob, raw edge, threshold 0.10
    picks_b = []  # Calibration: calibrated prob, calibrated edge, threshold 0.10
    picks_c = []  # Calibration + context penalty (old approach)
    picks_d = []  # Calibration + context as filter (new approach, no penalty)
    rejected_c = []  # Picks rejected by context rules in C
    rejected_d = []  # Picks rejected by context filter in D

    for row in rows:
        (pick_id, home, away, comp, gl, bt, odds, mkt_prob,
         p_raw, edge_raw, result, pl, stake,
         ctx_type, ctx_team, ctx_imp) = row

        p_raw = float(p_raw)
        edge_raw = float(edge_raw)
        odds = float(odds)
        mkt_prob = float(mkt_prob)
        pl = float(pl)
        stake = float(stake)
        gl = float(gl)

        base = {
            'pick_id': pick_id, 'home': home, 'away': away,
            'comp': comp, 'gl': gl, 'bt': bt, 'odds': odds,
            'mkt_prob': mkt_prob, 'result': result,
            'profit_loss': pl, 'stake': stake,
        }

        # --- Variant A: Baseline (raw) ---
        if edge_raw >= BASELINE_EDGE_MIN:
            picks_a.append({
                **base, 'prob': p_raw, 'edge': edge_raw, 'cal_method': 'raw',
            })

        # --- Variant B: Calibration only ---
        p_cal, cal_method = cal_mgr.calibrate(p_raw, bt, gl)
        edge_cal = p_cal - mkt_prob
        if edge_cal >= BASELINE_EDGE_MIN:
            picks_b.append({
                **base, 'prob': p_cal, 'edge': edge_cal, 'cal_method': cal_method,
            })

        # --- Variant C: Calibration + context penalty (old approach) ---
        ctx = None
        if ctx_type:
            ctx = CompetitiveContext(ctx_team or 'club', ctx_type, ctx_imp or 'high')
        rules = get_rules_for_context(ctx)

        if not rules.include_in_predictions:
            rejected_c.append({
                **base, 'prob': p_cal, 'edge': edge_cal,
                'reason': 'context_excluded', 'ctx': ctx_type or 'league',
                'cal_method': cal_method,
            })
        else:
            penalty = 1.0
            # Simulate old penalty behavior for comparison
            OLD_PENALTIES = {'league': 1.0, 'cup_domestic': 0.97, 'cup_international': 0.95,
                             'qualifier': 0.93, 'tournament_official': 0.93, 'friendly': 0.85}
            penalty = OLD_PENALTIES.get(rules.__class__.__name__, 1.0)
            # Use the competition_type to look up old penalty
            ct = ctx.competition_type if ctx else 'league'
            penalty = OLD_PENALTIES.get(ct, 1.0)
            p_adj = p_cal * penalty
            edge_adj = p_adj - mkt_prob

            if edge_adj >= rules.min_edge_threshold:
                picks_c.append({
                    **base, 'prob': p_adj, 'edge': edge_adj,
                    'cal_method': cal_method, 'penalty': penalty,
                    'ctx': ctx_type or 'league',
                })
            else:
                reason = 'edge_below_context_threshold'
                if edge_cal >= BASELINE_EDGE_MIN and edge_adj < rules.min_edge_threshold:
                    reason = 'penalty_reduced_below_threshold'
                rejected_c.append({
                    **base, 'prob': p_adj, 'edge': edge_adj,
                    'reason': reason, 'ctx': ctx_type or 'league',
                    'cal_method': cal_method,
                })

        # --- Variant D: Calibration + context as FILTER (new approach, no penalty) ---
        if not rules.include_in_predictions:
            rejected_d.append({
                **base, 'prob': p_cal, 'edge': edge_cal,
                'reason': 'context_excluded', 'ctx': ctx_type or 'league',
                'cal_method': cal_method,
            })
        elif edge_cal >= rules.min_edge_threshold:
            picks_d.append({
                **base, 'prob': p_cal, 'edge': edge_cal,
                'cal_method': cal_method, 'ctx': ctx_type or 'league',
            })
        else:
            rejected_d.append({
                **base, 'prob': p_cal, 'edge': edge_cal,
                'reason': 'edge_below_context_threshold', 'ctx': ctx_type or 'league',
                'cal_method': cal_method,
            })

    # ================================================================
    # FASE 1: Resumen A vs B vs C
    # ================================================================
    print(f"{'='*80}")
    print("FASE 1: RESUMEN COMPARATIVO")
    print(f"{'='*80}")

    res_a = evaluate_variant(picks_a, "A. Baseline (raw, edge>=10%)")
    res_b = evaluate_variant(picks_b, "B. Calibracion (cal, edge>=10%)")
    res_c = evaluate_variant(picks_c, "C. Cal + Contexto PENALTY (old)")
    res_d = evaluate_variant(picks_d, "D. Cal + Contexto FILTRO (new, sin penalty)")

    # Coverage comparison
    total_universe = len(rows)
    print(f"\n  --- Cobertura ---")
    print(f"    Universo total: {total_universe} picks resueltos")
    for label, res, rej in [('A', res_a, []), ('B', res_b, []),
                             ('C', res_c, rejected_c), ('D', res_d, rejected_d)]:
        if res:
            print(f"    {label}: {res['picks']} picks ({round(100*res['picks']/total_universe)}%) | Rechazados: {len(rej)}")

    # Comparison table
    print(f"\n  --- Tabla comparativa ---")
    print(f"    {'Metrica':<15} {'A (raw)':>12} {'B (cal)':>12} {'C (pen)':>12} {'D (filtro)':>12}")
    print(f"    {'-'*55}")
    for metric, key in [('Picks', 'picks'), ('Won', 'won'), ('Lost', 'lost'),
                         ('Hit Rate %', 'hr'), ('Profit CLP', 'profit'),
                         ('ROI %', 'roi'), ('Edge avg %', 'avg_edge'),
                         ('Brier', 'brier')]:
        vals = []
        for res in [res_a, res_b, res_c, res_d]:
            v = res.get(key, '-') if res else '-'
            if isinstance(v, float) and key == 'profit':
                vals.append(f"{v:>+11,.0f}")
            else:
                vals.append(f"{str(v):>12}")
        print(f"    {metric:<15} {vals[0]} {vals[1]} {vals[2]} {vals[3]}")

    # ================================================================
    # FASE 2: Buckets
    # ================================================================
    print(f"\n{'='*80}")
    print("FASE 2: ANALISIS POR BUCKETS")
    print(f"{'='*80}")

    if picks_a:
        print_edge_buckets(picks_a, "A. Baseline")
    if picks_b:
        print_edge_buckets(picks_b, "B. Calibracion")
    if picks_c:
        print_edge_buckets(picks_c, "C. Cal + Penalty")
    if picks_d:
        print_edge_buckets(picks_d, "D. Cal + Filtro")

    if picks_a:
        print_prob_buckets(picks_a, "A. Baseline")
    if picks_b:
        print_prob_buckets(picks_b, "B. Calibracion")
    if picks_c:
        print_prob_buckets(picks_c, "C. Cal + Penalty")
    if picks_d:
        print_prob_buckets(picks_d, "D. Cal + Filtro")

    # ================================================================
    # FASE 3: Calibrador, contexto, rechazados
    # ================================================================
    print(f"\n{'='*80}")
    print("FASE 3: CALIBRADOR, CONTEXTO Y RECHAZADOS")
    print(f"{'='*80}")

    if picks_b:
        print_calibrator_breakdown(picks_b, "B. Calibracion")
    if picks_c:
        print_calibrator_breakdown(picks_c, "C. Cal + Penalty")
    if picks_d:
        print_calibrator_breakdown(picks_d, "D. Cal + Filtro")

    # Context breakdown for D
    if picks_d:
        ctx_groups = {}
        for p in picks_d:
            c = p.get('ctx', 'league')
            if c not in ctx_groups:
                ctx_groups[c] = []
            ctx_groups[c].append(p)
        print(f"\n  D - Por contexto competitivo:")
        for ctx, cp in sorted(ctx_groups.items(), key=lambda x: -len(x[1])):
            w = sum(1 for p in cp if p['result'] == 'won')
            l = sum(1 for p in cp if p['result'] == 'lost')
            hr = round(100.0 * w / (w + l), 1) if (w + l) else 0
            profit = sum(p['profit_loss'] for p in cp)
            staked = sum(p['stake'] for p in cp)
            roi = round(100.0 * profit / staked, 1) if staked else 0
            print(f"    {ctx}: {len(cp)} picks | HR:{hr}% | Profit:{profit:+,.0f} | ROI:{roi}%")

    # Rejected picks analysis
    for label, rejected in [("C (penalty)", rejected_c), ("D (filtro)", rejected_d)]:
        if rejected:
            print(f"\n  Picks rechazados por {label}: {len(rejected)}")
            reasons = {}
            for p in rejected:
                r = p['reason']
                if r not in reasons:
                    reasons[r] = []
                reasons[r].append(p)
            print(f"  --- Por motivo ---")
            for reason, rp in sorted(reasons.items(), key=lambda x: -len(x[1])):
                w = sum(1 for p in rp if p['result'] == 'won')
                l = sum(1 for p in rp if p['result'] == 'lost')
                hr = round(100.0 * w / (w + l), 1) if (w + l) else 0
                print(f"    {reason}: {len(rp)} picks | Hubieran: W:{w} L:{l} HR:{hr}%")

    # Raw vs calibrated compression
    print(f"\n  --- Compresion raw vs calibrado (sobre universo completo) ---")
    all_raw = [float(r[8]) for r in rows]
    all_cal = []
    for r in rows:
        p_cal, _ = cal_mgr.calibrate(float(r[8]), r[5], float(r[4]))
        all_cal.append(p_cal)
    print(f"    Raw:  mean={np.mean(all_raw):.3f} std={np.std(all_raw):.3f} min={np.min(all_raw):.3f} max={np.max(all_raw):.3f}")
    print(f"    Cal:  mean={np.mean(all_cal):.3f} std={np.std(all_cal):.3f} min={np.min(all_cal):.3f} max={np.max(all_cal):.3f}")
    print(f"    Diff: mean={np.mean(np.array(all_cal)-np.array(all_raw)):+.3f}")

    outcomes = [1 if r[10] == 'won' else 0 for r in rows]
    bs_raw = brier_score(all_raw, outcomes)
    bs_cal = brier_score(all_cal, outcomes)
    print(f"    Brier raw: {bs_raw:.4f} | Brier cal: {bs_cal:.4f} | Mejora: {bs_raw - bs_cal:+.4f}")

    print(f"\n{'='*80}")
    print("BACKTEST COMPLETADO")
    print(f"{'='*80}\n")


if __name__ == "__main__":
    asyncio.run(main())
