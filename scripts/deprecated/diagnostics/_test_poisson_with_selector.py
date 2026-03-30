#!/usr/bin/env python3
"""Simular picks finales del nuevo Poisson bivariado con PickSelector."""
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
    from src.pick_selector import PickSelector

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
        # Picks antiguos
        r = await s.execute(text("""
            SELECT home_team, away_team, competition, goal_line, bet_type,
                   opening_odds, model_probability, market_probability, edge, stake,
                   xg_home, xg_away
            FROM value_picks
            WHERE match_date >= :start AND match_date <= :end
            ORDER BY edge DESC
        """), {'start': start_utc, 'end': end_utc})
        old_picks = r.fetchall()

        # Partidos con xG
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
                hxg, axg = float(m.home_xg), float(m.away_xg)
                gl = float(odds.goal_line)
                o_odds, u_odds = float(odds.over_odds), float(odds.under_odds)

                poisson = PoissonModel.calculate_over_under(hxg, axg, gl)
                mkt_over, mkt_under = margin_remover.remove_margin(o_odds, u_odds)

                edge_over = poisson.prob_over - mkt_over
                edge_under = poisson.prob_under - mkt_under
                ev_over = (poisson.prob_over * o_odds - 1) * 5000
                ev_under = (poisson.prob_under * u_odds - 1) * 5000

                if edge_over >= 0.08:
                    new_value_bets.append({
                        'match': f"{m.home_team} vs {m.away_team}",
                        'goal_line': gl, 'bet_type': 'OVER', 'odds': o_odds,
                        'model_prob': poisson.prob_over, 'market_prob': mkt_over,
                        'edge': edge_over, 'expected_value': ev_over, 'stake': 5000.0,
                        'xg_home': hxg, 'xg_away': axg,
                        'bookmaker': odds.bookmaker, 'competition': m.league_name
                    })
                if edge_under >= 0.08:
                    new_value_bets.append({
                        'match': f"{m.home_team} vs {m.away_team}",
                        'goal_line': gl, 'bet_type': 'UNDER', 'odds': u_odds,
                        'model_prob': poisson.prob_under, 'market_prob': mkt_under,
                        'edge': edge_under, 'expected_value': ev_under, 'stake': 5000.0,
                        'xg_home': hxg, 'xg_away': axg,
                        'bookmaker': odds.bookmaker, 'competition': m.league_name
                    })

    # Aplicar PickSelector
    final_picks = PickSelector.select_best_pick_per_match(new_value_bets)
    final_picks.sort(key=lambda x: x['edge'], reverse=True)

    print(f"{'='*80}")
    print(f"MODELO ANTIGUO: {len(old_picks)} picks")
    print(f"{'='*80}\n")
    for p in old_picks:
        ev = (float(p.model_probability) * float(p.opening_odds) - 1) * float(p.stake)
        print(f"  {p.home_team} vs {p.away_team} ({p.competition})")
        print(f"    GL{p.goal_line} {p.bet_type} @ {p.opening_odds} | Edge: {float(p.edge):.1%} | EV: {ev:+,.0f} CLP")

    print(f"\n{'='*80}")
    print(f"NUEVO POISSON + PICKSELECTOR: {len(final_picks)} picks")
    print(f"{'='*80}\n")
    for p in final_picks:
        print(f"  {p['match']} ({p['competition']})")
        print(f"    GL{p['goal_line']} {p['bet_type']} @ {p['odds']} | Edge: {p['edge']:.1%} | EV: {p['expected_value']:+,.0f} CLP")

    # Comparar pick por pick
    print(f"\n{'='*80}")
    print("COMPARACIÓN PICK A PICK")
    print(f"{'='*80}\n")

    old_by_match = {}
    for p in old_picks:
        key = f"{p.home_team} vs {p.away_team}"
        old_by_match[key] = p

    new_by_match = {}
    for p in final_picks:
        new_by_match[p['match']] = p

    all_matches = sorted(set(list(old_by_match.keys()) + list(new_by_match.keys())))
    for match in all_matches:
        old = old_by_match.get(match)
        new = new_by_match.get(match)
        print(f"  {match}:")
        if old and new:
            old_key = f"GL{old.goal_line} {old.bet_type}"
            new_key = f"GL{new['goal_line']} {new['bet_type']}"
            if old_key.upper() == new_key.upper():
                print(f"    ✅ Mismo pick: {new_key} @ {new['odds']} | Edge: {new['edge']:.1%}")
            else:
                print(f"    🔄 CAMBIÓ: {old_key} @ {old.opening_odds} → {new_key} @ {new['odds']}")
                print(f"       Edge antiguo: {float(old.edge):.1%} → Edge nuevo: {new['edge']:.1%}")
        elif old and not new:
            print(f"    ❌ ELIMINADO (no pasa filtros PickSelector)")
        elif new and not old:
            print(f"    🆕 NUEVO: GL{new['goal_line']} {new['bet_type']} @ {new['odds']} | Edge: {new['edge']:.1%}")

    await db.close()

asyncio.run(main())
