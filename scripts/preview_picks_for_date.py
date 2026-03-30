"""
Preview picks para una fecha especifica (sin guardar en DB).

Uso:
    py scripts/preview_picks_for_date.py 2026-03-26
    py scripts/preview_picks_for_date.py tomorrow
"""
import asyncio
import argparse
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.workflow.match_retriever import MatchRetriever
from src.workflow.models import OddsData
from src.workflow.margin_remover import MarginRemover
from src.expected_goals_engine import ExpectedGoalsEngine
from src.prediction_models import MatchPredictionRequest, LambdaConfig
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.domain.services.lambda_calculator import LambdaCalculator
from src.domain.services.poisson_model import PoissonModel
from src.domain.services.platt_calibrator import CalibrationManager
from src.domain.models.competitive_context import CompetitiveContext, get_rules_for_context
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
from src.odds_extractor import OddsExtractor
from src.timezone_utils import format_chile_time
from sqlalchemy import text


async def main():
    parser = argparse.ArgumentParser(description="Preview picks for a date")
    parser.add_argument("date", help="Date (YYYY-MM-DD) or 'tomorrow'")
    args = parser.parse_args()

    if args.date == "tomorrow":
        target = date.today() + timedelta(days=1)
    else:
        target = date.fromisoformat(args.date)

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1, max_pool_size=5,
    ))
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY', os.getenv('API_KEY', '')),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30, timeout=30.0,
    ))
    await db.initialize()

    print(f"\n{'='*80}")
    print(f"PREVIEW PICKS - {target} (solo lectura, no guarda nada)")
    print(f"{'='*80}\n")

    # Get matches for target date
    async with db._get_session() as session:
        r = await session.execute(text("SELECT DISTINCT league_name FROM matches WHERE status = 'NS'"))
        synced = [row[0] for row in r.fetchall()]

    retriever = MatchRetriever(db, synced)
    matches = await retriever.get_matches_for_date(target)

    if not matches:
        print(f"No hay partidos para {target}")
        await api.close(); await db.close()
        return

    print(f"Partidos encontrados: {len(matches)}\n")
    for m in matches:
        print(f"  {m.home_team} vs {m.away_team} ({m.competition})")
    print()

    # Init services
    lambda_config = LambdaConfig()
    team_stats = TeamStatisticsService(db)
    league_stats = LeagueStatisticsService(db)
    lambda_calc = LambdaCalculator(lambda_config)
    xg_engine = ExpectedGoalsEngine(team_stats, league_stats, lambda_calculator=lambda_calc)
    margin_remover = MarginRemover()
    cal_mgr = CalibrationManager.load()

    # Init mapper for odds
    mapper_repo = ExternalIdMappingRepository(db)
    id_mapper = ExternalIdMapper(mapper_repo)

    # Get odds
    print(f"{'='*80}")
    print("OBTENIENDO ODDS")
    print(f"{'='*80}\n")

    matches_by_league = {}
    for match in matches:
        # Use leagues.external_id directly instead of mapper
        async with db._get_session() as session:
            r = await session.execute(text(
                "SELECT external_id FROM leagues WHERE id = :lid"
            ), {"lid": match.league_id})
            row = r.fetchone()
            league_ext = row[0] if row else None
        if league_ext:
            if league_ext not in matches_by_league:
                matches_by_league[league_ext] = []
            matches_by_league[league_ext].append(match)

    all_odds = {}
    for league_id, league_matches in matches_by_league.items():
        if league_id in [71, 128, 34]:
            season = 2026
        elif league_id in [9, 32, 5]:
            season = 2024
        else:
            season = 2025

        # Fetch odds by league
        page = 1
        odds_list = []
        while True:
            resp = await api._make_request("GET", "/odds",
                params={"league": league_id, "season": season, "page": page})
            if not resp.success or not resp.data:
                break
            paging = resp.data.get("paging", {})
            odds_list.extend(resp.data.get("response", []))
            if page >= paging.get("total", 1):
                break
            page += 1

        for match in league_matches:
            # Use matches.external_id directly
            async with db._get_session() as session:
                r = await session.execute(text(
                    "SELECT external_id FROM matches WHERE id = :mid"
                ), {"mid": match.match_id})
                row = r.fetchone()
                match_ext = row[0] if row else None
            if not match_ext:
                continue

            odds_data = None
            for item in odds_list:
                if item["fixture"]["id"] == match_ext:
                    odds_data = item
                    break

            # Fallback by fixture
            if not odds_data or not odds_data.get("bookmakers"):
                fb = await api._make_request("GET", "/odds", params={"fixture": str(match_ext)})
                if fb.success and fb.data:
                    fb_list = fb.data.get("response", [])
                    if fb_list and fb_list[0].get("bookmakers"):
                        odds_data = fb_list[0]

            if odds_data and odds_data.get("bookmakers"):
                totals = OddsExtractor.extract_totals_odds(odds_data)
                if totals:
                    mid = str(match.match_id)
                    all_odds[mid] = [OddsData(
                        match_id=mid, goal_line=o["goal_line"],
                        over_odds=o["over_odds"], under_odds=o["under_odds"],
                        bookmaker=o["bookmaker"], odds_type="opening",
                        fetched_at=datetime.utcnow()
                    ) for o in totals]
                    print(f"  {match.home_team} vs {match.away_team}: {len(totals)} lineas")
                else:
                    print(f"  {match.home_team} vs {match.away_team}: sin odds de totales")
            else:
                print(f"  {match.home_team} vs {match.away_team}: sin odds")

    # Calculate xG and find value bets
    print(f"\n{'='*80}")
    print("CALCULANDO xG Y BUSCANDO VALUE BETS")
    print(f"{'='*80}\n")

    value_bets = []

    for match in matches:
        mid = str(match.match_id)
        if mid not in all_odds:
            continue

        # Load context
        match_context = None
        context_rules = get_rules_for_context(None)
        async with db._get_session() as session:
            ctx_r = await session.execute(text(
                "SELECT competition_type, team_type, importance FROM leagues WHERE id = :lid"
            ), {"lid": match.league_id})
            ctx_row = ctx_r.fetchone()
            if ctx_row and ctx_row[0]:
                match_context = CompetitiveContext(ctx_row[1] or "club", ctx_row[0], ctx_row[2] or "high")
                context_rules = get_rules_for_context(match_context)

        if not context_rules.include_in_predictions:
            ctx_label = match_context.competition_type if match_context else "unknown"
            print(f"[SKIP] {match.home_team} vs {match.away_team}: contexto '{ctx_label}' excluido")
            continue

        ctx_tag = f" [{match_context.competition_type}]" if match_context and match_context.competition_type != "league" else ""

        # Get season
        async with db._get_session() as session:
            lr = await session.execute(text("SELECT season FROM leagues WHERE id = :lid"), {"lid": match.league_id})
            season = lr.fetchone()[0] if lr.fetchone else 2025

        try:
            request = MatchPredictionRequest(
                match_id=match.match_id, home_team=match.home_team, away_team=match.away_team,
                home_team_id=match.home_team_id, away_team_id=match.away_team_id,
                league_id=match.league_id, reference_date=match.kickoff_time, season=season)
            xg = await xg_engine.calculate_expected_goals(request)

            if xg.expected_home_goals is None:
                print(f"{match.home_team} vs {match.away_team}{ctx_tag}: xG no disponible ({xg.error_message})")
                continue

            print(f"{match.home_team} vs {match.away_team}{ctx_tag}:")
            print(f"  xG: Home {xg.expected_home_goals:.2f}, Away {xg.expected_away_goals:.2f}")

            min_edge = context_rules.min_edge_threshold

            for odds in all_odds[mid]:
                poisson = PoissonModel.calculate_over_under(
                    xg.expected_home_goals, xg.expected_away_goals, odds.goal_line,
                    rho=lambda_config.rho_dixon_coles)

                p_cal_over, cm_over = cal_mgr.calibrate(poisson.prob_over, "over", odds.goal_line)
                p_cal_under, cm_under = cal_mgr.calibrate(poisson.prob_under, "under", odds.goal_line)
                mkt_over, mkt_under = margin_remover.remove_margin(odds.over_odds, odds.under_odds)

                edge_over = p_cal_over - mkt_over
                edge_under = p_cal_under - mkt_under

                if edge_over >= min_edge:
                    ev = (p_cal_over * odds.over_odds - 1) * 5000
                    value_bets.append({
                        "match": f"{match.home_team} vs {match.away_team}",
                        "ctx": match_context.competition_type if match_context else "league",
                        "gl": odds.goal_line, "bt": "OVER", "odds": odds.over_odds,
                        "bk": odds.bookmaker, "p_raw": poisson.prob_over, "p_cal": p_cal_over,
                        "mkt": mkt_over, "edge": edge_over, "ev": ev,
                        "xg_h": xg.expected_home_goals, "xg_a": xg.expected_away_goals,
                        "kickoff": match.kickoff_time,
                    })
                    print(f"  ** GL{odds.goal_line} OVER @ {odds.over_odds} ({odds.bookmaker}): Edge {edge_over:.1%} - VALUE BET")
                elif edge_under >= min_edge:
                    ev = (p_cal_under * odds.under_odds - 1) * 5000
                    value_bets.append({
                        "match": f"{match.home_team} vs {match.away_team}",
                        "ctx": match_context.competition_type if match_context else "league",
                        "gl": odds.goal_line, "bt": "UNDER", "odds": odds.under_odds,
                        "bk": odds.bookmaker, "p_raw": poisson.prob_under, "p_cal": p_cal_under,
                        "mkt": mkt_under, "edge": edge_under, "ev": ev,
                        "xg_h": xg.expected_home_goals, "xg_a": xg.expected_away_goals,
                        "kickoff": match.kickoff_time,
                    })
                    print(f"  ** GL{odds.goal_line} UNDER @ {odds.under_odds} ({odds.bookmaker}): Edge {edge_under:.1%} - VALUE BET")

        except Exception as e:
            print(f"{match.home_team} vs {match.away_team}{ctx_tag}: Error - {e}")

    # Summary
    print(f"\n{'='*80}")
    print(f"RESUMEN - {target}")
    print(f"{'='*80}\n")

    if not value_bets:
        print("No se encontraron value bets\n")
    else:
        # Best pick per match
        by_match = {}
        for vb in value_bets:
            key = vb["match"]
            if key not in by_match or vb["ev"] > by_match[key]["ev"]:
                by_match[key] = vb

        print(f"{len(value_bets)} value bets detectados, {len(by_match)} picks (1 por partido)\n")
        total_stake = 0
        for vb in sorted(by_match.values(), key=lambda x: -x["ev"]):
            kickoff_str = format_chile_time(vb["kickoff"]) if vb.get("kickoff") else "??:??"
            ctx_str = f" [{vb['ctx']}]" if vb["ctx"] != "league" else ""
            print(f"  {vb['match']}{ctx_str}")
            print(f"    {kickoff_str} | xG: {vb['xg_h']:.2f} vs {vb['xg_a']:.2f}")
            print(f"    GL{vb['gl']} {vb['bt']} @ {vb['odds']} ({vb['bk']})")
            print(f"    Raw: {vb['p_raw']:.1%} -> Cal: {vb['p_cal']:.1%} | Mkt: {vb['mkt']:.1%}")
            print(f"    Edge: {vb['edge']:.1%} | EV: {vb['ev']:+,.0f} CLP | Stake: 5,000 CLP")
            print()
            total_stake += 5000

        print(f"Total a apostar: {total_stake:,.0f} CLP")

    print(f"\n(PREVIEW - nada guardado en DB)\n")

    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
