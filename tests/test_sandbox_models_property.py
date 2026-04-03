"""
Property-based tests for sandbox domain models.

Verifies completeness of required fields across all domain objects
used in the league expansion strategy feature.
"""

from datetime import datetime
from uuid import uuid4

from hypothesis import given, settings, strategies as st

from src.domain.models.sandbox_models import (
    LeagueCandidate,
    SandboxPickData,
    ScorecardMetrics,
)


# --- Strategies ---

league_candidate_strategy = st.builds(
    LeagueCandidate,
    external_id=st.integers(min_value=1, max_value=999999),
    name=st.text(min_size=1, max_size=100),
    country=st.text(min_size=1, max_size=60),
    league_type=st.sampled_from(["League", "Cup"]),
    season=st.integers(min_value=2020, max_value=2030),
    total_fixtures=st.integers(min_value=0, max_value=500),
    finished_fixtures=st.integers(min_value=0, max_value=500),
)

sandbox_pick_strategy = st.builds(
    SandboxPickData,
    match_id=st.uuids(),
    league_id=st.uuids(),
    home_team=st.text(min_size=1, max_size=100),
    away_team=st.text(min_size=1, max_size=100),
    match_date=st.datetimes(
        min_value=datetime(2020, 1, 1), max_value=datetime(2030, 12, 31)
    ),
    goal_line=st.sampled_from([0.5, 1.5, 2.5, 3.5, 4.5]),
    bet_type=st.sampled_from(["over", "under"]),
    model_probability=st.floats(
        min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
    ),
    market_odds=st.floats(
        min_value=1.01, max_value=50.0, allow_nan=False, allow_infinity=False
    )
    | st.none(),
    edge=st.floats(
        min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False
    )
    | st.none(),
    actual_goals=st.integers(min_value=0, max_value=15) | st.none(),
    result=st.sampled_from(["won", "lost", None]),
    pipeline_version=st.just("D"),
)

scorecard_metrics_strategy = st.builds(
    ScorecardMetrics,
    league_name=st.text(min_size=1, max_size=100),
    league_external_id=st.integers(min_value=1, max_value=999999),
    total_picks=st.integers(min_value=0, max_value=1000),
    resolved_picks=st.integers(min_value=0, max_value=1000),
    won=st.integers(min_value=0, max_value=500),
    lost=st.integers(min_value=0, max_value=500),
    hit_rate=st.floats(
        min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
    )
    | st.none(),
    roi=st.floats(
        min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False
    )
    | st.none(),
    brier_score=st.floats(
        min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
    )
    | st.none(),
    odds_coverage=st.floats(
        min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
    )
    | st.none(),
    days_inactive=st.integers(min_value=0, max_value=365),
    sample_warning=st.booleans(),
    generated_at=st.datetimes(
        min_value=datetime(2020, 1, 1), max_value=datetime(2030, 12, 31)
    ),
    pipeline_version=st.text(min_size=1, max_size=10),
)


# --- Property 6 Tests ---


@settings(max_examples=100)
@given(candidate=league_candidate_strategy)
def test_league_candidate_required_fields_are_non_null(candidate):
    """
    # Feature: league-expansion-strategy, Property 6: Completitud de campos en objetos de dominio

    For any LeagueCandidate generated, fields external_id, name, country,
    league_type, season, total_fixtures, finished_fixtures must be non-null.

    **Validates: Requirements 1.2, 2.5, 3.1, 3.6**
    """
    assert candidate.external_id is not None
    assert candidate.name is not None
    assert candidate.country is not None
    assert candidate.league_type is not None
    assert candidate.season is not None
    assert candidate.total_fixtures is not None
    assert candidate.finished_fixtures is not None


@settings(max_examples=100)
@given(pick=sandbox_pick_strategy)
def test_sandbox_pick_required_fields_are_non_null(pick):
    """
    # Feature: league-expansion-strategy, Property 6: Completitud de campos en objetos de dominio

    For any SandboxPickData generated, fields match_id, league_id, match_date,
    goal_line, bet_type, model_probability, pipeline_version must be non-null.

    **Validates: Requirements 1.2, 2.5, 3.1, 3.6**
    """
    assert pick.match_id is not None
    assert pick.league_id is not None
    assert pick.match_date is not None
    assert pick.goal_line is not None
    assert pick.bet_type is not None
    assert pick.model_probability is not None
    assert pick.pipeline_version is not None


@settings(max_examples=100)
@given(scorecard=scorecard_metrics_strategy)
def test_scorecard_metrics_required_fields_are_non_null(scorecard):
    """
    # Feature: league-expansion-strategy, Property 6: Completitud de campos en objetos de dominio

    For any ScorecardMetrics generated, fields generated_at and
    pipeline_version must be non-null.

    **Validates: Requirements 1.2, 2.5, 3.1, 3.6**
    """
    assert scorecard.generated_at is not None
    assert scorecard.pipeline_version is not None
