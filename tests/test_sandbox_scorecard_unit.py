"""
Unit tests for SandboxScorecardService.

Verifies specific examples and edge cases for Brier Score,
ROI, hit rate, and scorecard calculations.

Requirements: 3.1, 3.2, 3.3, 3.4
"""

from datetime import datetime
from uuid import uuid4

import pytest

from src.domain.models.sandbox_models import SandboxPickData, ScorecardMetrics
from src.domain.services.sandbox_scorecard_service import SandboxScorecardService


# --- Helpers ---


def _make_pick(
    result: str | None = None,
    model_probability: float = 0.6,
    market_odds: float | None = 1.90,
    match_date: datetime | None = None,
) -> SandboxPickData:
    """Build a SandboxPickData with sensible defaults."""
    return SandboxPickData(
        match_id=uuid4(),
        league_id=uuid4(),
        home_team="Home FC",
        away_team="Away FC",
        match_date=match_date or datetime(2024, 6, 1, 20, 0),
        goal_line=2.5,
        bet_type="over",
        model_probability=model_probability,
        market_odds=market_odds,
        result=result,
        pipeline_version="D",
    )


# --- Brier Score ---


def test_brier_score_perfect_predictions():
    """
    Brier Score = 0 when every prediction matches the outcome exactly.

    probability=1.0 with outcome=1, and probability=0.0 with outcome=0
    both yield (p - o)^2 = 0.

    Requirements: 3.2, 3.3
    """
    predictions = [
        (1.0, 1),  # confident win, actually won
        (0.0, 0),  # confident loss, actually lost
        (1.0, 1),
        (0.0, 0),
    ]

    score = SandboxScorecardService.calculate_brier_score(predictions)

    assert score == 0.0


def test_brier_score_worst_predictions():
    """
    Brier Score = 1 when every prediction is maximally wrong.

    probability=1.0 with outcome=0, and probability=0.0 with outcome=1
    both yield (p - o)^2 = 1.

    Requirements: 3.2, 3.3
    """
    predictions = [
        (1.0, 0),  # confident win, actually lost
        (0.0, 1),  # confident loss, actually won
        (1.0, 0),
        (0.0, 1),
    ]

    score = SandboxScorecardService.calculate_brier_score(predictions)

    assert score == 1.0


# --- Scorecard with no picks ---


def test_scorecard_with_no_picks():
    """
    Scorecard with an empty pick list should return zero counts
    and None for metrics that require resolved picks, without errors.

    Requirements: 3.1, 3.4
    """
    scorecard = SandboxScorecardService.calculate_scorecard(
        picks=[],
        total_matches=0,
        matches_with_odds=0,
    )

    assert scorecard.total_picks == 0
    assert scorecard.resolved_picks == 0
    assert scorecard.won == 0
    assert scorecard.lost == 0
    assert scorecard.hit_rate is None
    assert scorecard.roi is None
    assert scorecard.brier_score is None
    assert scorecard.odds_coverage is None
    assert scorecard.days_inactive == 0
    assert scorecard.sample_warning is True  # 0 < 15


# --- Scorecard with all pending ---


def test_scorecard_with_all_pending():
    """
    When all picks are pending (result=None), hit_rate and ROI
    must be None because there are no resolved picks to compute from.

    Requirements: 3.1, 3.3, 3.4
    """
    picks = [_make_pick(result=None) for _ in range(5)]

    scorecard = SandboxScorecardService.calculate_scorecard(
        picks=picks,
        total_matches=10,
        matches_with_odds=8,
    )

    assert scorecard.total_picks == 5
    assert scorecard.resolved_picks == 0
    assert scorecard.won == 0
    assert scorecard.lost == 0
    assert scorecard.hit_rate is None
    assert scorecard.roi is None
    assert scorecard.brier_score is None
    assert scorecard.sample_warning is True  # 0 < 15
