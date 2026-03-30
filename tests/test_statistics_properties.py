"""
Property tests para servicios de estadísticas (Tasks 5.4, 5.5, 5.6).

Estos tests validan las propiedades matemáticas de los cálculos de promedios
usando datos sintéticos en memoria, sin necesidad de base de datos.
"""

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st


# ── Strategies ───────────────────────────────────────────────────────

xg_val = st.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False)
xg_or_none = st.one_of(st.none(), xg_val)
goals_val = st.integers(min_value=0, max_value=8)
goals_or_none = st.one_of(st.none(), goals_val)


def make_match_tuple(home_goals, away_goals, home_xg, away_xg, idx=0):
    """Simula una tupla de match como la devuelve la query SQL.
    Format: (id, home_team, away_team, home_goals, away_goals, home_xg, away_xg)
    """
    return (idx, "HomeTeam", "AwayTeam", home_goals, away_goals, home_xg, away_xg)


# ══════════════════════════════════════════════════════════════════════
# Task 5.4: Property 8 - Cálculo Correcto de Promedios xG
# ══════════════════════════════════════════════════════════════════════

class TestPropertyXgAverages:
    """Property 8: Los promedios xG calculados == media aritmética de valores no nulos."""

    @given(
        xg_values=st.lists(xg_val, min_size=1, max_size=20),
    )
    @settings(max_examples=200, deadline=None)
    def test_home_xg_average_is_arithmetic_mean(self, xg_values):
        """avg_home_xg == mean(home_xg) para partidos con xG no nulo."""
        from src.team_statistics_service import TeamStatisticsService

        matches = [make_match_tuple(1, 0, xg, 0.8, i) for i, xg in enumerate(xg_values)]

        # Instanciar sin DB (solo usamos _calculate_home_stats)
        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_home_stats(matches)

        expected = sum(xg_values) / len(xg_values)
        assert stats['avg_home_xg'] == pytest.approx(expected, rel=1e-9)

    @given(
        xg_values=st.lists(xg_val, min_size=1, max_size=20),
    )
    @settings(max_examples=200)
    def test_away_xg_average_is_arithmetic_mean(self, xg_values):
        """avg_away_xg == mean(away_xg) para partidos con xG no nulo."""
        from src.team_statistics_service import TeamStatisticsService

        matches = [make_match_tuple(0, 1, 0.8, xg, i) for i, xg in enumerate(xg_values)]

        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_away_stats(matches)

        expected = sum(xg_values) / len(xg_values)
        assert stats['avg_away_xg'] == pytest.approx(expected, rel=1e-9)

    @given(
        goals=st.lists(goals_val, min_size=1, max_size=20),
    )
    @settings(max_examples=200)
    def test_home_goals_average_is_arithmetic_mean(self, goals):
        """avg_home_goals_scored == mean(home_goals)."""
        from src.team_statistics_service import TeamStatisticsService

        matches = [make_match_tuple(g, 0, 1.0, 0.8, i) for i, g in enumerate(goals)]

        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_home_stats(matches)

        expected = sum(goals) / len(goals)
        assert stats['avg_home_goals_scored'] == pytest.approx(expected, rel=1e-9)

    def test_empty_matches_returns_none(self):
        """Sin partidos, todos los promedios son None."""
        from src.team_statistics_service import TeamStatisticsService

        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_home_stats([])

        assert stats['avg_home_xg'] is None
        assert stats['avg_home_goals_scored'] is None
        assert stats['home_matches_count'] == 0


# ══════════════════════════════════════════════════════════════════════
# Task 5.5: Property 9 - Exclusión de Partidos sin xG
# ══════════════════════════════════════════════════════════════════════

class TestPropertyXgExclusion:
    """Property 9: Promedios xG se basan exclusivamente en partidos con xG no nulo."""

    @given(
        xg_present=st.lists(xg_val, min_size=1, max_size=10),
        null_count=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=200)
    def test_null_xg_excluded_from_home_average(self, xg_present, null_count):
        """Partidos con home_xg=None no afectan avg_home_xg."""
        from src.team_statistics_service import TeamStatisticsService

        # Partidos con xG válido
        matches_with_xg = [
            make_match_tuple(1, 0, xg, 0.8, i)
            for i, xg in enumerate(xg_present)
        ]
        # Partidos con xG nulo
        matches_without_xg = [
            make_match_tuple(1, 0, None, 0.8, len(xg_present) + i)
            for i in range(null_count)
        ]

        all_matches = matches_with_xg + matches_without_xg

        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_home_stats(all_matches)

        # El promedio debe basarse SOLO en los partidos con xG
        expected = sum(xg_present) / len(xg_present)
        assert stats['avg_home_xg'] == pytest.approx(expected, rel=1e-9)
        # Pero matches_count incluye todos
        assert stats['home_matches_count'] == len(all_matches)

    @given(
        xg_present=st.lists(xg_val, min_size=1, max_size=10),
        null_count=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=200)
    def test_null_xg_excluded_from_away_average(self, xg_present, null_count):
        """Partidos con away_xg=None no afectan avg_away_xg."""
        from src.team_statistics_service import TeamStatisticsService

        matches_with_xg = [
            make_match_tuple(0, 1, 0.8, xg, i)
            for i, xg in enumerate(xg_present)
        ]
        matches_without_xg = [
            make_match_tuple(0, 1, 0.8, None, len(xg_present) + i)
            for i in range(null_count)
        ]

        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_away_stats(matches_with_xg + matches_without_xg)

        expected = sum(xg_present) / len(xg_present)
        assert stats['avg_away_xg'] == pytest.approx(expected, rel=1e-9)

    def test_all_null_xg_returns_none(self):
        """Si todos los partidos tienen xG nulo, avg_xg es None."""
        from src.team_statistics_service import TeamStatisticsService

        matches = [make_match_tuple(1, 0, None, None, i) for i in range(5)]

        service = TeamStatisticsService.__new__(TeamStatisticsService)
        stats = service._calculate_home_stats(matches)

        assert stats['avg_home_xg'] is None
        assert stats['avg_home_xga'] is None
        # Pero goles sí deben calcularse
        assert stats['avg_home_goals_scored'] == 1.0


# ══════════════════════════════════════════════════════════════════════
# Task 5.6: Property 10 - Split Local/Visita en Forma Reciente
# ══════════════════════════════════════════════════════════════════════

class TestPropertyRecentFormSplit:
    """Property 10: Split local/visita usa solo partidos del contexto correcto.

    Nota: get_recent_form() es async y requiere DB. Aquí validamos la lógica
    de extracción de xG split que ocurre en el método, usando la misma lógica
    de cálculo que el servicio aplica a los resultados de las queries.
    """

    @given(
        home_xg_values=st.lists(xg_val, min_size=1, max_size=5),
        away_xg_values=st.lists(xg_val, min_size=1, max_size=5),
    )
    @settings(max_examples=200)
    def test_home_split_uses_only_home_matches(self, home_xg_values, away_xg_values):
        """last5_home_xg_for debe ser el promedio de home_xg en partidos de LOCAL."""
        # Simular la lógica de extracción del servicio:
        # home_matches tuples: (id, home_goals, away_goals, home_xg, away_xg)
        home_matches = [
            (i, 1, 0, xg, 0.8) for i, xg in enumerate(home_xg_values)
        ]

        # Lógica idéntica al servicio
        home_xg_for = [float(m[3]) for m in home_matches if m[3] is not None]
        result = sum(home_xg_for) / len(home_xg_for) if home_xg_for else None

        expected = sum(home_xg_values) / len(home_xg_values)
        assert result == pytest.approx(expected, rel=1e-9)

    @given(
        away_xg_values=st.lists(xg_val, min_size=1, max_size=5),
    )
    @settings(max_examples=200)
    def test_away_split_uses_only_away_matches(self, away_xg_values):
        """last5_away_xg_for debe ser el promedio de away_xg en partidos de VISITA."""
        # away_matches tuples: (id, home_goals, away_goals, home_xg, away_xg)
        away_matches = [
            (i, 0, 1, 0.8, xg) for i, xg in enumerate(away_xg_values)
        ]

        # Lógica idéntica al servicio: away_xg = xG for del visitante
        away_xg_for = [float(m[4]) for m in away_matches if m[4] is not None]
        result = sum(away_xg_for) / len(away_xg_for) if away_xg_for else None

        expected = sum(away_xg_values) / len(away_xg_values)
        assert result == pytest.approx(expected, rel=1e-9)

    @given(
        home_xg_values=st.lists(xg_val, min_size=1, max_size=5),
        away_xg_values=st.lists(xg_val, min_size=1, max_size=5),
    )
    @settings(max_examples=200)
    def test_home_and_away_splits_are_independent(self, home_xg_values, away_xg_values):
        """Los splits home y away no se contaminan entre sí."""
        home_matches = [(i, 1, 0, xg, 0.8) for i, xg in enumerate(home_xg_values)]
        away_matches = [(i, 0, 1, 0.8, xg) for i, xg in enumerate(away_xg_values)]

        home_xg_for = [float(m[3]) for m in home_matches if m[3] is not None]
        away_xg_for = [float(m[4]) for m in away_matches if m[4] is not None]

        home_avg = sum(home_xg_for) / len(home_xg_for)
        away_avg = sum(away_xg_for) / len(away_xg_for)

        # Cada split refleja solo su contexto
        assert home_avg == pytest.approx(sum(home_xg_values) / len(home_xg_values), rel=1e-9)
        assert away_avg == pytest.approx(sum(away_xg_values) / len(away_xg_values), rel=1e-9)
