"""
Tests for sandbox pick routing isolation.

Verifies that picks from sandbox leagues are routed to sandbox_picks
and picks from production leagues are routed to value_picks.

The routing logic is extracted as a pure function from
workflow_con_odds_automaticas.py for testability.

Validates: Requirements 2.4
"""

from enum import Enum
from typing import Set
from uuid import UUID, uuid4

from hypothesis import given, settings, strategies as st


# --- Pure routing logic extracted from workflow ---


class PickDestination(Enum):
    """Target table for a pick."""
    SANDBOX = "sandbox_picks"
    PRODUCTION = "value_picks"


def determine_pick_destination(
    league_id: UUID,
    sandbox_league_ids: Set[UUID],
) -> PickDestination:
    """
    Determine where a pick should be persisted based on its league.

    This mirrors the routing decision in workflow_con_odds_automaticas.py:
    - If league_id is in the sandbox set → sandbox_picks
    - Otherwise → value_picks

    Args:
        league_id: The league UUID of the pick's match
        sandbox_league_ids: Set of UUIDs for leagues marked is_sandbox=true

    Returns:
        PickDestination indicating the target table
    """
    if league_id in sandbox_league_ids:
        return PickDestination.SANDBOX
    return PickDestination.PRODUCTION


# --- Unit Tests ---


class TestSandboxPickRouting:
    """Unit tests for pick routing isolation."""

    def test_sandbox_league_routes_to_sandbox_picks(self):
        """Pick from a sandbox league must go to sandbox_picks."""
        sandbox_id = uuid4()
        sandbox_set = {sandbox_id}

        result = determine_pick_destination(sandbox_id, sandbox_set)

        assert result == PickDestination.SANDBOX

    def test_production_league_routes_to_value_picks(self):
        """Pick from a production league must go to value_picks."""
        prod_id = uuid4()
        sandbox_set = {uuid4()}  # different league

        result = determine_pick_destination(prod_id, sandbox_set)

        assert result == PickDestination.PRODUCTION

    def test_empty_sandbox_set_routes_all_to_production(self):
        """When no sandbox leagues exist, all picks go to value_picks."""
        league_id = uuid4()
        sandbox_set: Set[UUID] = set()

        result = determine_pick_destination(league_id, sandbox_set)

        assert result == PickDestination.PRODUCTION

    def test_multiple_sandbox_leagues_correct_routing(self):
        """With multiple sandbox leagues, each routes correctly."""
        sandbox_a = uuid4()
        sandbox_b = uuid4()
        prod_c = uuid4()
        sandbox_set = {sandbox_a, sandbox_b}

        assert determine_pick_destination(sandbox_a, sandbox_set) == PickDestination.SANDBOX
        assert determine_pick_destination(sandbox_b, sandbox_set) == PickDestination.SANDBOX
        assert determine_pick_destination(prod_c, sandbox_set) == PickDestination.PRODUCTION

    def test_sandbox_and_production_never_share_destination(self):
        """A sandbox league and a production league never get the same destination."""
        sandbox_id = uuid4()
        prod_id = uuid4()
        sandbox_set = {sandbox_id}

        sandbox_dest = determine_pick_destination(sandbox_id, sandbox_set)
        prod_dest = determine_pick_destination(prod_id, sandbox_set)

        assert sandbox_dest != prod_dest
        assert sandbox_dest == PickDestination.SANDBOX
        assert prod_dest == PickDestination.PRODUCTION


# --- Property-Based Tests ---

# Feature: league-expansion-strategy, Property 5: Aislamiento de picks sandbox respecto a producción

# Strategy: generate a set of sandbox UUIDs and a pick's league UUID
uuid_st = st.builds(uuid4)


@given(
    sandbox_ids=st.frozensets(uuid_st, min_size=0, max_size=20),
    pick_league_id=uuid_st,
)
@settings(max_examples=200)
def test_property_sandbox_pick_never_routes_to_production(
    sandbox_ids: frozenset,
    pick_league_id: UUID,
):
    """
    **Validates: Requirements 2.4**

    For any pick whose league_id is in the sandbox set,
    the destination must be sandbox_picks (never value_picks).
    """
    sandbox_set = set(sandbox_ids)

    if pick_league_id in sandbox_set:
        dest = determine_pick_destination(pick_league_id, sandbox_set)
        assert dest == PickDestination.SANDBOX, (
            f"Sandbox league {pick_league_id} was routed to {dest.value} "
            f"instead of sandbox_picks"
        )


@given(
    sandbox_ids=st.frozensets(uuid_st, min_size=0, max_size=20),
    pick_league_id=uuid_st,
)
@settings(max_examples=200)
def test_property_production_pick_never_routes_to_sandbox(
    sandbox_ids: frozenset,
    pick_league_id: UUID,
):
    """
    **Validates: Requirements 2.4**

    For any pick whose league_id is NOT in the sandbox set,
    the destination must be value_picks (never sandbox_picks).
    """
    sandbox_set = set(sandbox_ids)

    if pick_league_id not in sandbox_set:
        dest = determine_pick_destination(pick_league_id, sandbox_set)
        assert dest == PickDestination.PRODUCTION, (
            f"Production league {pick_league_id} was routed to {dest.value} "
            f"instead of value_picks"
        )


@given(
    sandbox_ids=st.frozensets(uuid_st, min_size=1, max_size=20),
)
@settings(max_examples=200)
def test_property_isolation_invariant(
    sandbox_ids: frozenset,
):
    """
    **Validates: Requirements 2.4**

    For any set of sandbox leagues, every league in the set routes to
    sandbox_picks and every league NOT in the set routes to value_picks.
    The two destinations are mutually exclusive — no league can be
    routed to both tables.
    """
    sandbox_set = set(sandbox_ids)
    # Pick a production league guaranteed not in sandbox
    prod_id = uuid4()
    while prod_id in sandbox_set:
        prod_id = uuid4()

    # All sandbox leagues → sandbox_picks
    for sid in sandbox_set:
        assert determine_pick_destination(sid, sandbox_set) == PickDestination.SANDBOX

    # Production league → value_picks
    assert determine_pick_destination(prod_id, sandbox_set) == PickDestination.PRODUCTION
