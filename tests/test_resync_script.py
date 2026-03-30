"""
Tests para XgResyncService (scripts/resync_real_xg.py).

Verifica que la query cambia según force=True/False.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.resync_real_xg import XgResyncService


def _make_mock_db_and_capture_sql():
    """Crea mock DB que captura el SQL ejecutado."""
    db = MagicMock()
    captured_sql = []

    mock_result = MagicMock()
    mock_result.fetchall.return_value = []

    async def mock_execute(sql, params=None):
        captured_sql.append(str(sql))
        return mock_result

    mock_session = AsyncMock()
    mock_session.execute = mock_execute
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    db._get_session = MagicMock(return_value=mock_session)
    return db, captured_sql


class TestGetMatchesToResync:
    """Verificar que la query cambia según force."""

    @pytest.mark.asyncio
    async def test_default_filters_null_xg(self):
        """Sin force, la query incluye AND m.home_xg IS NULL."""
        db, captured = _make_mock_db_and_capture_sql()
        api = MagicMock()
        service = XgResyncService(db, api, force=False)

        await service.get_matches_to_resync(batch_size=10)

        assert len(captured) == 1
        sql = captured[0]
        assert "home_xg IS NULL" in sql

    @pytest.mark.asyncio
    async def test_force_omits_null_filter(self):
        """Con force=True, la query NO incluye AND m.home_xg IS NULL."""
        db, captured = _make_mock_db_and_capture_sql()
        api = MagicMock()
        service = XgResyncService(db, api, force=True)

        await service.get_matches_to_resync(batch_size=10)

        assert len(captured) == 1
        sql = captured[0]
        assert "home_xg IS NULL" not in sql

    @pytest.mark.asyncio
    async def test_both_queries_have_ft_filter(self):
        """Ambas queries filtran por status = 'FT'."""
        for force_val in [True, False]:
            db, captured = _make_mock_db_and_capture_sql()
            api = MagicMock()
            service = XgResyncService(db, api, force=force_val)

            await service.get_matches_to_resync(batch_size=10)

            sql = captured[0]
            assert "status = 'FT'" in sql

    @pytest.mark.asyncio
    async def test_both_queries_join_mappings(self):
        """Ambas queries usan INNER JOIN match_external_mappings."""
        for force_val in [True, False]:
            db, captured = _make_mock_db_and_capture_sql()
            api = MagicMock()
            service = XgResyncService(db, api, force=force_val)

            await service.get_matches_to_resync(batch_size=10)

            sql = captured[0]
            assert "match_external_mappings" in sql
            assert "api_football" in sql


class TestXgResyncServiceInit:
    """Verificar constructor."""

    def test_default_force_false(self):
        db = MagicMock()
        api = MagicMock()
        service = XgResyncService(db, api)
        assert service.force is False

    def test_force_true(self):
        db = MagicMock()
        api = MagicMock()
        service = XgResyncService(db, api, force=True)
        assert service.force is True

    def test_dry_run_default_false(self):
        db = MagicMock()
        api = MagicMock()
        service = XgResyncService(db, api)
        assert service.dry_run is False
