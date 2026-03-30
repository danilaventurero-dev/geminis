#!/usr/bin/env python3
"""Comparar picks del modelo antiguo vs nuevo Poisson bivariado."""
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text

async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    from src.domain.services.poisson_model import PoissonModel
    from src.workflow.margin_remover import MarginRemover

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3
    ))
    await db.initialize()

    today = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today)
    margin_remover = MarginRemover()

    async with db._get_session() as s:
        # Picks existentes (modelo antiguo)
        r = await s.execute(text("""
            SELECT home_team, away_team, competition, goal_line, bet_type,
                   opening_odds, model_probability, market_probability, edge, stake,
                   xg_home, xg_away
            FROM value_picks
            WHERE match_date >= :start AND match_date <= :end
            ORDER BY edge DESC
        """), {'start': start_utc, 'end': end_utc})
        old_picks = r.fetchall()

        print(f"=== PICKS MODELO ANTIGUO ({len(old_picks)}) ===\n")
        old_set = set()
        for p in old_picks:
            key = f"{p.home_team} vs {p.away_team}|GL{p.goal_line}|{p.bet_type}"
            old_set.add(key)
            ev = (p.model_probability * p.opening_odds - 1) * p.stake
            print(f"  {p.home_team} vs {p.away_team} | GL{p.goal_line} {p.bet_type} @ {p.opening_odds}")
            print(f"    Prob: {p.model_probability:.3f} | Mkt: {p.market_probability:.3f} | Edge: {p.edge:.3f} | EV: {ev:+,.0f}")

        # Partidos con xG de hoy
        r = await s.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.home_xg, m.away_xg
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.fecha >= :start AND m.fecha <= :end
            AND m.home_xg IS NOT NULL AND m.away_xg IS NOT NULL
            ORDER BY m.league_name, m.home_team
        """), {'start': start_utc, 'end': end_utc})
        matches = r.fetchall()

        new_value_bets = []
        for m in matches:
            r2 = await s.execute(text("""
                SELECT goal_line, over_odds, under_odds, bookmaker
                FROM odds_data WHERE match_id = :mid ORDER BY goal_line
            """), {'mid': str(m.id)})
            odds_list = r2.fetchall()
            if not odds_list:
                continue

            for odds in odds_list:
                poisson = PoissonModel.calculate_over_under(float(m.home_xg), float(m.away_xg), float(odds.goal_line))
                mkt_over, mkt_under = margin_remover.remove_margin(float(odds.over_odds), float(odds.under_odds))

                edge_over = poisson.prob_over - mkt_over
                edge_under = poisson.prob_under - mkt_under
                ev_over = (poisson.prob_over * float(odds.over_odds) - 1) * 5000
                ev_under = (poisson.prob_under * float(odds.under_odds) - 1) * 5000

                if edge_over >= 0.08:
                    new_value_bets.append({
                        'match': f"{m.home_team} vs {m.away_team}",
                        'league': m.league_name, 'xg_h': float(m.home_xg), 'xg_a': float(m.away_xg),
                        'gl': float(odds.goal_line), 'type': 'OVER', 'odds': float(odds.over_odds),
                        'bk': odds.bookmaker, 'prob': poisson.prob_over, 'mkt': mkt_over,
                        'edge': edge_over, 'ev': ev_over
                    })
                if edge_under >= 0.08:
                    new_value_bets.append({
                        'match': f"{m.home_team} vs {m.away_team}",
                        'league': m.league_name, 'xg_h': float(m.home_xg), 'xg_a': float(m.away_xg),
                        'gl': float(odds.goal_line), 'type': 'UNDER', 'odds': float(odds.under_odds),
                        'bk': odds.bookmaker, 'prob': poisson.prob_under, 'mkt': mkt_under,
                        'edge': edge_under, 'ev': ev_under
                    })

        new_value_bets.sort(key=lambda x: x['edge'], reverse=True)

        print(f"\n=== VALUE BETS NUEVO POISSON BIVARIADO (edge >= 8%): {len(new_value_bets)} ===\n")
        new_set = set()
        for vb in new_value_bets:
            key = f"{vb['match']}|GL{vb['gl']}|{vb['type']}"
            new_set.add(key)
            print(f"  {vb['match']} ({vb['league']})")
            print(f"    xG: H={vb['xg_h']:.2f} A={vb['xg_a']:.2f} | GL{vb['gl']} {vb['type']} @ {vb['odds']} ({vb['bk']})")
            print(f"    Prob: {vb['prob']:.3f} | Mkt: {vb['mkt']:.3f} | Edge: {vb['edge']:.3f} | EV: {vb['ev']:+,.0f}")
            print()

        # Comparación
        print("=" * 80)
        print("COMPARACIÓN")
        print("=" * 80)
        only_old = old_set - new_set
        only_new = new_set - old_set
        common = old_set & new_set

        print(f"\nEn ambos modelos: {len(common)}")
        for c in sorted(common):
            print(f"  ✅ {c}")

        print(f"\nSolo en modelo ANTIGUO (desaparecen): {len(only_old)}")
        for o in sorted(only_old):
            print(f"  ❌ {o}")

        print(f"\nSolo en modelo NUEVO (aparecen): {len(only_new)}")
        for n in sorted(only_new):
            print(f"  🆕 {n}")

        # Comparar probabilidades para los picks del modelo antiguo
        print(f"\n{'='*80}")
        print("DETALLE: Probabilidades antiguo vs nuevo para picks existentes")
        print("=" * 80 + "\n")
        for p in old_picks:
            poisson = PoissonModel.calculate_over_under(float(p.xg_home), float(p.xg_away), float(p.goal_line))
            if p.bet_type.upper() == 'OVER':
                new_prob = poisson.prob_over
            else:
                new_prob = poisson.prob_under
            diff = new_prob - float(p.model_probability)
            print(f"  {p.home_team} vs {p.away_team} GL{p.goal_line} {p.bet_type}")
            print(f"    Antiguo: {float(p.model_probability):.4f} | Nuevo: {new_prob:.4f} | Diff: {diff:+.4f}")

    await db.close()

asyncio.run(main())
