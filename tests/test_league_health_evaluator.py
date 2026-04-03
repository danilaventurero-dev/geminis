"""
Property-based and unit tests for LeagueHealthEvaluator domain service.

Tests cover:
- Property 1: Valid transitions only
- Property 2: Threshold-driven transitions correct
- Property 3: Minimum sample guard
- Property 4: Pick routing by state
- Property 7: DISABLED is absorbing
- Unit tests for boundary cases
"""

from hypothesis import given, settings, assume, strategies as st

from src.domain.models.league_lifecycle import HealthMetrics, LeagueState
from src.domain.services.league_health_evaluator import (
    VALID_TRANSITIONS,
    MIN_SAMPLE,
    determine_state,
    should_skip_evaluation,
    build_reason,
    route_pick,
)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

league_state_strategy = st.sampled_from(list(LeagueState))

non_disabled_state_strategy = st.sampled_from(
    [LeagueState.ACTIVE, LeagueState.WATCHLIST, LeagueState.SANDBOX]
)

# Metrics strategy that generates realistic HealthMetrics
health_metrics_strategy = st.builds(
    HealthMetrics,
    resolved_picks=st.integers(min_value=0, max_value=500),
    total_matches=st.integers(min_value=0, max_value=500),
    roi=st.one_of(
        st.none(),
        st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    brier_score=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    hit_rate=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    odds_coverage=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    days_inactive=st.integers(min_value=0, max_value=365),
    data_integrity_score=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
)

days_in_state_strategy = st.integers(min_value=0, max_value=365)


# ---------------------------------------------------------------------------
# Property 1: Valid Transitions Only
# ---------------------------------------------------------------------------


@settings(max_examples=200)
@given(
    current=league_state_strategy,
    metrics=health_metrics_strategy,
    days_in_state=days_in_state_strategy,
)
def test_property1_valid_transitions_only(current, metrics, days_in_state):
    """
    # Feature: league-lifecycle, Property 1: Valid Transitions Only

    For any current LeagueState and any HealthMetrics, determine_state
    SHALL only return a state that is a valid transition from the current
    state or the same state.

    **Validates: Requirements 1.3**
    """
    result = determine_state(current, metrics, days_in_state)

    valid_targets = VALID_TRANSITIONS[current] | {current}
    assert result in valid_targets, (
        f"Invalid transition: {current.value} → {result.value}. "
        f"Valid targets: {[s.value for s in valid_targets]}"
    )


# ---------------------------------------------------------------------------
# Property 2: Threshold-Driven Transitions Are Correct
# ---------------------------------------------------------------------------

# Strategy for metrics that should NOT trigger any degradation from ACTIVE
safe_active_metrics_strategy = st.builds(
    HealthMetrics,
    resolved_picks=st.integers(min_value=30, max_value=500),
    total_matches=st.integers(min_value=20, max_value=500),
    roi=st.floats(min_value=-0.14, max_value=1.0, allow_nan=False, allow_infinity=False),
    brier_score=st.floats(min_value=0.0, max_value=0.27, allow_nan=False, allow_infinity=False),
    hit_rate=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    odds_coverage=st.floats(min_value=0.30, max_value=1.0, allow_nan=False, allow_infinity=False),
    days_inactive=st.integers(min_value=0, max_value=59),
    data_integrity_score=st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False),
)


@settings(max_examples=200)
@given(metrics=safe_active_metrics_strategy, days_in_state=days_in_state_strategy)
def test_property2_active_stays_active_when_metrics_safe(metrics, days_in_state):
    """
    # Feature: league-lifecycle, Property 2: Threshold-Driven Transitions Are Correct

    When ACTIVE and all metrics are within safe thresholds (ROI >= -0.15,
    brier <= 0.28, odds_coverage >= 0.30, no critical failures),
    determine_state SHALL return ACTIVE.

    **Validates: Requirements 2.3, 2.4, 2.5, 2.6, 2.7**
    """
    # Ensure no disabled triggers
    assume(metrics.odds_coverage >= 0.05)
    assume(metrics.data_integrity_score >= 0.5)
    assume(metrics.days_inactive < 60)

    result = determine_state(LeagueState.ACTIVE, metrics, days_in_state)
    assert result == LeagueState.ACTIVE, (
        f"Expected ACTIVE but got {result.value} with safe metrics: "
        f"roi={metrics.roi}, brier={metrics.brier_score}, "
        f"odds_coverage={metrics.odds_coverage}"
    )


# Strategy for metrics that trigger ACTIVE → WATCHLIST via ROI
bad_roi_active_strategy = st.builds(
    HealthMetrics,
    resolved_picks=st.integers(min_value=30, max_value=500),
    total_matches=st.integers(min_value=30, max_value=500),
    roi=st.floats(min_value=-1.0, max_value=-0.1501, allow_nan=False, allow_infinity=False),
    brier_score=st.floats(min_value=0.0, max_value=0.27, allow_nan=False, allow_infinity=False),
    hit_rate=st.none(),
    odds_coverage=st.floats(min_value=0.30, max_value=1.0, allow_nan=False, allow_infinity=False),
    days_inactive=st.integers(min_value=0, max_value=59),
    data_integrity_score=st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False),
)


@settings(max_examples=200)
@given(metrics=bad_roi_active_strategy, days_in_state=days_in_state_strategy)
def test_property2_active_to_watchlist_on_bad_roi(metrics, days_in_state):
    """
    # Feature: league-lifecycle, Property 2: Threshold-Driven Transitions Are Correct

    When ACTIVE with ROI < -15% and resolved_picks >= 30 (and no disabled
    triggers), determine_state SHALL return WATCHLIST.

    **Validates: Requirements 2.3**
    """
    result = determine_state(LeagueState.ACTIVE, metrics, days_in_state)
    assert result == LeagueState.WATCHLIST, (
        f"Expected WATCHLIST but got {result.value} with roi={metrics.roi}"
    )


# Strategy for WATCHLIST → ACTIVE promotion
promotion_watchlist_strategy = st.builds(
    HealthMetrics,
    resolved_picks=st.integers(min_value=30, max_value=500),
    total_matches=st.integers(min_value=30, max_value=500),
    roi=st.floats(min_value=-0.05, max_value=1.0, allow_nan=False, allow_infinity=False),
    brier_score=st.floats(min_value=0.0, max_value=0.26, allow_nan=False, allow_infinity=False),
    hit_rate=st.none(),
    odds_coverage=st.floats(min_value=0.30, max_value=1.0, allow_nan=False, allow_infinity=False),
    days_inactive=st.integers(min_value=0, max_value=59),
    data_integrity_score=st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False),
)


@settings(max_examples=200)
@given(metrics=promotion_watchlist_strategy)
def test_property2_watchlist_to_active_promotion(metrics):
    """
    # Feature: league-lifecycle, Property 2: Threshold-Driven Transitions Are Correct

    When WATCHLIST with ROI >= -5%, brier <= 0.26, odds_coverage >= 30%,
    resolved_picks >= 30, and days_in_current >= 14, determine_state
    SHALL return ACTIVE.

    **Validates: Requirements 2.4**
    """
    result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=14)
    assert result == LeagueState.ACTIVE, (
        f"Expected ACTIVE but got {result.value} with "
        f"roi={metrics.roi}, brier={metrics.brier_score}, "
        f"odds_coverage={metrics.odds_coverage}"
    )


# Strategy for SANDBOX → WATCHLIST promotion
promotion_sandbox_strategy = st.builds(
    HealthMetrics,
    resolved_picks=st.integers(min_value=30, max_value=500),
    total_matches=st.integers(min_value=30, max_value=500),
    roi=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    brier_score=st.floats(min_value=0.0, max_value=0.25, allow_nan=False, allow_infinity=False),
    hit_rate=st.none(),
    odds_coverage=st.floats(min_value=0.25, max_value=1.0, allow_nan=False, allow_infinity=False),
    days_inactive=st.integers(min_value=0, max_value=59),
    data_integrity_score=st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False),
)


@settings(max_examples=200)
@given(metrics=promotion_sandbox_strategy)
def test_property2_sandbox_to_watchlist_promotion(metrics):
    """
    # Feature: league-lifecycle, Property 2: Threshold-Driven Transitions Are Correct

    When SANDBOX with ROI >= 0%, brier <= 0.25, odds_coverage >= 25%,
    and resolved_picks >= 30, determine_state SHALL return WATCHLIST.

    **Validates: Requirements 2.6**
    """
    result = determine_state(LeagueState.SANDBOX, metrics, days_in_current_state=0)
    assert result == LeagueState.WATCHLIST, (
        f"Expected WATCHLIST but got {result.value} with "
        f"roi={metrics.roi}, brier={metrics.brier_score}, "
        f"odds_coverage={metrics.odds_coverage}"
    )


# ---------------------------------------------------------------------------
# Property 3: Minimum Sample Guard
# ---------------------------------------------------------------------------

# Strategy for metrics with resolved_picks < 30 but extreme values
low_sample_metrics_strategy = st.builds(
    HealthMetrics,
    resolved_picks=st.integers(min_value=0, max_value=29),
    total_matches=st.integers(min_value=0, max_value=19),  # below disabled thresholds
    roi=st.one_of(
        st.none(),
        st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    brier_score=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    hit_rate=st.none(),
    odds_coverage=st.one_of(
        st.none(),
        st.floats(min_value=0.05, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
    days_inactive=st.integers(min_value=0, max_value=59),
    data_integrity_score=st.one_of(
        st.none(),
        st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False),
    ),
)


@settings(max_examples=200)
@given(
    current=non_disabled_state_strategy,
    metrics=low_sample_metrics_strategy,
    days_in_state=days_in_state_strategy,
)
def test_property3_minimum_sample_guard(current, metrics, days_in_state):
    """
    # Feature: league-lifecycle, Property 3: Minimum Sample Guard

    For any HealthMetrics where resolved_picks < 30 (and no critical
    disabled triggers), determine_state SHALL return the current state
    unchanged.

    **Validates: Requirements 2.2**
    """
    result = determine_state(current, metrics, days_in_state)
    assert result == current, (
        f"Expected no change ({current.value}) but got {result.value} "
        f"with only {metrics.resolved_picks} resolved picks"
    )


@settings(max_examples=200)
@given(metrics=low_sample_metrics_strategy)
def test_property3_should_skip_evaluation(metrics):
    """
    # Feature: league-lifecycle, Property 3: Minimum Sample Guard

    should_skip_evaluation SHALL return True when resolved_picks < 30.

    **Validates: Requirements 2.2**
    """
    assert should_skip_evaluation(metrics) is True, (
        f"should_skip_evaluation should be True for {metrics.resolved_picks} picks"
    )


# ---------------------------------------------------------------------------
# Property 4: Pick Routing by State
# ---------------------------------------------------------------------------


@settings(max_examples=50)
@given(state=league_state_strategy)
def test_property4_pick_routing_by_state(state):
    """
    # Feature: league-lifecycle, Property 4: Pick Routing by State

    route_pick SHALL return "value_picks" for ACTIVE and WATCHLIST,
    "sandbox_picks" for SANDBOX, and None for DISABLED.

    **Validates: Requirements 4.1, 4.2, 4.3, 4.4**
    """
    result = route_pick(state)

    if state in (LeagueState.ACTIVE, LeagueState.WATCHLIST):
        assert result == "value_picks", (
            f"Expected 'value_picks' for {state.value}, got {result}"
        )
    elif state == LeagueState.SANDBOX:
        assert result == "sandbox_picks", (
            f"Expected 'sandbox_picks' for {state.value}, got {result}"
        )
    elif state == LeagueState.DISABLED:
        assert result is None, (
            f"Expected None for {state.value}, got {result}"
        )


# ---------------------------------------------------------------------------
# Property 7: DISABLED Is Absorbing
# ---------------------------------------------------------------------------


@settings(max_examples=200)
@given(metrics=health_metrics_strategy, days_in_state=days_in_state_strategy)
def test_property7_disabled_is_absorbing(metrics, days_in_state):
    """
    # Feature: league-lifecycle, Property 7: DISABLED Is Absorbing

    For any HealthMetrics, determine_state with current=DISABLED SHALL
    always return DISABLED. Only manual reactivation can move out.

    **Validates: Requirements 1.3, 3.1**
    """
    result = determine_state(LeagueState.DISABLED, metrics, days_in_state)
    assert result == LeagueState.DISABLED, (
        f"DISABLED should be absorbing but got {result.value}"
    )


# ===========================================================================
# Unit Tests — Boundary Cases
# ===========================================================================

import pytest


def _make_metrics(**overrides) -> HealthMetrics:
    """Helper to build HealthMetrics with sensible defaults and overrides."""
    defaults = dict(
        resolved_picks=50,
        total_matches=50,
        roi=0.0,
        brier_score=0.22,
        hit_rate=0.50,
        odds_coverage=0.50,
        days_inactive=0,
        data_integrity_score=0.90,
    )
    defaults.update(overrides)
    return HealthMetrics(**defaults)


class TestBoundaryActiveToWatchlist:
    """Boundary tests for ACTIVE → WATCHLIST transition."""

    def test_roi_exactly_minus_15_percent_stays_active(self):
        """ROI exactly -0.15 is NOT < -0.15, so should stay ACTIVE."""
        metrics = _make_metrics(roi=-0.15)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.ACTIVE

    def test_roi_just_below_minus_15_percent_degrades(self):
        """ROI = -0.1501 IS < -0.15, so should degrade to WATCHLIST."""
        metrics = _make_metrics(roi=-0.1501)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST

    def test_brier_exactly_028_stays_active(self):
        """Brier exactly 0.28 is NOT > 0.28, so should stay ACTIVE."""
        metrics = _make_metrics(brier_score=0.28)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.ACTIVE

    def test_brier_just_above_028_degrades(self):
        """Brier = 0.2801 IS > 0.28, so should degrade to WATCHLIST."""
        metrics = _make_metrics(brier_score=0.2801)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST

    def test_odds_coverage_exactly_30_percent_stays_active(self):
        """Odds coverage exactly 0.30 is NOT < 0.30, so should stay ACTIVE."""
        metrics = _make_metrics(odds_coverage=0.30, total_matches=20)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.ACTIVE

    def test_odds_coverage_just_below_30_percent_degrades(self):
        """Odds coverage = 0.2999 IS < 0.30, so should degrade to WATCHLIST."""
        metrics = _make_metrics(odds_coverage=0.2999, total_matches=20)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST

    def test_low_odds_coverage_but_insufficient_matches(self):
        """Odds coverage < 30% but total_matches < 20 → stays ACTIVE."""
        metrics = _make_metrics(odds_coverage=0.10, total_matches=19)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.ACTIVE


class TestBoundaryWatchlistPromotion:
    """Boundary tests for WATCHLIST → ACTIVE promotion."""

    def test_promotion_at_exactly_14_days(self):
        """At exactly 14 days in WATCHLIST, promotion should be allowed."""
        metrics = _make_metrics(roi=-0.05, brier_score=0.26, odds_coverage=0.30)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=14)
        assert result == LeagueState.ACTIVE

    def test_no_promotion_at_13_days(self):
        """At 13 days in WATCHLIST, promotion should NOT happen."""
        metrics = _make_metrics(roi=-0.05, brier_score=0.26, odds_coverage=0.30)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=13)
        assert result == LeagueState.WATCHLIST

    def test_roi_exactly_minus_5_percent_allows_promotion(self):
        """ROI exactly -0.05 meets >= -0.05, so promotion allowed."""
        metrics = _make_metrics(roi=-0.05, brier_score=0.26, odds_coverage=0.30)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=14)
        assert result == LeagueState.ACTIVE

    def test_brier_exactly_026_allows_promotion(self):
        """Brier exactly 0.26 meets <= 0.26, so promotion allowed."""
        metrics = _make_metrics(roi=0.0, brier_score=0.26, odds_coverage=0.30)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=14)
        assert result == LeagueState.ACTIVE


class TestBoundaryWatchlistToSandbox:
    """Boundary tests for WATCHLIST → SANDBOX degradation."""

    def test_roi_exactly_minus_25_stays_watchlist(self):
        """ROI exactly -0.25 is NOT < -0.25, so stays WATCHLIST."""
        metrics = _make_metrics(roi=-0.25, resolved_picks=50)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST

    def test_roi_just_below_minus_25_degrades(self):
        """ROI = -0.2501 IS < -0.25, so degrades to SANDBOX."""
        metrics = _make_metrics(roi=-0.2501, resolved_picks=50)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=0)
        assert result == LeagueState.SANDBOX

    def test_needs_50_picks_for_sandbox_degradation(self):
        """ROI < -25% but only 49 picks → stays WATCHLIST."""
        metrics = _make_metrics(roi=-0.30, resolved_picks=49)
        result = determine_state(LeagueState.WATCHLIST, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST


class TestBoundarySandboxPromotion:
    """Boundary tests for SANDBOX → WATCHLIST promotion."""

    def test_roi_exactly_zero_allows_promotion(self):
        """ROI exactly 0.0 meets >= 0.0, so promotion allowed."""
        metrics = _make_metrics(roi=0.0, brier_score=0.25, odds_coverage=0.25)
        result = determine_state(LeagueState.SANDBOX, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST

    def test_roi_slightly_negative_blocks_promotion(self):
        """ROI = -0.001 does NOT meet >= 0.0, so stays SANDBOX."""
        metrics = _make_metrics(roi=-0.001, brier_score=0.25, odds_coverage=0.25)
        result = determine_state(LeagueState.SANDBOX, metrics, days_in_current_state=0)
        assert result == LeagueState.SANDBOX


class TestBoundaryDisabled:
    """Boundary tests for any → DISABLED transitions."""

    def test_odds_coverage_exactly_5_percent_no_disable(self):
        """Odds coverage exactly 0.05 is NOT < 0.05, so no DISABLED."""
        metrics = _make_metrics(odds_coverage=0.05, total_matches=30)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result != LeagueState.DISABLED

    def test_odds_coverage_just_below_5_percent_disables(self):
        """Odds coverage = 0.0499 IS < 0.05, so DISABLED."""
        metrics = _make_metrics(odds_coverage=0.0499, total_matches=30)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.DISABLED

    def test_days_inactive_exactly_60_disables(self):
        """days_inactive = 60 meets >= 60, so DISABLED."""
        metrics = _make_metrics(days_inactive=60)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.DISABLED

    def test_days_inactive_59_no_disable(self):
        """days_inactive = 59 does NOT meet >= 60, so no DISABLED."""
        metrics = _make_metrics(days_inactive=59)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result != LeagueState.DISABLED

    def test_data_integrity_exactly_05_no_disable(self):
        """data_integrity = 0.5 is NOT < 0.5, so no DISABLED."""
        metrics = _make_metrics(data_integrity_score=0.5)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result != LeagueState.DISABLED

    def test_data_integrity_below_05_disables(self):
        """data_integrity = 0.49 IS < 0.5, so DISABLED."""
        metrics = _make_metrics(data_integrity_score=0.49)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.DISABLED


class TestMinSampleEdge:
    """Edge cases for the 30-pick minimum sample threshold."""

    def test_exactly_30_picks_evaluates(self):
        """With exactly 30 resolved picks, evaluation should proceed."""
        metrics = _make_metrics(resolved_picks=30, roi=-0.20)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.WATCHLIST

    def test_29_picks_skips(self):
        """With 29 resolved picks, evaluation should be skipped."""
        metrics = _make_metrics(resolved_picks=29, roi=-0.50)
        result = determine_state(LeagueState.ACTIVE, metrics, days_in_current_state=0)
        assert result == LeagueState.ACTIVE

    def test_should_skip_at_29(self):
        metrics = _make_metrics(resolved_picks=29)
        assert should_skip_evaluation(metrics) is True

    def test_should_not_skip_at_30(self):
        metrics = _make_metrics(resolved_picks=30)
        assert should_skip_evaluation(metrics) is False


class TestBuildReason:
    """Tests for build_reason producing non-empty, descriptive strings."""

    def test_no_change_reason(self):
        metrics = _make_metrics()
        reason = build_reason(LeagueState.ACTIVE, LeagueState.ACTIVE, metrics)
        assert "No change" in reason
        assert "active" in reason

    def test_active_to_watchlist_reason_includes_roi(self):
        metrics = _make_metrics(roi=-0.20)
        reason = build_reason(LeagueState.ACTIVE, LeagueState.WATCHLIST, metrics)
        assert "active" in reason and "watchlist" in reason
        assert "ROI" in reason
        assert len(reason) > 0

    def test_watchlist_to_active_reason(self):
        metrics = _make_metrics(roi=0.05, brier_score=0.22, odds_coverage=0.50)
        reason = build_reason(LeagueState.WATCHLIST, LeagueState.ACTIVE, metrics)
        assert "watchlist" in reason and "active" in reason
        assert "recovered" in reason

    def test_disabled_reason_includes_trigger(self):
        metrics = _make_metrics(days_inactive=90)
        reason = build_reason(LeagueState.ACTIVE, LeagueState.DISABLED, metrics)
        assert "disabled" in reason
        assert "days_inactive" in reason

    def test_sandbox_to_watchlist_reason(self):
        metrics = _make_metrics(roi=0.05, brier_score=0.20, odds_coverage=0.30)
        reason = build_reason(LeagueState.SANDBOX, LeagueState.WATCHLIST, metrics)
        assert "sandbox" in reason and "watchlist" in reason
        assert "improved" in reason

    def test_watchlist_to_sandbox_reason(self):
        metrics = _make_metrics(roi=-0.30)
        reason = build_reason(LeagueState.WATCHLIST, LeagueState.SANDBOX, metrics)
        assert "watchlist" in reason and "sandbox" in reason
        assert "ROI" in reason


class TestRoutePickUnit:
    """Unit tests for route_pick function."""

    def test_active_routes_to_value_picks(self):
        assert route_pick(LeagueState.ACTIVE) == "value_picks"

    def test_watchlist_routes_to_value_picks(self):
        assert route_pick(LeagueState.WATCHLIST) == "value_picks"

    def test_sandbox_routes_to_sandbox_picks(self):
        assert route_pick(LeagueState.SANDBOX) == "sandbox_picks"

    def test_disabled_routes_to_none(self):
        assert route_pick(LeagueState.DISABLED) is None
