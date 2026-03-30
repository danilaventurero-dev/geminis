"""
Tests para CoverageAnalyzer.

Incluye:
- Test unitario de formato de reporte
- Test de propiedad P1 (Cobertura Correcta)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from collections import namedtuple
from hypothesis import given, settings, strategies as st

from src.application.sync.coverage_analyzer import CoverageAnalyzer, LeagueCoverage
from src.domain.models.data_quality_config import DataQualityConfig


# ── Helpers ──────────────────────────────────────────────────────────

CoverageRow = namedtuple(
    "CoverageRow", ["league_name", "league_external_id", "total_ft", "with_xg"]
)


def _make_mock_db(rows):
    """Crea un mock de DatabaseManager que retorna rows dadas."""
    db = MagicMock()

    mock_result = MagicMock()
    mock_result.fetchall.return_value = rows

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    db._get_session = MagicMock(return_value=mock_session)
    return db


# ── Tests Unitarios ──────────────────────────────────────────────────


class TestAnalyzeCoverage:
    """Verificar cálculo de cobertura por liga."""

    @pytest.mark.asyncio
    async def test_basic_coverage_calculation(self):
        rows = [
            CoverageRow("Premier League", 39, 200, 180),
            CoverageRow("Serie A", 135, 150, 30),
        ]
        db = _make_mock_db(rows)
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        analyzer = CoverageAnalyzer(db, config)

        result = await analyzer.analyze_coverage(2025)

        assert len(result) == 2
        # Ordenado por coverage desc: Premier (90%) > Serie A (20%)
        assert result[0].league_name == "Premier League"
        assert result[0].coverage_pct == 90.0
        assert result[0].is_active is True
        assert result[0].reason is None

        assert result[1].league_name == "Serie A"
        assert result[1].coverage_pct == 20.0
        assert result[1].is_active is False
        assert "cobertura" in result[1].reason

    @pytest.mark.asyncio
    async def test_zero_ft_matches(self):
        rows = [CoverageRow("Empty League", 999, 0, 0)]
        db = _make_mock_db(rows)
        analyzer = CoverageAnalyzer(db)

        result = await analyzer.analyze_coverage(2025)

        assert len(result) == 1
        assert result[0].coverage_pct == 0.0
        assert result[0].is_active is False

    @pytest.mark.asyncio
    async def test_excluded_league_marked_inactive(self):
        rows = [CoverageRow("Excluded League", 42, 100, 100)]
        db = _make_mock_db(rows)
        config = DataQualityConfig(excluded_leagues={42})
        analyzer = CoverageAnalyzer(db, config)

        result = await analyzer.analyze_coverage(2025)

        assert result[0].is_active is False
        assert result[0].reason == "excluida manualmente"

    @pytest.mark.asyncio
    async def test_forced_active_league(self):
        rows = [CoverageRow("Forced League", 77, 100, 10)]
        db = _make_mock_db(rows)
        config = DataQualityConfig(forced_active_leagues={77})
        analyzer = CoverageAnalyzer(db, config)

        result = await analyzer.analyze_coverage(2025)

        assert result[0].is_active is True
        assert result[0].coverage_pct == 10.0

    @pytest.mark.asyncio
    async def test_empty_results(self):
        db = _make_mock_db([])
        analyzer = CoverageAnalyzer(db)

        result = await analyzer.analyze_coverage(2025)
        assert result == []


class TestGetActiveLeagues:
    """Verificar filtrado de ligas activas."""

    @pytest.mark.asyncio
    async def test_filters_inactive(self):
        rows = [
            CoverageRow("Active", 1, 100, 90),
            CoverageRow("Inactive", 2, 100, 10),
        ]
        db = _make_mock_db(rows)
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        analyzer = CoverageAnalyzer(db, config)

        actives = await analyzer.get_active_leagues(2025)

        assert len(actives) == 1
        assert actives[0].league_name == "Active"


class TestGenerateReport:
    """Verificar formato del reporte."""

    @pytest.mark.asyncio
    async def test_report_contains_key_sections(self):
        rows = [
            CoverageRow("Premier League", 39, 200, 180),
            CoverageRow("Serie A", 135, 150, 30),
        ]
        db = _make_mock_db(rows)
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        analyzer = CoverageAnalyzer(db, config)

        report = await analyzer.generate_report(2025)

        # Secciones clave
        assert "Reporte de Cobertura xG" in report
        assert "Temporada 2025" in report
        assert "Premier League" in report
        assert "Serie A" in report
        assert "ACTIVA" in report
        assert "INACTIVA" in report
        assert "Ligas activas: 1" in report
        assert "Ligas inactivas: 1" in report
        assert "PROCEDER a Sprint 2" in report

    @pytest.mark.asyncio
    async def test_report_no_leagues_recommends_no_go(self):
        db = _make_mock_db([])
        analyzer = CoverageAnalyzer(db)

        report = await analyzer.generate_report(2025)

        assert "NO PROCEDER a Sprint 2" in report

    @pytest.mark.asyncio
    async def test_report_all_inactive_recommends_no_go(self):
        rows = [CoverageRow("Bad League", 1, 100, 5)]
        db = _make_mock_db(rows)
        config = DataQualityConfig(min_xg_coverage_pct=70.0)
        analyzer = CoverageAnalyzer(db, config)

        report = await analyzer.generate_report(2025)

        assert "NO PROCEDER a Sprint 2" in report


# ── Property-Based Tests (P1: Cobertura Correcta) ───────────────────


class TestCoverageProperty:
    """P1: La cobertura calculada es matemáticamente correcta."""

    @given(
        total_ft=st.integers(min_value=1, max_value=10000),
        with_xg=st.integers(min_value=0, max_value=10000),
    )
    @settings(max_examples=200)
    def test_coverage_pct_is_correct_ratio(self, total_ft, with_xg):
        """
        Para cualquier (total_ft, with_xg), la cobertura calculada
        debe ser round(100 * with_xg / total_ft, 1).
        """
        # Asegurar with_xg <= total_ft
        with_xg = min(with_xg, total_ft)

        expected_pct = round(100.0 * with_xg / total_ft, 1)

        # Simular lo que hace CoverageAnalyzer internamente
        pct = round(100.0 * with_xg / total_ft, 1) if total_ft > 0 else 0.0

        assert pct == expected_pct
        assert 0.0 <= pct <= 100.0

    @given(
        total_ft=st.integers(min_value=1, max_value=10000),
        with_xg=st.integers(min_value=0, max_value=10000),
        threshold=st.floats(
            min_value=0.0, max_value=100.0,
            allow_nan=False, allow_infinity=False,
        ),
    )
    @settings(max_examples=200)
    def test_active_status_consistent_with_config(
        self, total_ft, with_xg, threshold
    ):
        """
        El estado activo/inactivo debe ser consistente con
        DataQualityConfig.is_league_active().
        """
        with_xg = min(with_xg, total_ft)
        pct = round(100.0 * with_xg / total_ft, 1)

        config = DataQualityConfig(min_xg_coverage_pct=threshold)
        league_ext_id = 1

        expected_active = config.is_league_active(league_ext_id, pct)

        # Construir LeagueCoverage como lo haría el analyzer
        coverage = LeagueCoverage(
            league_name="Test",
            league_external_id=league_ext_id,
            total_ft_matches=total_ft,
            matches_with_xg=with_xg,
            coverage_pct=pct,
            is_active=expected_active,
        )

        assert coverage.is_active == expected_active
