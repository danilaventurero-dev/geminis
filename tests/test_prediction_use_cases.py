import pytest
from dataclasses import dataclass
from datetime import datetime, date
from uuid import uuid4

from src.application.prediction.use_cases import (
    PredictMatchesUseCase,
    PredictableMatch,
)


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


class FakeRepo:
    def __init__(self, matches):
        self.matches = matches

    async def get_matches_for_date(self, target_date):
        return self.matches

    async def get_match_by_id(self, match_id):
        for match in self.matches:
            if match.match_id == match_id:
                return match
        return None


class FakeOddsProvider:
    def __init__(self, payload_by_league, payload_by_fixture=None):
        self.payload_by_league = payload_by_league
        self.payload_by_fixture = payload_by_fixture or {}
        self.calls = []
        self.fixture_calls = []

    async def fetch_odds_for_league(self, league_external_id, season):
        self.calls.append((league_external_id, season))
        return self.payload_by_league.get(league_external_id, {})

    async def fetch_odds_for_fixtures(self, fixture_ids):
        self.fixture_calls.append(list(fixture_ids))
        return {fixture_id: self.payload_by_fixture.get(fixture_id) for fixture_id in fixture_ids if fixture_id in self.payload_by_fixture}


class FakePredictionEngine:
    async def generate_prediction(self, *args, **kwargs):
        return type("Prediction", (), {
            "model_prob_over": 0.61,
            "model_prob_under": 0.39,
            "expected_home_goals": 1.4,
            "expected_away_goals": 1.1,
        })()


class FailingPredictionEngine:
    async def generate_prediction(self, *args, **kwargs):
        raise RuntimeError("xG failed")


class FakeValueDetector:
    async def detect_value(self, *args, **kwargs):
        return type("ValueBet", (), {"bet_type": "over", "edge": 0.08, "stake": 2})()


class FakeMarginRemover:
    def remove_margin(self, over_odds, under_odds):
        return 0.55, 0.45


@pytest.mark.asyncio
async def test_execute_for_date_batches_odds_by_league():
    league_a = uuid4()
    league_b = uuid4()
    match1 = PredictableMatch(uuid4(), 101, league_a, 140, "La Liga", "Spain", 2025, "A", "B", datetime(2026, 4, 10, 15, 0), "NS", None, None)
    match2 = PredictableMatch(uuid4(), 102, league_a, 140, "La Liga", "Spain", 2025, "C", "D", datetime(2026, 4, 10, 17, 0), "NS", None, None)
    match3 = PredictableMatch(uuid4(), 201, league_b, 71, "Bundesliga", "Germany", 2025, "E", "F", datetime(2026, 4, 10, 19, 0), "NS", None, None)

    repo = FakeRepo([match1, match2, match3])
    odds_provider = FakeOddsProvider({
        140: {101: _odds_fixture(), 102: _odds_fixture()},
        71: {201: _odds_fixture()},
    })

    use_case = PredictMatchesUseCase(
        repository=repo,
        odds_provider=odds_provider,
        prediction_engine=FakePredictionEngine(),
        value_detector=FakeValueDetector(),
        margin_remover=FakeMarginRemover(),
    )

    result = await use_case.execute_for_date(date(2026, 4, 10))

    assert result.total_matches == 3
    assert result.matches_processed == 3
    assert result.predictions_generated == 6
    assert result.value_bets_identified == 6
    assert odds_provider.calls == [(140, 2025), (71, 2025)]
    assert len(result.matches) == 3
    assert all(m.lines for m in result.matches)


@pytest.mark.asyncio
async def test_execute_for_match_uses_single_match():
    league_a = uuid4()
    match1 = PredictableMatch(uuid4(), 101, league_a, 140, "La Liga", "Spain", 2025, "A", "B", datetime(2026, 4, 10, 15, 0), "NS", None, None)

    repo = FakeRepo([match1])
    odds_provider = FakeOddsProvider({140: {101: _odds_fixture()}})
    use_case = PredictMatchesUseCase(
        repository=repo,
        odds_provider=odds_provider,
        prediction_engine=FakePredictionEngine(),
        value_detector=FakeValueDetector(),
        margin_remover=FakeMarginRemover(),
    )

    result = await use_case.execute_for_match(match1.match_id)

    assert result.total_matches == 1
    assert result.matches_processed == 1
    assert odds_provider.calls == [(140, 2025)]


@pytest.mark.asyncio
async def test_execute_for_date_collects_prediction_errors_without_failing():
    league_a = uuid4()
    match1 = PredictableMatch(uuid4(), 101, league_a, 140, "La Liga", "Spain", 2025, "A", "B", datetime(2026, 4, 10, 15, 0), "NS", None, None)

    repo = FakeRepo([match1])
    odds_provider = FakeOddsProvider({140: {101: _odds_fixture()}})

    use_case = PredictMatchesUseCase(
        repository=repo,
        odds_provider=odds_provider,
        prediction_engine=FailingPredictionEngine(),
        value_detector=FakeValueDetector(),
        margin_remover=FakeMarginRemover(),
    )

    result = await use_case.execute_for_date(date(2026, 4, 10))

    assert result.matches_processed == 1
    assert result.predictions_generated == 0
    assert len(result.errors) == 2  # one per goal line in fixture


@pytest.mark.asyncio
async def test_execute_for_date_falls_back_to_fixture_odds_when_league_cache_misses():
    league_a = uuid4()
    match1 = PredictableMatch(uuid4(), 1387956, league_a, 61, "Ligue 1", "France", 2025, "Paris FC", "Monaco", datetime(2026, 4, 10, 21, 0), "NS", None, None)

    repo = FakeRepo([match1])
    odds_provider = FakeOddsProvider(
        payload_by_league={61: {1387929: _odds_fixture()}},
        payload_by_fixture={1387956: _odds_fixture()},
    )

    use_case = PredictMatchesUseCase(
        repository=repo,
        odds_provider=odds_provider,
        prediction_engine=FakePredictionEngine(),
        value_detector=FakeValueDetector(),
        margin_remover=FakeMarginRemover(),
    )

    result = await use_case.execute_for_date(date(2026, 4, 10))

    assert result.matches_processed == 1
    assert result.predictions_generated == 2
    assert result.value_bets_identified == 2
    assert odds_provider.calls == [(61, 2025)]
    assert odds_provider.fixture_calls == [[1387956]]
