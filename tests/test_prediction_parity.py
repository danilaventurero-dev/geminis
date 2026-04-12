import json
import logging
import sys
import types
from datetime import datetime, date
from pathlib import Path
from uuid import UUID

import pytest

# Stub selenium for workflow module import.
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

sys.modules.setdefault("selenium", selenium)
sys.modules.setdefault("selenium.webdriver", webdriver)
sys.modules.setdefault("selenium.webdriver.common", types.ModuleType("selenium.webdriver.common"))
sys.modules.setdefault("selenium.webdriver.common.by", by_module)
sys.modules.setdefault("selenium.webdriver.support", types.ModuleType("selenium.webdriver.support"))
sys.modules.setdefault("selenium.webdriver.support.ui", ui_module)
sys.modules.setdefault("selenium.webdriver.support.expected_conditions", ec_module)
sys.modules.setdefault("selenium.common", types.ModuleType("selenium.common"))
sys.modules.setdefault("selenium.common.exceptions", exceptions_module)

selenium.webdriver = webdriver
selenium.common = sys.modules["selenium.common"]
webdriver.common = sys.modules["selenium.webdriver.common"]
webdriver.support = sys.modules["selenium.webdriver.support"]
webdriver.support.ui = ui_module
webdriver.support.expected_conditions = ec_module

from src.application.prediction.use_cases import PredictMatchesUseCase, PredictableMatch
from src.odds_extractor import OddsExtractor
from src.workflow.models import OddsData, Prediction, ValueBet, WorkflowSummary
from src.workflow.workflow_orchestrator import WorkflowOrchestrator
from src.workflow.match_retriever import MatchInfo


def _odds_fixture():
    return {
        "bookmakers": [
            {
                "name": "Bet365",
                "bets": [
                    {
                        "id": 5,
                        "name": "Goals Over/Under",
                        "values": [
                            {"value": "Over 2.5", "odd": "1.80"},
                            {"value": "Under 2.5", "odd": "2.00"},
                            {"value": "Over 3.5", "odd": "2.90"},
                            {"value": "Under 3.5", "odd": "1.45"},
                        ],
                    }
                ],
            }
        ]
    }


def _normalize_odds(odds_payload):
    return [
        (item["goal_line"], item["over_odds"], item["under_odds"], item["bookmaker"])
        for item in OddsExtractor.extract_totals_odds(odds_payload)
    ]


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
                    "goal_line": _round_float(goal_line),
                    "over_odds": _round_float(over_odds),
                    "under_odds": _round_float(under_odds),
                    "bookmaker": bookmaker,
                }
                for goal_line, over_odds, under_odds, bookmaker in _normalize_odds(odds_payload)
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


def _normalize_trace(trace):
    normalized = json.loads(json.dumps(trace))
    if "odds" in normalized:
        normalized["odds"].pop("calls", None)
    else:
        for side in ("migrated", "legacy"):
            normalized[side]["odds"].pop("calls", None)
    return normalized


class RecordingOddsProvider:
    def __init__(self, payload_by_league):
        self.payload_by_league = payload_by_league
        self.calls = []

    async def fetch_odds_for_league(self, league_external_id, season):
        self.calls.append((league_external_id, season))
        return self.payload_by_league.get(league_external_id, {})


class RecordingWorkflowOddsFetcher:
    def __init__(self, odds_by_match_id):
        self.odds_by_match_id = odds_by_match_id
        self.calls = []

    async def fetch_opening_odds(self, match_id, home_team, away_team, kickoff_time, competition):
        self.calls.append((match_id, home_team, away_team, competition))
        return self.odds_by_match_id.get(match_id, [])


class RecordingPredictionEngine:
    def __init__(self):
        self.calls = []
        self.results = []

    async def generate_prediction(self, match_id, home_team, away_team, league_id, goal_line, *args, **kwargs):
        self.calls.append((str(match_id), home_team, away_team, str(league_id), goal_line))
        result = Prediction(
            match_id=str(match_id),
            goal_line=goal_line,
            model_prob_over=0.61,
            model_prob_under=0.39,
            created_at=datetime.utcnow(),
            expected_home_goals=1.4,
            expected_away_goals=1.1,
        )
        self.results.append(result)
        return result


class RecordingValueDetector:
    def __init__(self):
        self.calls = []
        self.results = []

    async def detect_value(self, *args, **kwargs):
        self.calls.append(args)
        result = ValueBet(
            match_id=str(args[0]),
            goal_line=args[4],
            bet_type="over",
            model_prob=args[5],
            market_odds=args[9],
            implied_prob=args[7],
            edge=0.08,
            stake=2.0,
        )
        self.results.append(result)
        return result


class RecordingMarginRemover:
    def __init__(self):
        self.calls = []
        self.results = []

    def remove_margin(self, over_odds, under_odds):
        from src.workflow.margin_remover import MarginRemover

        self.calls.append((over_odds, under_odds))
        result = MarginRemover().remove_margin(over_odds, under_odds)
        self.results.append(result)
        return result


class FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row

    def fetchall(self):
        return [self._row] if self._row is not None else []


class FakeSession:
    async def execute(self, query, params=None):
        text = str(query)
        if "expected_home_goals" in text and "expected_away_goals" in text:
            return FakeResult((1.4, 1.1))
        return FakeResult(None)

    async def commit(self):
        return None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeDbManager:
    def _get_session(self):
        return FakeSession()


class FakeRepository:
    def __init__(self, match):
        self.match = match

    async def get_matches_for_date(self, target_date):
        return [self.match]

    async def get_match_by_id(self, match_id):
        return self.match


@pytest.mark.asyncio
async def test_migrated_batch_matches_legacy_workflow_parity():
    match_id = UUID("11111111-1111-1111-1111-111111111111")
    league_id = UUID("22222222-2222-2222-2222-222222222222")
    match_external_id = 101
    league_external_id = 140

    match = PredictableMatch(
        match_id=match_id,
        match_external_id=match_external_id,
        league_id=league_id,
        league_external_id=league_external_id,
        league_name="La Liga",
        country="Spain",
        season=2025,
        home_team="A",
        away_team="B",
        kickoff_time=datetime(2026, 4, 10, 15, 0),
        status="NS",
        home_team_id=None,
        away_team_id=None,
    )

    legacy_match = MatchInfo(
        match_id=match_id,
        home_team="A",
        away_team="B",
        competition="La Liga",
        kickoff_time=datetime(2026, 4, 10, 15, 0),
        league_id=league_id,
        home_team_id=None,
        away_team_id=None,
    )

    odds_fixture = _odds_fixture()
    provider = RecordingOddsProvider({league_external_id: {match_external_id: odds_fixture}})
    expected_totals = _normalize_odds(odds_fixture)
    workflow_odds = RecordingWorkflowOddsFetcher({str(match_id): [
        OddsData(str(match_id), 2.5, 1.80, 2.00, "Bet365", "opening", datetime.utcnow()),
        OddsData(str(match_id), 3.5, 2.90, 1.45, "Bet365", "opening", datetime.utcnow()),
    ]})

    migration_engine = RecordingPredictionEngine()
    workflow_engine = RecordingPredictionEngine()
    migration_value_detector = RecordingValueDetector()
    workflow_value_detector = RecordingValueDetector()
    migration_margin_remover = RecordingMarginRemover()
    workflow_margin_remover = RecordingMarginRemover()

    migrated_use_case = PredictMatchesUseCase(
        repository=FakeRepository(match),
        odds_provider=provider,
        prediction_engine=migration_engine,
        value_detector=migration_value_detector,
        margin_remover=migration_margin_remover,
    )

    workflow = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    workflow.db = FakeDbManager()
    workflow.odds_fetcher = workflow_odds
    workflow.margin_remover = workflow_margin_remover
    workflow.prediction_engine = workflow_engine
    workflow.value_detector = workflow_value_detector
    workflow.logger = logging.getLogger("test.workflow")
    workflow.workflow_logger = type("Logger", (), {})()

    result = await migrated_use_case.execute_for_date(date(2026, 4, 10))
    summary = WorkflowSummary(workflow_date=date(2026, 4, 10))
    summary.matches_retrieved = 1
    summary.matches_processed = 1
    await workflow._process_match(legacy_match, summary)

    assert result.total_matches == 1
    assert result.matches_processed == 1
    assert result.predictions_generated == summary.predictions_generated == 2
    assert result.value_bets_identified == summary.value_bets_identified == 2
    assert result.warnings == summary.warnings == []
    assert result.errors == summary.errors == []
    assert expected_totals == [
        (2.5, 1.8, 2.0, "Bet365"),
        (3.5, 2.9, 1.45, "Bet365"),
    ]
    assert provider.calls == [(league_external_id, 2025)]
    assert workflow_odds.calls == [(str(match_id), "A", "B", "La Liga")]
    assert migration_engine.calls == workflow_engine.calls == [
        (str(match_id), "A", "B", str(league_id), 2.5),
        (str(match_id), "A", "B", str(league_id), 3.5),
    ]
    assert migration_margin_remover.calls == workflow_margin_remover.calls == [
        (1.8, 2.0),
        (2.9, 1.45),
    ]
    assert migration_margin_remover.results == workflow_margin_remover.results
    assert len(migration_value_detector.calls) == len(workflow_value_detector.calls) == 2
    assert [call[4] for call in migration_value_detector.calls] == [2.5, 3.5]
    assert [call[4] for call in workflow_value_detector.calls] == [2.5, 3.5]
    assert [round(call[5], 2) for call in migration_value_detector.calls] == [0.61, 0.61]
    assert [round(call[7], 2) for call in migration_value_detector.calls] == [round(result[0], 2) for result in migration_margin_remover.results]
    assert [round(call[5], 2) for call in workflow_value_detector.calls] == [0.61, 0.61]
    assert [round(call[7], 2) for call in workflow_value_detector.calls] == [round(result[0], 2) for result in workflow_margin_remover.results]

    snapshot_path = Path(__file__).parent / "fixtures" / "prediction_trace_snapshot.json"
    expected = json.loads(snapshot_path.read_text())
    actual = {
        "migrated": _serialize_trace(
            match,
            odds_fixture,
            [{"league_external_id": league_external_id, "season": 2025}],
            migration_margin_remover,
            migration_engine,
            migration_value_detector,
            result,
        ),
        "legacy": _serialize_trace(
            match,
            odds_fixture,
            [{"match_id": str(match_id), "home_team": "A", "away_team": "B", "competition": "La Liga"}],
            workflow_margin_remover,
            workflow_engine,
            workflow_value_detector,
            summary,
        ),
    }
    assert _normalize_trace(actual) == _normalize_trace(expected)
