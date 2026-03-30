"""Tests para modelo de contexto competitivo y clasificador."""

import pytest
from src.domain.models.competitive_context import (
    CompetitiveContext,
    ContextRules,
    DEFAULT_CONTEXT_RULES,
    get_rules_for_context,
)
from src.domain.services.competitive_context_classifier import (
    CompetitiveContextClassifier,
)


class TestCompetitiveContext:
    """Tests del modelo de dominio."""

    def test_context_is_frozen(self):
        ctx = CompetitiveContext("club", "league", "high")
        with pytest.raises(AttributeError):
            ctx.team_type = "national_team"

    def test_context_equality(self):
        a = CompetitiveContext("club", "league", "high")
        b = CompetitiveContext("club", "league", "high")
        assert a == b

    def test_all_competition_types_have_rules(self):
        types = ["league", "cup_domestic", "cup_international",
                 "qualifier", "tournament_official", "friendly"]
        for ct in types:
            assert ct in DEFAULT_CONTEXT_RULES

    def test_league_rules_match_current_defaults(self):
        rules = DEFAULT_CONTEXT_RULES["league"]
        assert rules.min_historical_matches == 20
        assert rules.recent_matches_window == 5
        assert rules.min_edge_threshold == 0.08
        assert rules.include_in_predictions is True
        assert rules.exclude_match_types == []

    def test_friendly_excluded_by_default(self):
        rules = DEFAULT_CONTEXT_RULES["friendly"]
        assert rules.include_in_predictions is False
        assert rules.min_edge_threshold == 0.15

    def test_qualifier_excludes_friendlies(self):
        rules = DEFAULT_CONTEXT_RULES["qualifier"]
        assert "friendly" in rules.exclude_match_types

    def test_tournament_excludes_friendlies(self):
        rules = DEFAULT_CONTEXT_RULES["tournament_official"]
        assert "friendly" in rules.exclude_match_types

    def test_get_rules_none_returns_league(self):
        rules = get_rules_for_context(None)
        assert rules == DEFAULT_CONTEXT_RULES["league"]

    def test_get_rules_for_known_context(self):
        ctx = CompetitiveContext("club", "cup_international", "high")
        rules = get_rules_for_context(ctx)
        assert rules.min_edge_threshold == 0.10

    def test_get_rules_unknown_type_falls_back_to_league(self):
        ctx = CompetitiveContext("club", "unknown_type", "high")
        rules = get_rules_for_context(ctx)
        assert rules == DEFAULT_CONTEXT_RULES["league"]

    def test_thresholds_increase_with_uncertainty(self):
        league = DEFAULT_CONTEXT_RULES["league"].min_edge_threshold
        cup_int = DEFAULT_CONTEXT_RULES["cup_international"].min_edge_threshold
        qualifier = DEFAULT_CONTEXT_RULES["qualifier"].min_edge_threshold
        friendly = DEFAULT_CONTEXT_RULES["friendly"].min_edge_threshold
        assert league < cup_int <= qualifier < friendly



class TestCompetitiveContextClassifier:
    """Tests del clasificador."""

    # --- Mapeo explicito ---

    def test_champions_league(self):
        ctx = CompetitiveContextClassifier.classify(2, "Cup", "World")
        assert ctx.team_type == "club"
        assert ctx.competition_type == "cup_international"
        assert ctx.importance == "high"

    def test_europa_league(self):
        ctx = CompetitiveContextClassifier.classify(3, "Cup", "World")
        assert ctx.competition_type == "cup_international"

    def test_conference_league(self):
        ctx = CompetitiveContextClassifier.classify(848, "Cup", "World")
        assert ctx.competition_type == "cup_international"

    def test_club_world_cup(self):
        ctx = CompetitiveContextClassifier.classify(15, "Cup", "World")
        assert ctx.team_type == "club"
        assert ctx.importance == "medium"

    def test_world_cup(self):
        ctx = CompetitiveContextClassifier.classify(1, "Cup", "World")
        assert ctx.team_type == "national_team"
        assert ctx.competition_type == "tournament_official"
        assert ctx.importance == "high"

    def test_copa_america(self):
        ctx = CompetitiveContextClassifier.classify(9, "Cup", "World")
        assert ctx.team_type == "national_team"
        assert ctx.competition_type == "tournament_official"

    def test_euro_championship(self):
        ctx = CompetitiveContextClassifier.classify(4, "Cup", "World")
        assert ctx.competition_type == "tournament_official"

    def test_wc_qualifiers_europe(self):
        ctx = CompetitiveContextClassifier.classify(32, "Cup", "World")
        assert ctx.team_type == "national_team"
        assert ctx.competition_type == "qualifier"
        assert ctx.importance == "medium"

    def test_wc_qualifiers_south_america(self):
        ctx = CompetitiveContextClassifier.classify(34, "Cup", "World")
        assert ctx.competition_type == "qualifier"

    def test_nations_league(self):
        ctx = CompetitiveContextClassifier.classify(5, "Cup", "World")
        assert ctx.competition_type == "qualifier"

    def test_friendlies(self):
        ctx = CompetitiveContextClassifier.classify(10, "Cup", "World")
        assert ctx.team_type == "national_team"
        assert ctx.competition_type == "friendly"
        assert ctx.importance == "low"

    def test_copa_libertadores(self):
        ctx = CompetitiveContextClassifier.classify(13, "Cup", "World")
        assert ctx.team_type == "club"
        assert ctx.competition_type == "cup_international"

    # --- Clasificacion automatica ---

    def test_domestic_league(self):
        ctx = CompetitiveContextClassifier.classify(39, "League", "England")
        assert ctx.team_type == "club"
        assert ctx.competition_type == "league"
        assert ctx.importance == "high"

    def test_la_liga(self):
        ctx = CompetitiveContextClassifier.classify(140, "League", "Spain")
        assert ctx.competition_type == "league"

    def test_serie_a(self):
        ctx = CompetitiveContextClassifier.classify(135, "League", "Italy")
        assert ctx.competition_type == "league"

    def test_domestic_cup(self):
        ctx = CompetitiveContextClassifier.classify(528, "Cup", "England")
        assert ctx.team_type == "club"
        assert ctx.competition_type == "cup_domestic"
        assert ctx.importance == "high"

    def test_copa_del_rey(self):
        ctx = CompetitiveContextClassifier.classify(143, "Cup", "Spain")
        assert ctx.competition_type == "cup_domestic"

    def test_unknown_world_cup_defaults_to_qualifier(self):
        ctx = CompetitiveContextClassifier.classify(9999, "Cup", "World")
        assert ctx.team_type == "national_team"
        assert ctx.competition_type == "qualifier"
        assert ctx.importance == "medium"

    def test_unknown_league_defaults_to_league(self):
        ctx = CompetitiveContextClassifier.classify(9999, "League", "Unknown")
        assert ctx.competition_type == "league"

    # --- Reglas end-to-end ---

    def test_league_context_gives_standard_threshold(self):
        ctx = CompetitiveContextClassifier.classify(39, "League", "England")
        rules = get_rules_for_context(ctx)
        assert rules.min_edge_threshold == 0.08

    def test_friendly_context_excluded(self):
        ctx = CompetitiveContextClassifier.classify(10, "Cup", "World")
        rules = get_rules_for_context(ctx)
        assert rules.include_in_predictions is False

    def test_qualifier_context_has_tighter_rules(self):
        ctx = CompetitiveContextClassifier.classify(34, "Cup", "World")
        rules = get_rules_for_context(ctx)
        assert rules.min_edge_threshold == 0.12
        assert rules.recent_matches_window == 3
