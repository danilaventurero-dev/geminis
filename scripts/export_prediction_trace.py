"""
Export a prediction pipeline trace as JSON.

Usage:
    python scripts/export_prediction_trace.py --match-id <uuid> --output trace.json
    python scripts/export_prediction_trace.py --date 2026-04-10 --output trace.json

By default this exports both the migrated and legacy traces when possible.
"""

import argparse
import asyncio
import json
import os
import sys
import types
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()


def _ensure_selenium_stubs():
    if "selenium" in sys.modules:
        return

    selenium = types.ModuleType("selenium")
    webdriver = types.ModuleType("selenium.webdriver")
    webdriver.ChromeOptions = type("ChromeOptions", (), {})
    webdriver.Chrome = type("Chrome", (), {})
    webdriver.common = types.ModuleType("selenium.webdriver.common")
    webdriver.support = types.ModuleType("selenium.webdriver.support")
    webdriver.support.ui = types.ModuleType("selenium.webdriver.support.ui")
    webdriver.support.expected_conditions = types.ModuleType("selenium.webdriver.support.expected_conditions")

    by_module = types.ModuleType("selenium.webdriver.common.by")
    by_module.By = type("By", (), {"TAG_NAME": "tag_name", "CLASS_NAME": "class_name", "XPATH": "xpath"})
    ui_module = types.ModuleType("selenium.webdriver.support.ui")
    ui_module.WebDriverWait = type("WebDriverWait", (), {})
    ec_module = types.ModuleType("selenium.webdriver.support.expected_conditions")
    ec_module.presence_of_element_located = lambda *args, **kwargs: None
    exceptions_module = types.ModuleType("selenium.common.exceptions")
    exceptions_module.TimeoutException = type("TimeoutException", (Exception,), {})
    exceptions_module.NoSuchElementException = type("NoSuchElementException", (Exception,), {})

    sys.modules["selenium"] = selenium
    sys.modules["selenium.webdriver"] = webdriver
    sys.modules["selenium.webdriver.common"] = types.ModuleType("selenium.webdriver.common")
    sys.modules["selenium.webdriver.common.by"] = by_module
    sys.modules["selenium.webdriver.support"] = types.ModuleType("selenium.webdriver.support")
    sys.modules["selenium.webdriver.support.ui"] = ui_module
    sys.modules["selenium.webdriver.support.expected_conditions"] = ec_module
    sys.modules["selenium.common"] = types.ModuleType("selenium.common")
    sys.modules["selenium.common.exceptions"] = exceptions_module

    selenium.webdriver = webdriver
    selenium.common = sys.modules["selenium.common"]
    webdriver.common = sys.modules["selenium.webdriver.common"]
    webdriver.support = sys.modules["selenium.webdriver.support"]
    webdriver.support.ui = ui_module
    webdriver.support.expected_conditions = ec_module


def _round_float(value):
    return round(value, 6) if isinstance(value, float) else value


def _serialize_prediction(prediction):
    return {
        "goal_line": _round_float(prediction.goal_line),
        "model_prob_over": _round_float(prediction.model_prob_over),
        "model_prob_under": _round_float(prediction.model_prob_under),
        "expected_home_goals": _round_float(prediction.expected_home_goals),
        "expected_away_goals": _round_float(prediction.expected_away_goals),
    }


def _serialize_value_bet(value_bet):
    return {
        "goal_line": _round_float(value_bet.goal_line),
        "bet_type": value_bet.bet_type,
        "model_prob": _round_float(value_bet.model_prob),
        "market_odds": _round_float(value_bet.market_odds),
        "implied_prob": _round_float(value_bet.implied_prob),
        "edge": _round_float(value_bet.edge),
        "stake": _round_float(value_bet.stake),
    }


def _serialize_trace(match, odds_payload, odds_calls, margin_remover, engine, value_detector, summary):
    total_matches = getattr(summary, "total_matches", getattr(summary, "matches_processed", 0))
    return {
        "match": {
            "match_id": str(match.match_id),
            "league_id": str(match.league_id),
            "match_external_id": match.match_external_id,
            "league_external_id": match.league_external_id,
            "league_name": match.league_name,
            "country": match.country,
            "season": match.season,
            "home_team": match.home_team,
            "away_team": match.away_team,
            "kickoff_time": match.kickoff_time.isoformat(),
        },
        "odds": {
            "calls": odds_calls,
            "extracted": [
                {
                    "goal_line": _round_float(item["goal_line"]),
                    "over_odds": _round_float(item["over_odds"]),
                    "under_odds": _round_float(item["under_odds"]),
                    "bookmaker": item["bookmaker"],
                }
                for item in odds_payload
            ],
        },
        "margin_removed": [
            {
                "goal_line": _round_float(engine.calls[index][4]),
                "over_odds": _round_float(call[0]),
                "under_odds": _round_float(call[1]),
                "fair_prob_over": _round_float(result[0]),
                "fair_prob_under": _round_float(result[1]),
            }
            for index, (call, result) in enumerate(zip(margin_remover.calls, margin_remover.results))
        ],
        "predictions": [_serialize_prediction(prediction) for prediction in engine.results],
        "value_detections": [_serialize_value_bet(value_bet) for value_bet in value_detector.results],
        "summary": {
            "total_matches": total_matches,
            "matches_processed": summary.matches_processed,
            "predictions_generated": summary.predictions_generated,
            "value_bets_identified": summary.value_bets_identified,
            "warnings": summary.warnings,
            "errors": summary.errors,
        },
    }


async def _build_db():
    from src.config_models import DatabaseConfig, APIConfig
    from src.database_manager import DatabaseManager
    from src.api_client import APIClient

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1,
        max_pool_size=5,
    ))
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))
    await db.initialize()
    return db, api


async def _fetch_match_by_id(db, match_id: UUID):
    from sqlalchemy import text
    from src.application.prediction.use_cases import PredictableMatch

    async with db._get_session() as session:
        result = await session.execute(text("""
            SELECT
                m.id,
                m.external_id,
                m.league_id,
                l.external_id,
                l.name,
                l.country,
                l.season,
                m.home_team,
                m.away_team,
                m.fecha,
                m.status,
                m.home_team_id,
                m.away_team_id
            FROM matches m
            JOIN leagues l ON l.id = m.league_id
            WHERE m.id = :match_id
            LIMIT 1
        """), {"match_id": str(match_id)})
        row = result.fetchone()
        if not row:
            return None
        return PredictableMatch(
            match_id=row[0],
            match_external_id=row[1],
            league_id=row[2],
            league_external_id=row[3],
            league_name=row[4],
            country=row[5],
            season=row[6],
            home_team=row[7],
            away_team=row[8],
            kickoff_time=row[9],
            status=row[10],
            home_team_id=row[11],
            away_team_id=row[12],
        )


async def _fetch_match_for_date(db, target_date: date):
    from sqlalchemy import text
    from src.application.prediction.use_cases import PredictableMatch
    from src.timezone_utils import get_chile_day_range_utc

    utc_start, utc_end = get_chile_day_range_utc(target_date)
    async with db._get_session() as session:
        result = await session.execute(text("""
            SELECT
                m.id,
                m.external_id,
                m.league_id,
                l.external_id,
                l.name,
                l.country,
                l.season,
                m.home_team,
                m.away_team,
                m.fecha,
                m.status,
                m.home_team_id,
                m.away_team_id
            FROM matches m
            JOIN leagues l ON l.id = m.league_id
            WHERE m.fecha >= :utc_start
              AND m.fecha <= :utc_end
              AND EXISTS (
                  SELECT 1
                  FROM matches ms
                  WHERE ms.league_id = l.id
                    AND ms.round IS NOT NULL
                    AND ms.round > 0
              )
            ORDER BY l.external_id ASC, m.fecha ASC
            LIMIT 1
        """), {"utc_start": utc_start, "utc_end": utc_end})
        row = result.fetchone()
        if not row:
            return None
        return PredictableMatch(
            match_id=row[0],
            match_external_id=row[1],
            league_id=row[2],
            league_external_id=row[3],
            league_name=row[4],
            country=row[5],
            season=row[6],
            home_team=row[7],
            away_team=row[8],
            kickoff_time=row[9],
            status=row[10],
            home_team_id=row[11],
            away_team_id=row[12],
        )


async def _run_migrated_trace(db, api, match):
    from src.application.prediction.use_cases import PredictMatchesUseCase
    from src.domain.services.lambda_calculator import LambdaCalculator
    from src.odds_fetcher import OddsFetcher as APIOddsFetcher
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.league_statistics_service import LeagueStatisticsService
    from src.team_statistics_service import TeamStatisticsService
    from src.workflow.margin_remover import MarginRemover
    from src.workflow.prediction_engine import PredictionEngine
    from src.workflow.value_detector import ValueDetector
    from src.odds_extractor import OddsExtractor

    class Repo:
        async def get_matches_for_date(self, target_date):
            return [match]

        async def get_match_by_id(self, match_id):
            return match

    class RecorderOddsProvider(APIOddsFetcher):
        def __init__(self, client):
            super().__init__(client)
            self.calls = []
            self.fixture_calls = []
            self.fixture_results = []

        async def fetch_odds_for_league(self, league_external_id, season):
            self.calls.append((league_external_id, season))
            return await super().fetch_odds_for_league(league_external_id, season)

        async def fetch_odds_for_fixtures(self, fixture_ids):
            self.fixture_calls.append(list(fixture_ids))
            result = await super().fetch_odds_for_fixtures(fixture_ids)
            self.fixture_results.append(result)
            return result

    class RecorderPredictionEngine(PredictionEngine):
        def __init__(self, db_manager, xg_engine):
            super().__init__(db_manager, xg_engine)
            self.calls = []
            self.results = []

        async def generate_prediction(self, match_id, home_team, away_team, league_id, goal_line, *args, **kwargs):
            self.calls.append((str(match_id), home_team, away_team, str(league_id), goal_line))
            result = await super().generate_prediction(match_id, home_team, away_team, league_id, goal_line, *args, **kwargs)
            self.results.append(result)
            return result

    class RecorderValueDetector(ValueDetector):
        def __init__(self, db_manager):
            super().__init__(db_manager)
            self.calls = []
            self.results = []

        async def detect_value(self, *args, **kwargs):
            self.calls.append(args)
            result = await super().detect_value(*args, **kwargs)
            if result is not None:
                self.results.append(result)
            return result

    class RecorderMarginRemover(MarginRemover):
        def __init__(self):
            super().__init__()
            self.calls = []
            self.results = []

        def remove_margin(self, over_odds, under_odds):
            self.calls.append((over_odds, under_odds))
            result = super().remove_margin(over_odds, under_odds)
            self.results.append(result)
            return result

    team_stats = TeamStatisticsService(db)
    league_stats = LeagueStatisticsService(db)
    xg_engine = ExpectedGoalsEngine(
        team_stats_service=team_stats,
        league_stats_service=league_stats,
        lambda_calculator=LambdaCalculator(),
    )
    odds_provider = RecorderOddsProvider(api)
    prediction_engine = RecorderPredictionEngine(db, xg_engine)
    value_detector = RecorderValueDetector(db)
    margin_remover = RecorderMarginRemover()
    use_case = PredictMatchesUseCase(
        repository=Repo(),
        odds_provider=odds_provider,
        prediction_engine=prediction_engine,
        value_detector=value_detector,
        margin_remover=margin_remover,
    )

    batch = await use_case.execute_for_date(match.kickoff_time.date())
    odds_payload = await odds_provider.fetch_odds_for_league(match.league_external_id, match.season)
    resolved_odds = odds_payload.get(match.match_external_id)
    if odds_provider.fixture_results:
        resolved_odds = odds_provider.fixture_results[-1].get(match.match_external_id, resolved_odds)
    from src.odds_extractor import OddsExtractor
    extracted = OddsExtractor.extract_totals_odds(resolved_odds) if resolved_odds else []
    return _serialize_trace(
        match,
        extracted,
        ([{"league_external_id": match.league_external_id, "season": match.season}] +
         [{"fixture_ids": ids} for ids in odds_provider.fixture_calls]),
        margin_remover,
        prediction_engine,
        value_detector,
        batch,
    )


async def _run_legacy_trace(db, api, match):
    _ensure_selenium_stubs()
    from src.workflow.workflow_orchestrator import WorkflowOrchestrator
    from src.workflow.models import WorkflowSummary
    from src.odds_extractor import OddsExtractor
    from src.workflow.models import OddsData
    from src.workflow.margin_remover import MarginRemover
    from src.workflow.prediction_engine import PredictionEngine
    from src.workflow.value_detector import ValueDetector
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.team_statistics_service import TeamStatisticsService
    from src.league_statistics_service import LeagueStatisticsService
    from src.domain.services.lambda_calculator import LambdaCalculator

    class RecorderOddsFetcher:
        def __init__(self):
            self.calls = []

        async def fetch_opening_odds(self, match_id, home_team, away_team, kickoff_time, competition):
            self.calls.append((match_id, home_team, away_team, competition))
            resp = await api._make_request("GET", "/odds", params={"fixture": str(match.match_external_id)})
            if not resp.success or not resp.data:
                return []
            odds_data = resp.data.get("response", [])
            if not odds_data:
                return []
            extracted = OddsExtractor.extract_totals_odds(odds_data[0])
            return [
                OddsData(match_id=str(match.match_id), goal_line=o["goal_line"], over_odds=o["over_odds"], under_odds=o["under_odds"], bookmaker=o["bookmaker"], odds_type="opening", fetched_at=datetime.utcnow())
                for o in extracted
            ]

    class RecorderMarginRemover(MarginRemover):
        def __init__(self):
            super().__init__()
            self.calls = []
            self.results = []

        def remove_margin(self, over_odds, under_odds):
            self.calls.append((over_odds, under_odds))
            result = super().remove_margin(over_odds, under_odds)
            self.results.append(result)
            return result

    class RecorderPredictionEngine(PredictionEngine):
        def __init__(self, db_manager, xg_engine):
            super().__init__(db_manager, xg_engine)
            self.calls = []
            self.results = []

        async def generate_prediction(self, match_id, home_team, away_team, league_id, goal_line, *args, **kwargs):
            self.calls.append((str(match_id), home_team, away_team, str(league_id), goal_line))
            result = await super().generate_prediction(match_id, home_team, away_team, league_id, goal_line, *args, **kwargs)
            self.results.append(result)
            return result

    class RecorderValueDetector(ValueDetector):
        def __init__(self, db_manager):
            super().__init__(db_manager)
            self.calls = []
            self.results = []

        async def detect_value(self, *args, **kwargs):
            self.calls.append(args)
            result = await super().detect_value(*args, **kwargs)
            if result is not None:
                self.results.append(result)
            return result

    workflow = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    workflow.db = db
    workflow.odds_fetcher = RecorderOddsFetcher()
    workflow.margin_remover = RecorderMarginRemover()
    workflow.prediction_engine = RecorderPredictionEngine(db, ExpectedGoalsEngine(
        TeamStatisticsService(db),
        LeagueStatisticsService(db),
        LambdaCalculator(),
    ))
    workflow.value_detector = RecorderValueDetector(db)
    workflow.logger = __import__("logging").getLogger("trace.legacy")
    workflow.workflow_logger = type("Logger", (), {})()

    summary = WorkflowSummary(workflow_date=match.kickoff_time.date())
    summary.matches_retrieved = 1
    summary.matches_processed = 1
    await workflow._process_match(
        __import__("src.workflow.match_retriever", fromlist=["MatchInfo"]).MatchInfo(
            match.match_id, match.home_team, match.away_team, match.league_name, match.kickoff_time, match.league_id, match.home_team_id, match.away_team_id
        ),
        summary,
    )

    odds_data = []
    try:
        resp = await api._make_request("GET", "/odds", params={"fixture": str(match.match_external_id)})
        if resp.success and resp.data and resp.data.get("response"):
            odds_data = OddsExtractor.extract_totals_odds(resp.data["response"][0])
    except Exception:
        odds_data = []

    return _serialize_trace(
        match,
        odds_data,
        [{"match_id": str(match.match_id), "home_team": match.home_team, "away_team": match.away_team, "competition": match.league_name}],
        workflow.margin_remover,
        workflow.prediction_engine,
        workflow.value_detector,
        summary,
    )


async def main():
    parser = argparse.ArgumentParser(description="Export a prediction trace snapshot")
    parser.add_argument("--match-id", help="Match UUID to export")
    parser.add_argument("--date", help="Chile date (YYYY-MM-DD) to export the first match on that day")
    parser.add_argument("--output", required=True, help="Output JSON file")
    parser.add_argument("--source", choices=["migrated", "legacy", "both"], default="both")
    args = parser.parse_args()

    if not args.match_id and not args.date:
        parser.error("provide --match-id or --date")

    db, api = await _build_db()
    try:
        if args.match_id:
            match = await _fetch_match_by_id(db, UUID(args.match_id))
        else:
            match = await _fetch_match_for_date(db, date.fromisoformat(args.date))

        if not match:
            raise SystemExit("Match not found")

        payload: Dict[str, Any] = {}
        if args.source in ("migrated", "both"):
            payload["migrated"] = await _run_migrated_trace(db, api, match)
        if args.source in ("legacy", "both"):
            payload["legacy"] = await _run_legacy_trace(db, api, match)

        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True))
        print(output_path)
    finally:
        await api.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
