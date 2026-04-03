"""
Property-based tests for SandboxSyncUseCase discovery logic.

Tests the set-difference filtering: candidates must be exactly
the API-Football leagues whose external_id don't exist in the DB,
after excluding friendlies and leagues without a current season.
"""

from typing import List, Set

from hypothesis import given, settings, strategies as st

from src.domain.models.sandbox_models import LeagueCandidate


# --- Pure filtering logic extracted from discover_candidates() ---


def filter_candidates(
    api_leagues: List[dict],
    known_ids: Set[int],
) -> List[LeagueCandidate]:
    """
    Pure filtering logic mirroring SandboxSyncUseCase.discover_candidates().

    Given raw API-Football league entries and a set of known external IDs
    from the DB, returns the filtered list of LeagueCandidate objects.

    Filters applied:
    1. Exclude leagues whose external_id is in known_ids (set difference)
    2. Exclude leagues of type "friendly"
    3. Exclude leagues without a current season
    """
    candidates: List[LeagueCandidate] = []

    for entry in api_leagues:
        league_info = entry.get("league", {})
        country_info = entry.get("country", {})
        seasons = entry.get("seasons", [])

        ext_id = league_info.get("id")
        if ext_id is None or ext_id in known_ids:
            continue

        league_type = league_info.get("type", "")
        if league_type and league_type.lower() == "friendly":
            continue

        # Find current season
        current_season = None
        for s in seasons:
            if s.get("current", False):
                current_season = s
                break
        if current_season is None:
            continue

        season_year = current_season.get("year", 0)
        is_current = current_season.get("current", False)
        if not is_current:
            continue

        candidates.append(
            LeagueCandidate(
                external_id=ext_id,
                name=league_info.get("name", ""),
                country=country_info.get("name", "Unknown"),
                league_type=league_type or "League",
                season=season_year,
                total_fixtures=0,
                finished_fixtures=0,
            )
        )

    candidates.sort(key=lambda c: (c.country, c.name))
    return candidates


# --- Strategies ---

league_type_strategy = st.sampled_from(["League", "Cup", "friendly", "Friendly"])
non_friendly_type_strategy = st.sampled_from(["League", "Cup"])
external_id_strategy = st.integers(min_value=1, max_value=10000)
season_year_strategy = st.integers(min_value=2020, max_value=2025)


def _build_api_entry(
    ext_id: int,
    league_type: str,
    has_current_season: bool,
    season_year: int = 2024,
) -> dict:
    """Build a fake API-Football league entry."""
    seasons = []
    if has_current_season:
        seasons.append({"year": season_year, "current": True})
    else:
        seasons.append({"year": season_year, "current": False})

    return {
        "league": {
            "id": ext_id,
            "name": f"League-{ext_id}",
            "type": league_type,
        },
        "country": {"name": f"Country-{ext_id % 50}"},
        "seasons": seasons,
    }


# Strategy for a valid (non-friendly, current-season) API entry
valid_api_entry_strategy = st.builds(
    _build_api_entry,
    ext_id=external_id_strategy,
    league_type=non_friendly_type_strategy,
    has_current_season=st.just(True),
    season_year=season_year_strategy,
)

# Strategy for any API entry (may be friendly or without current season)
any_api_entry_strategy = st.builds(
    _build_api_entry,
    ext_id=external_id_strategy,
    league_type=league_type_strategy,
    has_current_season=st.booleans(),
    season_year=season_year_strategy,
)


# --- Property 1 Tests ---


# Feature: league-expansion-strategy, Property 1: Diferencia de conjuntos en descubrimiento


@settings(max_examples=200)
@given(
    api_ids=st.lists(external_id_strategy, min_size=0, max_size=30, unique=True),
    db_ids=st.lists(external_id_strategy, min_size=0, max_size=30, unique=True),
)
def test_set_difference_with_valid_leagues(api_ids, db_ids):
    """
    # Feature: league-expansion-strategy, Property 1: Diferencia de conjuntos en descubrimiento

    For any set of valid (non-friendly, current-season) API leagues and any
    set of existing DB league IDs, the candidates must be exactly the set
    difference: API IDs minus DB IDs.

    **Validates: Requirements 1.1**
    """
    api_leagues = [
        _build_api_entry(eid, "League", has_current_season=True)
        for eid in api_ids
    ]
    known_ids = set(db_ids)

    candidates = filter_candidates(api_leagues, known_ids)

    candidate_ids = {c.external_id for c in candidates}
    expected_ids = set(api_ids) - known_ids

    assert candidate_ids == expected_ids, (
        f"Set difference mismatch: "
        f"got {candidate_ids}, expected {expected_ids}. "
        f"API IDs={set(api_ids)}, DB IDs={known_ids}"
    )


@settings(max_examples=200)
@given(
    api_entries=st.lists(any_api_entry_strategy, min_size=0, max_size=30),
    db_ids=st.lists(external_id_strategy, min_size=0, max_size=30, unique=True),
)
def test_candidates_are_subset_of_api_minus_db(api_entries, db_ids):
    """
    # Feature: league-expansion-strategy, Property 1: Diferencia de conjuntos en descubrimiento

    For any set of API leagues (including friendlies and leagues without
    current season) and any set of DB IDs, the candidate IDs must always
    be a subset of (API IDs - DB IDs). Additional filters may reduce the
    set further, but never add IDs that are in the DB.

    **Validates: Requirements 1.1**
    """
    known_ids = set(db_ids)

    candidates = filter_candidates(api_entries, known_ids)

    api_ids = {
        entry["league"]["id"]
        for entry in api_entries
        if entry["league"].get("id") is not None
    }
    candidate_ids = {c.external_id for c in candidates}

    # Candidates must be a subset of API - DB
    assert candidate_ids <= (api_ids - known_ids), (
        f"Candidates contain IDs from DB or not in API: "
        f"extra={candidate_ids - (api_ids - known_ids)}"
    )


@settings(max_examples=200)
@given(
    shared_ids=st.lists(external_id_strategy, min_size=1, max_size=15, unique=True),
    extra_api_ids=st.lists(external_id_strategy, min_size=0, max_size=15, unique=True),
)
def test_no_db_league_appears_in_candidates(shared_ids, extra_api_ids):
    """
    # Feature: league-expansion-strategy, Property 1: Diferencia de conjuntos en descubrimiento

    When API and DB share some league IDs, none of the shared IDs
    must appear in the candidates. This is the core set-difference
    invariant: known leagues are always excluded.

    **Validates: Requirements 1.1**
    """
    # All shared IDs are in both API and DB
    all_api_ids = list(set(shared_ids + extra_api_ids))
    api_leagues = [
        _build_api_entry(eid, "League", has_current_season=True)
        for eid in all_api_ids
    ]
    known_ids = set(shared_ids)

    candidates = filter_candidates(api_leagues, known_ids)

    candidate_ids = {c.external_id for c in candidates}
    overlap = candidate_ids & known_ids

    assert len(overlap) == 0, (
        f"DB leagues leaked into candidates: {overlap}"
    )


# --- Property 2 Tests ---


# Feature: league-expansion-strategy, Property 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT


# Strategy: generate leagues with random types (including friendly variants)
# and random current-season flags, then verify the filter never lets through
# friendlies or leagues without a current season.

friendly_type_strategy = st.sampled_from(["friendly", "Friendly", "FRIENDLY"])


@settings(max_examples=200)
@given(
    api_entries=st.lists(
        st.builds(
            _build_api_entry,
            ext_id=external_id_strategy,
            league_type=league_type_strategy,
            has_current_season=st.booleans(),
            season_year=season_year_strategy,
        ),
        min_size=1,
        max_size=40,
    ),
)
def test_no_friendly_leagues_in_candidates(api_entries):
    """
    # Feature: league-expansion-strategy, Property 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT

    For any set of API-Football leagues with arbitrary types (including
    friendly), the result of filter_candidates() must never contain a
    league whose type is "friendly" (case-insensitive).

    **Validates: Requirements 1.3**
    """
    candidates = filter_candidates(api_entries, known_ids=set())

    for c in candidates:
        assert c.league_type.lower() != "friendly", (
            f"Friendly league leaked into candidates: "
            f"external_id={c.external_id}, league_type={c.league_type!r}"
        )


@settings(max_examples=200)
@given(
    friendly_entries=st.lists(
        st.builds(
            _build_api_entry,
            ext_id=external_id_strategy,
            league_type=friendly_type_strategy,
            has_current_season=st.booleans(),
            season_year=season_year_strategy,
        ),
        min_size=1,
        max_size=20,
    ),
)
def test_all_friendly_leagues_excluded(friendly_entries):
    """
    # Feature: league-expansion-strategy, Property 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT

    When ALL input leagues are of type "friendly" (any casing), the
    result must be empty — every single entry is excluded.

    **Validates: Requirements 1.3**
    """
    candidates = filter_candidates(friendly_entries, known_ids=set())

    assert len(candidates) == 0, (
        f"Expected 0 candidates from all-friendly input, got {len(candidates)}: "
        f"{[(c.external_id, c.league_type) for c in candidates]}"
    )


@settings(max_examples=200)
@given(
    no_season_entries=st.lists(
        st.builds(
            _build_api_entry,
            ext_id=external_id_strategy,
            league_type=non_friendly_type_strategy,
            has_current_season=st.just(False),
            season_year=season_year_strategy,
        ),
        min_size=1,
        max_size=20,
    ),
)
def test_leagues_without_current_season_excluded(no_season_entries):
    """
    # Feature: league-expansion-strategy, Property 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT

    When ALL input leagues lack a current season (current=False), the
    result must be empty — leagues without active season data are excluded.

    **Validates: Requirements 1.4**
    """
    candidates = filter_candidates(no_season_entries, known_ids=set())

    assert len(candidates) == 0, (
        f"Expected 0 candidates from no-current-season input, got {len(candidates)}: "
        f"{[(c.external_id, c.season) for c in candidates]}"
    )


@settings(max_examples=200)
@given(
    valid_entries=st.lists(
        st.builds(
            _build_api_entry,
            ext_id=external_id_strategy,
            league_type=non_friendly_type_strategy,
            has_current_season=st.just(True),
            season_year=season_year_strategy,
        ),
        min_size=0,
        max_size=15,
    ),
    friendly_entries=st.lists(
        st.builds(
            _build_api_entry,
            ext_id=external_id_strategy,
            league_type=friendly_type_strategy,
            has_current_season=st.booleans(),
            season_year=season_year_strategy,
        ),
        min_size=0,
        max_size=15,
    ),
    no_season_entries=st.lists(
        st.builds(
            _build_api_entry,
            ext_id=external_id_strategy,
            league_type=non_friendly_type_strategy,
            has_current_season=st.just(False),
            season_year=season_year_strategy,
        ),
        min_size=0,
        max_size=15,
    ),
)
def test_mixed_input_excludes_friendlies_and_no_season(
    valid_entries, friendly_entries, no_season_entries
):
    """
    # Feature: league-expansion-strategy, Property 2: Filtrado de candidatas excluye friendlies y ligas sin fixtures FT

    For any mixed set of valid leagues, friendly leagues, and leagues
    without a current season, the candidates must contain ONLY entries
    that are non-friendly AND have a current season. No friendly or
    no-current-season league may appear in the output.

    **Validates: Requirements 1.3, 1.4**
    """
    all_entries = valid_entries + friendly_entries + no_season_entries

    candidates = filter_candidates(all_entries, known_ids=set())

    for c in candidates:
        assert c.league_type.lower() != "friendly", (
            f"Friendly league in candidates: "
            f"external_id={c.external_id}, type={c.league_type!r}"
        )

    # All candidate IDs must come from valid_entries only
    valid_ids = {e["league"]["id"] for e in valid_entries}
    friendly_ids = {e["league"]["id"] for e in friendly_entries}
    no_season_ids = {e["league"]["id"] for e in no_season_entries}

    for c in candidates:
        # A candidate must NOT have an ID that is exclusively in the
        # friendly or no-season sets (unless the same ID also appears
        # in valid_entries due to random generation)
        if c.external_id not in valid_ids:
            assert c.external_id not in friendly_ids, (
                f"Friendly-only ID {c.external_id} appeared in candidates"
            )
            assert c.external_id not in no_season_ids, (
                f"No-season-only ID {c.external_id} appeared in candidates"
            )


# --- Pure activation validation logic extracted from activate_league() ---


def validate_activation(league_type: str, finished_fixtures: int) -> bool:
    """
    Pure validation logic mirroring SandboxSyncUseCase.activate_league().

    Determines whether a league can be activated in sandbox based on:
    1. league_type must NOT be "friendly" (case-insensitive)
    2. finished_fixtures must be >= 1

    Returns True if activation is accepted, raises ValueError if rejected.
    """
    if league_type.lower() == "friendly":
        raise ValueError(
            f"Liga es de tipo 'friendly' y no puede activarse en sandbox"
        )

    if finished_fixtures < 1:
        raise ValueError(
            f"Liga tiene {finished_fixtures} fixtures finalizados (FT). "
            f"Se requiere al menos 1 FT para activar en sandbox."
        )

    return True


# --- Property 3 Tests ---


# Feature: league-expansion-strategy, Property 3: Validación de activación sandbox


@settings(max_examples=200)
@given(
    league_type=non_friendly_type_strategy,
    finished_fixtures=st.integers(min_value=1, max_value=500),
)
def test_activation_accepted_for_valid_leagues(league_type, finished_fixtures):
    """
    # Feature: league-expansion-strategy, Property 3: Validación de activación sandbox

    For any league that is NOT friendly and has at least 1 finished fixture,
    activation must be accepted (no exception raised).

    **Validates: Requirements 2.1**
    """
    result = validate_activation(league_type, finished_fixtures)
    assert result is True, (
        f"Valid league rejected: type={league_type!r}, FT={finished_fixtures}"
    )


@settings(max_examples=200)
@given(
    league_type=friendly_type_strategy,
    finished_fixtures=st.integers(min_value=0, max_value=500),
)
def test_activation_rejected_for_friendly_leagues(league_type, finished_fixtures):
    """
    # Feature: league-expansion-strategy, Property 3: Validación de activación sandbox

    For any league of type "friendly" (any casing), activation must be
    rejected with ValueError regardless of fixture count.

    **Validates: Requirements 2.1**
    """
    import pytest

    with pytest.raises(ValueError, match="friendly"):
        validate_activation(league_type, finished_fixtures)


@settings(max_examples=200)
@given(
    league_type=non_friendly_type_strategy,
    finished_fixtures=st.integers(min_value=-100, max_value=0),
)
def test_activation_rejected_for_zero_ft(league_type, finished_fixtures):
    """
    # Feature: league-expansion-strategy, Property 3: Validación de activación sandbox

    For any non-friendly league with 0 or fewer finished fixtures,
    activation must be rejected with ValueError.

    **Validates: Requirements 2.1**
    """
    import pytest

    with pytest.raises(ValueError, match="FT"):
        validate_activation(league_type, finished_fixtures)


@settings(max_examples=200)
@given(
    league_type=st.sampled_from(
        ["League", "Cup", "friendly", "Friendly", "FRIENDLY"]
    ),
    finished_fixtures=st.integers(min_value=-10, max_value=300),
)
def test_activation_iff_not_friendly_and_has_ft(league_type, finished_fixtures):
    """
    # Feature: league-expansion-strategy, Property 3: Validación de activación sandbox

    For ANY combination of league type and fixture count, activation must
    be accepted if and only if the league is not friendly AND has >= 1 FT.
    This is the biconditional property: accepted ⟺ (not friendly ∧ FT ≥ 1).

    **Validates: Requirements 2.1**
    """
    is_friendly = league_type.lower() == "friendly"
    has_ft = finished_fixtures >= 1
    should_accept = (not is_friendly) and has_ft

    if should_accept:
        result = validate_activation(league_type, finished_fixtures)
        assert result is True, (
            f"Expected acceptance but got rejection: "
            f"type={league_type!r}, FT={finished_fixtures}"
        )
    else:
        import pytest

        with pytest.raises(ValueError):
            validate_activation(league_type, finished_fixtures)


# --- Pure sandbox limit validation logic ---

MAX_SANDBOX_LEAGUES = 20


def validate_sandbox_limit(current_count: int) -> bool:
    """
    Pure limit validation logic mirroring SandboxSyncUseCase.activate_league().

    Returns True if activation is allowed (count < MAX), raises ValueError if at limit.
    """
    if current_count >= MAX_SANDBOX_LEAGUES:
        raise ValueError(
            f"Límite de ligas sandbox alcanzado: {current_count}/{MAX_SANDBOX_LEAGUES}. "
            f"Desactiva una liga antes de activar otra."
        )
    return True


def simulate_operations(operations: List[str], initial_count: int = 0) -> List[int]:
    """
    Simulate a sequence of activate/deactivate operations, returning the
    count after each operation. Activations that would exceed the limit
    are rejected (count stays the same). Deactivations below 0 are ignored.

    Args:
        operations: List of "activate" or "deactivate" strings
        initial_count: Starting number of sandbox leagues

    Returns:
        List of counts after each operation
    """
    count = initial_count
    history: List[int] = []

    for op in operations:
        if op == "activate":
            try:
                validate_sandbox_limit(count)
                count += 1
            except ValueError:
                pass  # Rejected — count stays the same
        elif op == "deactivate":
            if count > 0:
                count -= 1
        history.append(count)

    return history


# --- Property 4 Tests ---


# Feature: league-expansion-strategy, Property 4: Invariante de límite de ligas sandbox


@settings(max_examples=200)
@given(
    current_count=st.integers(min_value=0, max_value=19),
)
def test_activation_accepted_below_limit(current_count):
    """
    # Feature: league-expansion-strategy, Property 4: Invariante de límite de ligas sandbox

    For any current sandbox count strictly below 20, activation must be
    accepted (no exception raised).

    **Validates: Requirements 2.3**
    """
    result = validate_sandbox_limit(current_count)
    assert result is True, (
        f"Activation rejected at count {current_count}, but limit is {MAX_SANDBOX_LEAGUES}"
    )


@settings(max_examples=200)
@given(
    current_count=st.integers(min_value=20, max_value=100),
)
def test_activation_rejected_at_or_above_limit(current_count):
    """
    # Feature: league-expansion-strategy, Property 4: Invariante de límite de ligas sandbox

    For any current sandbox count >= 20, activation must be rejected
    with ValueError.

    **Validates: Requirements 2.3**
    """
    import pytest

    with pytest.raises(ValueError, match="Límite"):
        validate_sandbox_limit(current_count)


@settings(max_examples=200)
@given(
    current_count=st.integers(min_value=0, max_value=100),
)
def test_activation_iff_below_limit(current_count):
    """
    # Feature: league-expansion-strategy, Property 4: Invariante de límite de ligas sandbox

    For ANY current count, activation is accepted if and only if
    count < 20. This is the biconditional: accepted ⟺ count < 20.

    **Validates: Requirements 2.3**
    """
    should_accept = current_count < MAX_SANDBOX_LEAGUES

    if should_accept:
        result = validate_sandbox_limit(current_count)
        assert result is True
    else:
        import pytest

        with pytest.raises(ValueError):
            validate_sandbox_limit(current_count)


@settings(max_examples=200)
@given(
    operations=st.lists(
        st.sampled_from(["activate", "deactivate"]),
        min_size=1,
        max_size=100,
    ),
)
def test_sandbox_count_never_exceeds_limit(operations):
    """
    # Feature: league-expansion-strategy, Property 4: Invariante de límite de ligas sandbox

    For any random sequence of activate/deactivate operations starting
    from 0 sandbox leagues, the count must NEVER exceed 20 at any point.

    **Validates: Requirements 2.3**
    """
    history = simulate_operations(operations, initial_count=0)

    for i, count in enumerate(history):
        assert 0 <= count <= MAX_SANDBOX_LEAGUES, (
            f"Invariant violated at step {i}: count={count}, "
            f"operation={operations[i]}, limit={MAX_SANDBOX_LEAGUES}"
        )


@settings(max_examples=200)
@given(
    initial_count=st.integers(min_value=0, max_value=20),
    operations=st.lists(
        st.sampled_from(["activate", "deactivate"]),
        min_size=1,
        max_size=100,
    ),
)
def test_sandbox_count_never_exceeds_limit_any_start(initial_count, operations):
    """
    # Feature: league-expansion-strategy, Property 4: Invariante de límite de ligas sandbox

    For any starting count (0..20) and any random sequence of
    activate/deactivate operations, the count must NEVER exceed 20
    and must NEVER go below 0.

    **Validates: Requirements 2.3**
    """
    history = simulate_operations(operations, initial_count=initial_count)

    for i, count in enumerate(history):
        assert 0 <= count <= MAX_SANDBOX_LEAGUES, (
            f"Invariant violated at step {i}: count={count}, "
            f"initial={initial_count}, operation={operations[i]}, "
            f"limit={MAX_SANDBOX_LEAGUES}"
        )
