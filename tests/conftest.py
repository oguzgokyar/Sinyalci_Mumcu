"""Test oturumu izolasyonu (A1).

Bu modül, test modülleri `src` paketini import etmeden önce yüklenir. Canlı
`data/sinyalci.db`, `config/app_settings.json` ve takvim önbelleği yerine geçici
dizindeki kopyaların kullanılmasını sağlar. Böylece testler canlı açık işlemleri
kapatamaz veya canlı ayarları değiştiremez.
"""
import os
import shutil
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="sinyalci_test_"))

os.environ["SINYALCI_TEST_TMP"] = str(_TMP)
os.environ["SINYALCI_SQLITE_PATH"] = str(_TMP / "sinyalci_test.db")
os.environ["SINYALCI_DUCKDB_PATH"] = str(_TMP / "analytics_test.duckdb")
os.environ["SINYALCI_MARKET_DIR"] = str(_TMP / "market")
os.environ["SINYALCI_BT_DUCKDB"] = str(_TMP / "backtest_test.duckdb")
os.environ["SINYALCI_JOURNAL_DIR"] = str(_TMP / "journal")
os.environ["SINYALCI_NEWS_ARCHIVE_DIR"] = str(_TMP / "news_archive")
os.environ["SINYALCI_BT_EXPERIMENTS_DIR"] = str(_TMP / "bt_experiments")
os.environ["SINYALCI_BT_JOBS_DIR"] = str(_TMP / "bt_jobs")
os.environ["SINYALCI_CALENDAR_HISTORY_DIR"] = str(_TMP / "calendar_history")
os.environ["SINYALCI_NOTES_DIR"] = str(_TMP / "notes")
# Giriş sistemi: mevcut testler açık rotaları varsayar → kapalı; auth testleri kendi env'ini açar.
os.environ["SINYALCI_AUTH_MODE"] = "off"
os.environ["SINYALCI_AUTH_DB"] = str(_TMP / "auth_test.db")
os.environ["SINYALCI_SESSION_SECRET_FILE"] = str(_TMP / "auth_secret")
os.environ["SINYALCI_GEOIP_DB"] = str(_TMP / "no_geoip.mmdb")
os.environ["SINYALCI_CORS_ORIGINS"] = "https://fvg.atolyehanem.com"

_settings_src = _ROOT / "config" / "app_settings.json"
_settings_tmp = _TMP / "app_settings.json"
if _settings_src.exists():
    shutil.copy(_settings_src, _settings_tmp)
os.environ["SINYALCI_SETTINGS_FILE"] = str(_settings_tmp)

_cal_src = _ROOT / "data" / "cache" / "economic_calendar.json"
_cal_tmp = _TMP / "cache" / "economic_calendar.json"
_cal_tmp.parent.mkdir(parents=True, exist_ok=True)
if _cal_src.exists():
    shutil.copy(_cal_src, _cal_tmp)
os.environ["SINYALCI_CALENDAR_CACHE"] = str(_cal_tmp)


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)


import pytest  # noqa: E402


@pytest.fixture
def ap(tmp_path, monkeypatch):
    """Geçici DB + sahte screener + sözlükle beslenen canlı fiyat (ağ yok)."""
    import src.execution.autopilot_engine as ape
    import src.ingestion.live_feed as live_feed
    from src.execution.autopilot_engine import AutopilotEngine
    from src.storage.db_manager import DatabaseManager
    from helpers_ap import FakeScreener

    prices = {}
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    monkeypatch.setattr(ape, "is_in_rollover_window", lambda dt=None: False)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    screener = FakeScreener()
    engine = AutopilotEngine(db=db, screener=screener)
    monkeypatch.setattr(engine.news_guard, "is_in_blackout", lambda *a, **k: False)
    monkeypatch.setattr(engine.news_service, "is_stale", lambda *a, **k: False)
    return engine, db, screener, prices
