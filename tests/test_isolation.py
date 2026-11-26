"""A1 — Testler canlı veritabanına, ayar dosyasına ve takvim önbelleğine asla dokunmamalı."""
import os
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LIVE_DB = (PROJECT_ROOT / "data" / "sinyalci.db").resolve()
LIVE_SETTINGS = (PROJECT_ROOT / "config" / "app_settings.json").resolve()
LIVE_CALENDAR = (PROJECT_ROOT / "data" / "cache" / "economic_calendar.json").resolve()


def _snapshot(path: Path):
    if not path.exists():
        return None
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        trades = conn.execute("select count(*), coalesce(max(id),0) from trades").fetchone()
        closed = conn.execute("select count(*) from trades where status='CLOSED'").fetchone()[0]
        return trades, closed
    finally:
        conn.close()


def test_routes_db_is_not_live_db():
    import src.api.routes as routes
    assert Path(routes.db.sqlite_path).resolve() != LIVE_DB


def test_settings_file_is_not_live():
    from src.common import settings_manager
    assert Path(settings_manager.SETTINGS_FILE).resolve() != LIVE_SETTINGS


def test_calendar_cache_is_not_live():
    from src.ml import calendar_sync
    assert Path(calendar_sync.CACHE_FILE).resolve() != LIVE_CALENDAR


def test_panic_close_in_tests_does_not_touch_live_db():
    from src.api.main import create_app
    before = _snapshot(LIVE_DB)
    client = TestClient(create_app())
    assert client.post("/api/v1/control/panic_close").status_code == 200
    assert _snapshot(LIVE_DB) == before


def test_guard_refuses_live_db_under_pytest():
    from src.common.config import assert_not_live_db_under_pytest
    import pytest
    with pytest.raises(RuntimeError):
        assert_not_live_db_under_pytest(str(LIVE_DB))
    assert_not_live_db_under_pytest(os.path.join(os.environ.get("SINYALCI_TEST_TMP", "/tmp"), "x.db"))
