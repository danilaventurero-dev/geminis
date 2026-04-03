"""
Pure domain service for league health state transitions.

NO IO, NO DB, NO async. Takes metrics in, returns state transitions out.
All transition rules are defined by thresholds from the design-proposal.
"""

from typing import Dict, Optional, Set

from src.domain.models.league_lifecycle import HealthMetrics, LeagueState


MIN_SAMPLE = 30

VALID_TRANSITIONS: Dict[LeagueState, Set[LeagueState]] = {
    LeagueState.ACTIVE: {LeagueState.WATCHLIST, LeagueState.DISABLED},
    LeagueState.WATCHLIST: {
        LeagueState.ACTIVE,
        LeagueState.SANDBOX,
        LeagueState.DISABLED,
    },
    LeagueState.SANDBOX: {LeagueState.WATCHLIST, LeagueState.DISABLED},
    LeagueState.DISABLED: set(),  # absorbing for automated evaluation
}


def _check_disabled(metrics: HealthMetrics) -> bool:
    """Check critical failure conditions that trigger DISABLED from any state."""
    if (
        metrics.odds_coverage is not None
        and metrics.odds_coverage < 0.05
        and metrics.total_matches >= 30
    ):
        return True
    if metrics.days_inactive >= 60:
        return True
    if (
        metrics.data_integrity_score is not None
        and metrics.data_integrity_score < 0.5
    ):
        return True
    return False


def should_skip_evaluation(metrics: HealthMetrics) -> bool:
    """True if resolved_picks < MIN_SAMPLE (30). No evaluation should occur."""
    return metrics.resolved_picks < MIN_SAMPLE


def determine_state(
    current: LeagueState,
    metrics: HealthMetrics,
    days_in_current_state: int,
) -> LeagueState:
    """Apply transition rules based on current state and metrics.

    Returns current state if no transition is needed.
    DISABLED is absorbing — always returns DISABLED for automated evaluation.
    """
    # DISABLED is absorbing for automated evaluation
    if current == LeagueState.DISABLED:
        return LeagueState.DISABLED

    # Critical failure → DISABLED from any state
    if _check_disabled(metrics):
        return LeagueState.DISABLED

    # Minimum sample guard: no transitions if < 30 resolved picks
    if should_skip_evaluation(metrics):
        return current

    if current == LeagueState.ACTIVE:
        return _evaluate_active(metrics)

    if current == LeagueState.WATCHLIST:
        return _evaluate_watchlist(metrics, days_in_current_state)

    if current == LeagueState.SANDBOX:
        return _evaluate_sandbox(metrics)

    return current


def _evaluate_active(metrics: HealthMetrics) -> LeagueState:
    """ACTIVE → WATCHLIST degradation rules."""
    if metrics.roi is not None and metrics.roi < -0.15 and metrics.resolved_picks >= 30:
        return LeagueState.WATCHLIST
    if (
        metrics.brier_score is not None
        and metrics.brier_score > 0.28
        and metrics.resolved_picks >= 30
    ):
        return LeagueState.WATCHLIST
    if (
        metrics.odds_coverage is not None
        and metrics.odds_coverage < 0.30
        and metrics.total_matches >= 20
    ):
        return LeagueState.WATCHLIST
    return LeagueState.ACTIVE


def _evaluate_watchlist(
    metrics: HealthMetrics, days_in_current_state: int
) -> LeagueState:
    """WATCHLIST → ACTIVE (promotion) or WATCHLIST → SANDBOX (degradation)."""
    # Check promotion to ACTIVE first (all conditions must be met)
    if (
        metrics.roi is not None
        and metrics.roi >= -0.05
        and metrics.brier_score is not None
        and metrics.brier_score <= 0.26
        and metrics.odds_coverage is not None
        and metrics.odds_coverage >= 0.30
        and metrics.resolved_picks >= 30
        and days_in_current_state >= 14
    ):
        return LeagueState.ACTIVE

    # Check degradation to SANDBOX (any condition triggers)
    if metrics.roi is not None and metrics.roi < -0.25 and metrics.resolved_picks >= 50:
        return LeagueState.SANDBOX
    if (
        metrics.brier_score is not None
        and metrics.brier_score > 0.32
        and metrics.resolved_picks >= 50
    ):
        return LeagueState.SANDBOX
    if (
        metrics.odds_coverage is not None
        and metrics.odds_coverage < 0.15
        and metrics.total_matches >= 30
    ):
        return LeagueState.SANDBOX

    return LeagueState.WATCHLIST


def _evaluate_sandbox(metrics: HealthMetrics) -> LeagueState:
    """SANDBOX → WATCHLIST promotion rules."""
    if (
        metrics.roi is not None
        and metrics.roi >= 0.0
        and metrics.brier_score is not None
        and metrics.brier_score <= 0.25
        and metrics.odds_coverage is not None
        and metrics.odds_coverage >= 0.25
        and metrics.resolved_picks >= 30
    ):
        return LeagueState.WATCHLIST
    return LeagueState.SANDBOX


def build_reason(
    old: LeagueState, new: LeagueState, metrics: HealthMetrics
) -> str:
    """Build a human-readable transition reason string."""
    if old == new:
        return f"No change: remains {old.value}"

    parts = [f"{old.value} → {new.value}:"]

    # DISABLED triggers
    if new == LeagueState.DISABLED:
        reasons = []
        if (
            metrics.odds_coverage is not None
            and metrics.odds_coverage < 0.05
            and metrics.total_matches >= 30
        ):
            reasons.append(
                f"odds_coverage={metrics.odds_coverage:.2%} < 5% "
                f"({metrics.total_matches} matches)"
            )
        if metrics.days_inactive >= 60:
            reasons.append(f"days_inactive={metrics.days_inactive} >= 60")
        if (
            metrics.data_integrity_score is not None
            and metrics.data_integrity_score < 0.5
        ):
            reasons.append(
                f"data_integrity={metrics.data_integrity_score:.2%} < 50%"
            )
        if reasons:
            parts.append("; ".join(reasons))
            return " ".join(parts)

    # ACTIVE → WATCHLIST
    if old == LeagueState.ACTIVE and new == LeagueState.WATCHLIST:
        reasons = []
        if metrics.roi is not None and metrics.roi < -0.15:
            reasons.append(f"ROI={metrics.roi:.2%} < -15%")
        if metrics.brier_score is not None and metrics.brier_score > 0.28:
            reasons.append(f"brier={metrics.brier_score:.4f} > 0.28")
        if metrics.odds_coverage is not None and metrics.odds_coverage < 0.30:
            reasons.append(f"odds_coverage={metrics.odds_coverage:.2%} < 30%")
        parts.append("; ".join(reasons))

    # WATCHLIST → ACTIVE
    elif old == LeagueState.WATCHLIST and new == LeagueState.ACTIVE:
        parts.append(
            f"metrics recovered: ROI={metrics.roi:.2%}, "
            f"brier={metrics.brier_score:.4f}, "
            f"odds_coverage={metrics.odds_coverage:.2%}"
        )

    # WATCHLIST → SANDBOX
    elif old == LeagueState.WATCHLIST and new == LeagueState.SANDBOX:
        reasons = []
        if metrics.roi is not None and metrics.roi < -0.25:
            reasons.append(f"ROI={metrics.roi:.2%} < -25%")
        if metrics.brier_score is not None and metrics.brier_score > 0.32:
            reasons.append(f"brier={metrics.brier_score:.4f} > 0.32")
        if metrics.odds_coverage is not None and metrics.odds_coverage < 0.15:
            reasons.append(f"odds_coverage={metrics.odds_coverage:.2%} < 15%")
        parts.append("; ".join(reasons))

    # SANDBOX → WATCHLIST
    elif old == LeagueState.SANDBOX and new == LeagueState.WATCHLIST:
        parts.append(
            f"metrics improved: ROI={metrics.roi:.2%}, "
            f"brier={metrics.brier_score:.4f}, "
            f"odds_coverage={metrics.odds_coverage:.2%}"
        )

    return " ".join(parts)


def route_pick(league_state: LeagueState) -> Optional[str]:
    """Returns target table name or None to skip.

    ACTIVE/WATCHLIST → value_picks
    SANDBOX → sandbox_picks
    DISABLED → None (skip)
    """
    if league_state in (LeagueState.ACTIVE, LeagueState.WATCHLIST):
        return "value_picks"
    if league_state == LeagueState.SANDBOX:
        return "sandbox_picks"
    return None
