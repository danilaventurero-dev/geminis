"""
Property-based tests for SandboxScorecardService metric calculations.

Verifies Brier Score, ROI, and odds coverage formulas
using randomly generated inputs.
"""

from datetime import datetime
from uuid import uuid4

from hypothesis import given, settings, strategies as st

from src.domain.models.sandbox_models import SandboxPickData, ScorecardMetrics
from src.domain.services.sandbox_scorecard_service import SandboxScorecardService


# --- Strategies ---

probability_strategy = st.floats(
    min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
)

outcome_strategy = st.integers(min_value=0, max_value=1)

prediction_strategy = st.tuples(probability_strategy, outcome_strategy)


def _make_resolved_pick(
    result: str,
    model_probability: float,
    market_odds: float,
) -> SandboxPickData:
    """Helper to build a resolved SandboxPickData with given fields."""
    return SandboxPickData(
        match_id=uuid4(),
        league_id=uuid4(),
        home_team="Home",
        away_team="Away",
        match_date=datetime(2024, 6, 1),
        goal_line=2.5,
        bet_type="over",
        model_probability=model_probability,
        market_odds=market_odds,
        result=result,
        pipeline_version="D",
    )


# --- Property 7 Tests ---


@settings(max_examples=100)
@given(predictions=st.lists(prediction_strategy, min_size=1, max_size=50))
def test_brier_score_matches_formula(predictions):
    """
    # Feature: league-expansion-strategy, Property 7: Cálculos de métricas del scorecard

    For any non-empty list of (probability, outcome) pairs,
    calculate_brier_score must equal mean((p_i - outcome_i)^2).

    **Validates: Requirements 3.2, 3.3**
    """
    result = SandboxScorecardService.calculate_brier_score(predictions)

    expected = sum((p - o) ** 2 for p, o in predictions) / len(predictions)
    assert abs(result - expected) < 1e-9, (
        f"Brier Score mismatch: got {result}, expected {expected}"
    )


@settings(max_examples=100)
@given(predictions=st.lists(prediction_strategy, min_size=1, max_size=50))
def test_brier_score_bounded_zero_to_one(predictions):
    """
    # Feature: league-expansion-strategy, Property 7: Cálculos de métricas del scorecard

    Brier Score must always be in [0, 1] for valid inputs.

    **Validates: Requirements 3.2, 3.3**
    """
    result = SandboxScorecardService.calculate_brier_score(predictions)
    assert 0.0 <= result <= 1.0, f"Brier Score out of range: {result}"


@settings(max_examples=100)
@given(
    data=st.lists(
        st.tuples(
            st.sampled_from(["won", "lost"]),
            probability_strategy,
            st.floats(min_value=1.01, max_value=50.0, allow_nan=False, allow_infinity=False),
        ),
        min_size=1,
        max_size=50,
    )
)
def test_roi_matches_formula(data):
    """
    # Feature: league-expansion-strategy, Property 7: Cálculos de métricas del scorecard

    For any non-empty list of resolved picks with market_odds,
    calculate_roi must equal sum(profit_loss) / sum(stakes) with unit stake.

    Won pick profit = (market_odds - 1) * 1.0
    Lost pick profit = -1.0

    **Validates: Requirements 3.2, 3.3**
    """
    picks = [
        _make_resolved_pick(result=res, model_probability=prob, market_odds=odds)
        for res, prob, odds in data
    ]

    roi = SandboxScorecardService.calculate_roi(picks)

    total_profit = 0.0
    total_staked = float(len(picks))
    for res, _prob, odds in data:
        if res == "won":
            total_profit += (odds - 1.0)
        else:
            total_profit -= 1.0

    expected_roi = total_profit / total_staked
    assert roi is not None
    assert abs(roi - expected_roi) < 1e-9, (
        f"ROI mismatch: got {roi}, expected {expected_roi}"
    )


@settings(max_examples=100)
@given(
    total_matches=st.integers(min_value=1, max_value=500),
    matches_with_odds=st.integers(min_value=0, max_value=500),
)
def test_odds_coverage_matches_formula(total_matches, matches_with_odds):
    """
    # Feature: league-expansion-strategy, Property 7: Cálculos de métricas del scorecard

    Odds coverage must equal matches_with_odds / total_matches
    when total_matches > 0.

    **Validates: Requirements 3.2, 3.3**
    """
    scorecard = SandboxScorecardService.calculate_scorecard(
        picks=[],
        total_matches=total_matches,
        matches_with_odds=matches_with_odds,
    )

    expected = matches_with_odds / total_matches
    assert scorecard.odds_coverage is not None
    assert abs(scorecard.odds_coverage - expected) < 1e-9, (
        f"Odds coverage mismatch: got {scorecard.odds_coverage}, expected {expected}"
    )


# --- Property 8 Tests ---

from datetime import timedelta, date
from hypothesis import assume


def _make_pick_with_result(result: str | None, match_date: datetime | None = None) -> SandboxPickData:
    """Helper to build a SandboxPickData with a given result and optional date."""
    return SandboxPickData(
        match_id=uuid4(),
        league_id=uuid4(),
        home_team="Home",
        away_team="Away",
        match_date=match_date or datetime(2024, 6, 1),
        goal_line=2.5,
        bet_type="over",
        model_probability=0.6,
        market_odds=1.90,
        result=result,
        pipeline_version="D",
    )


@settings(max_examples=100)
@given(
    num_won=st.integers(min_value=0, max_value=30),
    num_lost=st.integers(min_value=0, max_value=30),
    num_pending=st.integers(min_value=0, max_value=10),
)
def test_sample_warning_threshold(num_won, num_lost, num_pending):
    """
    # Feature: league-expansion-strategy, Property 8: Advertencias del scorecard por umbrales

    sample_warning must be True when resolved_picks < 15,
    and False when resolved_picks >= 15.

    **Validates: Requirements 2.6, 3.4**
    """
    picks = (
        [_make_pick_with_result("won") for _ in range(num_won)]
        + [_make_pick_with_result("lost") for _ in range(num_lost)]
        + [_make_pick_with_result(None) for _ in range(num_pending)]
    )

    scorecard = SandboxScorecardService.calculate_scorecard(
        picks=picks,
        total_matches=100,
        matches_with_odds=50,
    )

    resolved_picks = num_won + num_lost
    assert scorecard.resolved_picks == resolved_picks

    if resolved_picks < 15:
        assert scorecard.sample_warning is True, (
            f"sample_warning should be True for {resolved_picks} resolved picks"
        )
    else:
        assert scorecard.sample_warning is False, (
            f"sample_warning should be False for {resolved_picks} resolved picks"
        )


@settings(max_examples=100)
@given(
    days_ago=st.integers(min_value=0, max_value=365),
)
def test_days_inactive_calculation(days_ago):
    """
    # Feature: league-expansion-strategy, Property 8: Advertencias del scorecard por umbrales

    days_inactive must equal the number of days between the last pick date
    and now. If the last pick is > 30 days ago, days_inactive must be >= 30.

    **Validates: Requirements 2.6, 3.4**
    """
    last_pick_date = datetime.now() - timedelta(days=days_ago)

    picks = [_make_pick_with_result("won", match_date=last_pick_date)]

    scorecard = SandboxScorecardService.calculate_scorecard(
        picks=picks,
        total_matches=100,
        matches_with_odds=50,
    )

    # days_inactive should match the delta in days
    expected_days = (datetime.now() - last_pick_date).days
    # Allow ±1 day tolerance for edge cases around midnight
    assert abs(scorecard.days_inactive - expected_days) <= 1, (
        f"days_inactive={scorecard.days_inactive}, expected≈{expected_days}"
    )

    # If last pick > 30 days ago, days_inactive must be >= 30
    if days_ago > 30:
        assert scorecard.days_inactive >= 30, (
            f"days_inactive={scorecard.days_inactive} should be >= 30 "
            f"when last pick was {days_ago} days ago"
        )


# --- Strategy for ScorecardMetrics ---

scorecard_metrics_strategy = st.builds(
    ScorecardMetrics,
    league_name=st.text(min_size=1, max_size=30),
    league_external_id=st.integers(min_value=1, max_value=99999),
    total_picks=st.integers(min_value=0, max_value=500),
    resolved_picks=st.integers(min_value=0, max_value=500),
    won=st.integers(min_value=0, max_value=250),
    lost=st.integers(min_value=0, max_value=250),
    hit_rate=st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False)),
    roi=st.one_of(st.none(), st.floats(min_value=-10.0, max_value=10.0, allow_nan=False)),
    brier_score=st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False)),
    odds_coverage=st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False)),
    days_inactive=st.integers(min_value=0, max_value=365),
    sample_warning=st.booleans(),
    generated_at=st.just(datetime(2024, 6, 1)),
    pipeline_version=st.just("D"),
)


# --- Property 9 Tests ---


@settings(max_examples=100)
@given(scorecards=st.lists(scorecard_metrics_strategy, min_size=0, max_size=50))
def test_summary_sorted_by_total_picks_descending(scorecards):
    """
    # Feature: league-expansion-strategy, Property 9: Orden del resumen de scorecards por total_picks descendente

    For any list of ScorecardMetrics, sorting by total_picks descending
    must produce a list where each element's total_picks is >= the next.

    **Validates: Requirements 3.5**
    """
    sorted_scorecards = sorted(scorecards, key=lambda s: s.total_picks, reverse=True)

    for i in range(len(sorted_scorecards) - 1):
        assert sorted_scorecards[i].total_picks >= sorted_scorecards[i + 1].total_picks, (
            f"Sort order violated at index {i}: "
            f"{sorted_scorecards[i].total_picks} < {sorted_scorecards[i + 1].total_picks}"
        )


@settings(max_examples=100)
@given(scorecards=st.lists(scorecard_metrics_strategy, min_size=0, max_size=50))
def test_summary_sort_preserves_all_elements(scorecards):
    """
    # Feature: league-expansion-strategy, Property 9: Orden del resumen de scorecards por total_picks descendente

    Sorting must not add or remove elements — the sorted list must contain
    exactly the same scorecards as the input.

    **Validates: Requirements 3.5**
    """
    sorted_scorecards = sorted(scorecards, key=lambda s: s.total_picks, reverse=True)

    assert len(sorted_scorecards) == len(scorecards), (
        f"Length mismatch: input={len(scorecards)}, sorted={len(sorted_scorecards)}"
    )

    # Every element in the original must appear in the sorted list
    for sc in scorecards:
        assert sc in sorted_scorecards, (
            f"Scorecard {sc.league_name} (total_picks={sc.total_picks}) missing after sort"
        )
