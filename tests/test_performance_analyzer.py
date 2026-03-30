"""
Tests para PerformanceAnalyzer.

P7: Muestra insuficiente marcada pero no excluida del reporte.
"""

import pytest
from datetime import datetime, timezone

from src.backtest.performance_analyzer import PerformanceAnalyzer, SegmentMetrics
from src.backtest.walk_forward import WalkForwardPick, WalkForwardResult


# ── Helpers ──────────────────────────────────────────────────────────


def make_pick(
    league="Liga A",
    bet_type="OVER",
    goal_line=2.5,
    model_prob=0.60,
    market_odds=2.10,
    edge=0.12,
    result="won",
    profit_loss=5500.0,
    match_date=None,
):
    """Helper para crear WalkForwardPick."""
    return WalkForwardPick(
        match_id="m1",
        match_date=match_date or datetime(2025, 3, 1, 15, 0, tzinfo=timezone.utc),
        home_team="A",
        away_team="B",
        league_name=league,
        goal_line=goal_line,
        bet_type=bet_type,
        model_prob=model_prob,
        market_odds=market_odds,
        edge=edge,
        actual_home_goals=2,
        actual_away_goals=1,
        actual_total_goals=3,
        result=result,
        profit_loss=profit_loss,
    )


# ── P7: Muestra insuficiente marcada pero no excluida ────────────────


class TestInsufficientSampleMarked:
    """
    P7: Para cualquier combinación liga×mercado con picks_count < min_sample_size,
    el PerformanceAnalyzer debe marcar status="muestra insuficiente" y
    is_sufficient=False, pero NO excluir la combinación del reporte.
    """

    def test_small_segment_marked_insufficient(self):
        """Segmento con < min_sample_size picks se marca como insuficiente."""
        analyzer = PerformanceAnalyzer(min_sample_size=20)
        picks = [make_pick(league="Liga Pequeña") for _ in range(5)]

        metrics = analyzer._calculate_segment_metrics("Liga Pequeña", picks)

        assert metrics.is_sufficient is False
        assert metrics.status == "muestra insuficiente"
        assert metrics.picks_count == 5
        # Aún calcula métricas (no excluye)
        assert metrics.brier_score is not None
        assert metrics.roi is not None

    def test_large_segment_marked_sufficient(self):
        """Segmento con >= min_sample_size picks se marca como significativa."""
        analyzer = PerformanceAnalyzer(min_sample_size=5)
        picks = [make_pick(league="Liga Grande") for _ in range(10)]

        metrics = analyzer._calculate_segment_metrics("Liga Grande", picks)

        assert metrics.is_sufficient is True
        assert metrics.status == "significativa"

    def test_cross_table_includes_insufficient_segments(self):
        """
        La tabla cruce incluye TODAS las combinaciones,
        incluso las que tienen muestra insuficiente.
        """
        analyzer = PerformanceAnalyzer(min_sample_size=10)

        # Liga A con suficientes picks
        picks_a = [make_pick(league="Liga A", bet_type="OVER", goal_line=2.5) for _ in range(15)]
        # Liga B con pocos picks
        picks_b = [make_pick(league="Liga B", bet_type="UNDER", goal_line=2.5) for _ in range(3)]

        all_picks = picks_a + picks_b
        cross = analyzer.analyze_cross(all_picks)

        # Ambas combinaciones deben estar presentes
        names = [m.segment_name for m in cross]
        assert "Liga A | OVER 2.5" in names
        assert "Liga B | UNDER 2.5" in names

        # Liga B marcada como insuficiente
        liga_b = next(m for m in cross if "Liga B" in m.segment_name)
        assert liga_b.is_sufficient is False
        assert liga_b.status == "muestra insuficiente"

        # Liga A marcada como suficiente
        liga_a = next(m for m in cross if "Liga A" in m.segment_name)
        assert liga_a.is_sufficient is True

    def test_empty_segment(self):
        """Segmento vacío se marca como insuficiente."""
        analyzer = PerformanceAnalyzer(min_sample_size=20)
        metrics = analyzer._calculate_segment_metrics("Vacío", [])

        assert metrics.picks_count == 0
        assert metrics.is_sufficient is False
        assert metrics.status == "muestra insuficiente"


# ── Test tabla cruce con combinaciones mixtas ────────────────────────


class TestCrossTable:
    """Tests de la tabla cruce liga × mercado."""

    def test_cross_generates_all_combinations(self):
        """Genera todas las combinaciones existentes."""
        analyzer = PerformanceAnalyzer(min_sample_size=5)

        picks = [
            make_pick(league="Premier", bet_type="OVER", goal_line=2.5),
            make_pick(league="Premier", bet_type="UNDER", goal_line=2.5),
            make_pick(league="Serie A", bet_type="OVER", goal_line=2.5),
            make_pick(league="Serie A", bet_type="OVER", goal_line=1.5),
        ]

        cross = analyzer.analyze_cross(picks)
        names = {m.segment_name for m in cross}

        assert "Premier | OVER 2.5" in names
        assert "Premier | UNDER 2.5" in names
        assert "Serie A | OVER 2.5" in names
        assert "Serie A | OVER 1.5" in names
        assert len(cross) == 4

    def test_cross_counts_correct(self):
        """Cada combinación tiene el conteo correcto."""
        analyzer = PerformanceAnalyzer(min_sample_size=1)

        picks = [
            make_pick(league="Liga A", bet_type="OVER", goal_line=2.5),
            make_pick(league="Liga A", bet_type="OVER", goal_line=2.5),
            make_pick(league="Liga A", bet_type="UNDER", goal_line=2.5),
        ]

        cross = analyzer.analyze_cross(picks)
        over_a = next(m for m in cross if m.segment_name == "Liga A | OVER 2.5")
        under_a = next(m for m in cross if m.segment_name == "Liga A | UNDER 2.5")

        assert over_a.picks_count == 2
        assert under_a.picks_count == 1


# ── Test analyze_by_league y analyze_by_market ───────────────────────


class TestAnalyzeByLeague:
    def test_groups_by_league(self):
        analyzer = PerformanceAnalyzer(min_sample_size=1)
        picks = [
            make_pick(league="Premier"),
            make_pick(league="Premier"),
            make_pick(league="Bundesliga"),
        ]
        by_league = analyzer.analyze_by_league(picks)
        names = [m.segment_name for m in by_league]
        assert "Bundesliga" in names
        assert "Premier" in names
        assert len(by_league) == 2

    def test_roi_calculation(self):
        analyzer = PerformanceAnalyzer(min_sample_size=1)
        # 2 picks: 1 won (+5500), 1 lost (-5000)
        picks = [
            make_pick(result="won", profit_loss=5500.0),
            make_pick(result="lost", profit_loss=-5000.0),
        ]
        metrics = analyzer._calculate_segment_metrics("test", picks, stake=5000.0)
        expected_roi = (5500.0 - 5000.0) / (2 * 5000.0)
        assert abs(metrics.roi - expected_roi) < 1e-9

    def test_hit_rate_calculation(self):
        analyzer = PerformanceAnalyzer(min_sample_size=1)
        picks = [
            make_pick(result="won"),
            make_pick(result="won"),
            make_pick(result="lost"),
        ]
        metrics = analyzer._calculate_segment_metrics("test", picks)
        assert abs(metrics.hit_rate - 2 / 3) < 1e-9


class TestAnalyzeByMarket:
    def test_groups_by_market(self):
        analyzer = PerformanceAnalyzer(min_sample_size=1)
        picks = [
            make_pick(bet_type="OVER", goal_line=2.5),
            make_pick(bet_type="UNDER", goal_line=2.5),
            make_pick(bet_type="OVER", goal_line=1.5),
        ]
        by_market = analyzer.analyze_by_market(picks)
        names = [m.segment_name for m in by_market]
        assert "OVER 1.5" in names
        assert "OVER 2.5" in names
        assert "UNDER 2.5" in names
        assert len(by_market) == 3


# ── Test generate_report ─────────────────────────────────────────────


class TestGenerateReport:
    def test_report_contains_sections(self):
        """El reporte contiene todas las secciones esperadas."""
        analyzer = PerformanceAnalyzer(min_sample_size=1)
        picks = [make_pick() for _ in range(5)]
        result = WalkForwardResult(picks=picks)

        report = analyzer.generate_report(result)

        assert "REPORTE DE PERFORMANCE" in report
        assert "POR LIGA" in report
        assert "POR MERCADO" in report
        assert "CRUCE LIGA × MERCADO" in report
        assert "RECOMENDACIÓN GO/NO-GO SPRINT 3" in report

    def test_report_empty_picks(self):
        """Reporte con 0 picks no crashea."""
        analyzer = PerformanceAnalyzer()
        result = WalkForwardResult(picks=[])

        report = analyzer.generate_report(result)
        assert "Total picks: 0" in report
        assert "NO PROCEDER" in report
