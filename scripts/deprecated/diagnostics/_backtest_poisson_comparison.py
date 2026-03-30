#!/usr/bin/env python3
"""
Backtest comparativo: Modelo Antiguo vs Nuevo Poisson Bivariado.

Usa los 45 picks reales con resultado para comparar:
1. ROI antiguo vs nuevo
2. Test de filtro con diferentes thresholds
3. Calibración del modelo
"""
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text
from collections import defaultdict

async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.domain.services.poisson_model import PoissonModel
    from src.workflow.margin_remover import MarginRemover

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3
    ))
    await db.initialize()
    margin_remover = MarginRemover()

    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT pick_id, match_id, home_team, away_team, competition,
                   match_date, goal_line, bet_type, xg_home, xg_away,
                   opening_odds, model_probability, market_probability,
                   edge, stake, result, profit_loss, actual_goals
            FROM value_picks
            WHERE result IS NOT NULL AND xg_home IS NOT NULL
            ORDER BY match_date ASC
        """))
        rows = r.fetchall()

    picks = []
    for row in rows:
        xg_h = float(row.xg_home)
        xg_a = float(row.xg_away)
        gl = float(row.goal_line)
        odds = float(row.opening_odds)
        bt = row.bet_type.upper()
        stake = float(row.stake)

        # Modelo antiguo (lo que está guardado)
        old_prob = float(row.model_probability)
        old_edge = float(row.edge)
        old_ev = (old_prob * odds - 1) * stake

        # Modelo nuevo: Poisson bivariado
        poisson = PoissonModel.calculate_over_under(xg_h, xg_a, gl)
        new_prob = poisson.prob_over if bt == 'OVER' else poisson.prob_under

        # Obtener market prob con margin remover
        # Necesitamos over_odds y under_odds - buscar en odds_data o calcular
        # Si no tenemos ambas odds, usar la market_probability guardada
        mkt_prob = float(row.market_probability) if row.market_probability else 1.0 / odds

        new_edge = new_prob - mkt_prob
        new_ev = (new_prob * odds - 1) * stake

        # Resultado real
        result = row.result  # 'won' o 'lost'
        pl = float(row.profit_loss) if row.profit_loss else (
            stake * (odds - 1) if result == 'won' else -stake
        )

        picks.append({
            'match': f"{row.home_team} vs {row.away_team}",
            'competition': row.competition,
            'date': row.match_date,
            'gl': gl, 'bt': bt, 'odds': odds, 'stake': stake,
            'xg_h': xg_h, 'xg_a': xg_a,
            'old_prob': old_prob, 'old_edge': old_edge, 'old_ev': old_ev,
            'new_prob': new_prob, 'new_edge': new_edge, 'new_ev': new_ev,
            'result': result, 'profit_loss': pl,
            'actual_goals': row.actual_goals,
            'won': result == 'won'
        })

    await db.close()

    # ================================================================
    # 1. ROI MODELO ANTIGUO VS NUEVO
    # ================================================================
    print("=" * 80)
    print("1️⃣  ROI MODELO ANTIGUO VS NUEVO")
    print("=" * 80)
    print()

    total = len(picks)
    won = sum(1 for p in picks if p['won'])
    lost = total - won
    total_staked = sum(p['stake'] for p in picks)
    total_profit = sum(p['profit_loss'] for p in picks)
    roi = total_profit / total_staked if total_staked > 0 else 0

    # Antiguo
    old_avg_prob = sum(p['old_prob'] for p in picks) / total
    old_avg_edge = sum(p['old_edge'] for p in picks) / total
    old_avg_ev = sum(p['old_ev'] for p in picks) / total

    # Nuevo
    new_avg_prob = sum(p['new_prob'] for p in picks) / total
    new_avg_edge = sum(p['new_edge'] for p in picks) / total
    new_avg_ev = sum(p['new_ev'] for p in picks) / total

    print(f"Dataset: {total} picks ({won}W / {lost}L) | Hit rate: {won/total:.1%}")
    print(f"Total apostado: {total_staked:,.0f} CLP | Profit: {total_profit:+,.0f} CLP | ROI: {roi:.1%}")
    print()
    print(f"{'Métrica':<20} {'Antiguo':>12} {'Nuevo':>12} {'Diff':>12}")
    print("-" * 56)
    print(f"{'Prob promedio':<20} {old_avg_prob:>11.3f} {new_avg_prob:>11.3f} {new_avg_prob-old_avg_prob:>+11.4f}")
    print(f"{'Edge promedio':<20} {old_avg_edge:>11.3f} {new_avg_edge:>11.3f} {new_avg_edge-old_avg_edge:>+11.4f}")
    print(f"{'EV promedio (CLP)':<20} {old_avg_ev:>+11,.0f} {new_avg_ev:>+11,.0f} {new_avg_ev-old_avg_ev:>+11,.0f}")
    print()

    # ================================================================
    # 2. TEST DE FILTRO CON DIFERENTES THRESHOLDS
    # ================================================================
    print("=" * 80)
    print("2️⃣  TEST DE FILTRO POR EDGE THRESHOLD")
    print("=" * 80)
    print()

    thresholds = [0.05, 0.08, 0.10, 0.12, 0.15, 0.20]

    print(f"{'Threshold':<12} {'Modelo':<10} {'Picks':>6} {'Won':>5} {'Lost':>5} {'HR':>7} {'Profit':>12} {'ROI':>8} {'Avg EV':>10}")
    print("-" * 85)

    for th in thresholds:
        # Antiguo: picks que pasan el filtro con edge antiguo
        old_filtered = [p for p in picks if p['old_edge'] >= th]
        # Nuevo: picks que pasan el filtro con edge nuevo
        new_filtered = [p for p in picks if p['new_edge'] >= th]

        for label, filtered in [("Antiguo", old_filtered), ("Nuevo", new_filtered)]:
            if not filtered:
                print(f"{th:.0%}          {label:<10} {'0':>6} {'-':>5} {'-':>5} {'-':>7} {'-':>12} {'-':>8} {'-':>10}")
                continue
            w = sum(1 for p in filtered if p['won'])
            l = len(filtered) - w
            stk = sum(p['stake'] for p in filtered)
            pft = sum(p['profit_loss'] for p in filtered)
            r = pft / stk if stk > 0 else 0
            ev_key = 'old_ev' if label == 'Antiguo' else 'new_ev'
            avg_ev = sum(p[ev_key] for p in filtered) / len(filtered)
            hr = w / len(filtered)
            print(f"{th:.0%}          {label:<10} {len(filtered):>6} {w:>5} {l:>5} {hr:>6.1%} {pft:>+11,.0f} {r:>+7.1%} {avg_ev:>+9,.0f}")
        print()

    # ================================================================
    # 2b. ANÁLISIS DE PICKS QUE CAMBIAN
    # ================================================================
    print("=" * 80)
    print("2️⃣b PICKS QUE CAMBIAN CON THRESHOLD 10%")
    print("=" * 80)
    print()

    th = 0.10
    both = [p for p in picks if p['old_edge'] >= th and p['new_edge'] >= th]
    only_old = [p for p in picks if p['old_edge'] >= th and p['new_edge'] < th]
    only_new = [p for p in picks if p['old_edge'] < th and p['new_edge'] >= th]

    for label, group in [("Ambos jugarían", both), ("Solo antiguo", only_old), ("Solo nuevo", only_new)]:
        if not group:
            print(f"  {label}: 0 picks")
            continue
        w = sum(1 for p in group if p['won'])
        stk = sum(p['stake'] for p in group)
        pft = sum(p['profit_loss'] for p in group)
        r = pft / stk if stk > 0 else 0
        print(f"  {label}: {len(group)} picks | {w}W/{len(group)-w}L | Profit: {pft:+,.0f} CLP | ROI: {r:+.1%}")
    print()

    # ================================================================
    # 3. CALIBRACIÓN DEL MODELO
    # ================================================================
    print("=" * 80)
    print("3️⃣  CALIBRACIÓN DEL MODELO")
    print("=" * 80)
    print()

    # Agrupar por rango de probabilidad
    buckets_old = defaultdict(lambda: {'picks': 0, 'won': 0})
    buckets_new = defaultdict(lambda: {'picks': 0, 'won': 0})

    ranges = [(0.35, 0.45), (0.45, 0.50), (0.50, 0.55), (0.55, 0.60),
              (0.60, 0.65), (0.65, 0.70), (0.70, 0.80), (0.80, 1.0)]

    for p in picks:
        for lo, hi in ranges:
            if lo <= p['old_prob'] < hi:
                key = f"{lo:.0%}-{hi:.0%}"
                buckets_old[key]['picks'] += 1
                if p['won']:
                    buckets_old[key]['won'] += 1
                break
        for lo, hi in ranges:
            if lo <= p['new_prob'] < hi:
                key = f"{lo:.0%}-{hi:.0%}"
                buckets_new[key]['picks'] += 1
                if p['won']:
                    buckets_new[key]['won'] += 1
                break

    print(f"{'Prob Modelo':<14} {'--- ANTIGUO ---':>30} {'--- NUEVO ---':>30}")
    print(f"{'':14} {'Picks':>6} {'Won':>5} {'Freq Real':>10} {'Calib':>8} {'Picks':>6} {'Won':>5} {'Freq Real':>10} {'Calib':>8}")
    print("-" * 88)

    for lo, hi in ranges:
        key = f"{lo:.0%}-{hi:.0%}"
        mid = (lo + hi) / 2

        bo = buckets_old.get(key, {'picks': 0, 'won': 0})
        bn = buckets_new.get(key, {'picks': 0, 'won': 0})

        freq_old = bo['won'] / bo['picks'] if bo['picks'] > 0 else 0
        freq_new = bn['won'] / bn['picks'] if bn['picks'] > 0 else 0
        cal_old = f"{freq_old - mid:+.1%}" if bo['picks'] > 0 else "-"
        cal_new = f"{freq_new - mid:+.1%}" if bn['picks'] > 0 else "-"

        o_str = f"{bo['picks']:>6} {bo['won']:>5} {freq_old:>9.1%} {cal_old:>8}" if bo['picks'] > 0 else f"{'':>6} {'':>5} {'':>10} {'':>8}"
        n_str = f"{bn['picks']:>6} {bn['won']:>5} {freq_new:>9.1%} {cal_new:>8}" if bn['picks'] > 0 else f"{'':>6} {'':>5} {'':>10} {'':>8}"

        print(f"{key:<14} {o_str} {n_str}")

    # ================================================================
    # 4. DETALLE POR PICK
    # ================================================================
    print()
    print("=" * 80)
    print("4️⃣  DETALLE POR PICK")
    print("=" * 80)
    print()
    print(f"{'Partido':<35} {'GL':>4} {'Tipo':>5} {'Odds':>5} {'Res':>4} {'P/L':>8} {'OldProb':>8} {'NewProb':>8} {'OldEdge':>8} {'NewEdge':>8}")
    print("-" * 105)
    for p in picks:
        res = "✅" if p['won'] else "❌"
        match_short = p['match'][:33]
        print(f"{match_short:<35} {p['gl']:>4} {p['bt']:>5} {p['odds']:>5.2f} {res:>4} {p['profit_loss']:>+7,.0f} {p['old_prob']:>7.3f} {p['new_prob']:>7.3f} {p['old_edge']:>7.3f} {p['new_edge']:>7.3f}")

asyncio.run(main())
