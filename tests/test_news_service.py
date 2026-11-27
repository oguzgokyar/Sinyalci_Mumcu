"""A5 — Tek haber kaynağı: kokpit ve otopilot aynı takvim/bekçiyi kullanır; doğru eşleme ve bayatlık politikası."""
import asyncio
import json
from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient

from helpers_ap import FakeScreener, cand

UTC = timezone.utc


def _event(title="Core PCE Price Index m/m", country="USD", minutes_from_now=10, impact="High"):
    t = datetime.now(UTC) + timedelta(minutes=minutes_from_now)
    return {"title": title, "country": country, "date": t.isoformat(), "impact": impact,
            "forecast": "0.3%", "previous": "0.3%"}


def _service(tmp_path, events=None, last_sync=None):
    from src.ml.calendar_sync import CalendarSyncWorker
    from src.ml.news_service import NewsService
    cache = tmp_path / "cal.json"
    if events is not None:
        cache.write_text(json.dumps(events))
    svc = NewsService(worker=CalendarSyncWorker(cache_path=cache))
    if last_sync is not None:
        svc.worker.last_sync_time = last_sync
    return svc


def _engine(tmp_path, monkeypatch, svc, prices):
    import src.execution.autopilot_engine as ape
    import src.ingestion.live_feed as live_feed
    from src.execution.autopilot_engine import AutopilotEngine
    from src.storage.db_manager import DatabaseManager
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    monkeypatch.setattr(ape, "is_in_rollover_window", lambda dt=None: False)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    return AutopilotEngine(db=db, screener=FakeScreener(), news_service=svc), db


def _now_bar():
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0).isoformat()


def test_single_instance_shared_by_live_and_autopilot():
    import src.api.routes as routes
    assert routes.autopilot_engine.news_service is routes.live_engine.news_service
    assert routes.autopilot_engine.news_guard is routes.live_engine.news_guard


def test_autopilot_blocks_inside_pce_window(tmp_path, monkeypatch):
    prices = {"GBPUSD": 1.3100}
    svc = _service(tmp_path, events=[_event()], last_sync=datetime.now(UTC))
    engine, db = _engine(tmp_path, monkeypatch, svc, prices)
    engine.screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_now_bar())]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "NEWS_BLACKOUT"} in res["blocked"]


def test_trade_allowed_outside_window(tmp_path, monkeypatch):
    prices = {"GBPUSD": 1.3100}
    svc = _service(tmp_path, events=[_event(minutes_from_now=300)], last_sync=datetime.now(UTC))
    engine, db = _engine(tmp_path, monkeypatch, svc, prices)
    engine.screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_now_bar())]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 1


def test_stale_calendar_blocks_new_trades(tmp_path, monkeypatch):
    prices = {"GBPUSD": 1.3100}
    svc = _service(tmp_path, events=[], last_sync=datetime.now(UTC) - timedelta(hours=27))
    engine, db = _engine(tmp_path, monkeypatch, svc, prices)
    engine.screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_now_bar())]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "NEWS_FEED_STALE"} in res["blocked"]


def test_nas100_maps_to_usd():
    from src.ml.news_guard import symbol_currencies
    assert symbol_currencies("NAS100") == ["USD"]
    assert symbol_currencies("USTEC") == ["USD"]


def test_xau_maps_to_usd():
    from src.ml.news_guard import symbol_currencies
    assert symbol_currencies("XAUUSD") == ["XAU", "USD"]
    assert symbol_currencies("EURUSD") == ["EUR", "USD"]


def test_nas100_blocked_by_usd_event(tmp_path):
    svc = _service(tmp_path, events=[_event()], last_sync=datetime.now(UTC))
    assert svc.blocks_new_trade("NAS100") == "NEWS_BLACKOUT"


def test_periodic_sync_reloads_guard(tmp_path, monkeypatch):
    svc = _service(tmp_path, events=[], last_sync=datetime.now(UTC))
    assert svc.guard.events == []
    monkeypatch.setattr(svc.worker, "_fetch_from_network", lambda: [_event(title="NFP")])
    asyncio.run(svc.worker.sync_now(force=True))  # periyodik döngünün çağırdığı yol
    assert any(e.title == "NFP" for e in svc.guard.events)


def test_last_sync_from_cache_mtime(tmp_path):
    svc = _service(tmp_path, events=[_event()])
    assert svc.worker.last_sync_time is not None
    assert svc.is_stale() is False


def test_sync_interval_one_hour(tmp_path):
    svc = _service(tmp_path, events=[])
    assert svc.worker.sync_interval == timedelta(hours=1)


def test_news_status_schema():
    from src.api.main import create_app
    r = TestClient(create_app()).get("/api/v1/news/status")
    assert r.status_code == 200
    d = r.json()
    for k in ("source", "url", "last_sync", "last_error", "events_count", "coverage_from",
              "coverage_to", "stale", "next_high_impact", "blackouts", "shared_with_autopilot"):
        assert k in d
    assert d["shared_with_autopilot"] is True


def test_strategy_page_has_news_badge():
    from pathlib import Path
    html = (Path(__file__).resolve().parent.parent / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'id="news-source-badge"' in html
    assert "/api/v1/news/status" in html


def test_blackout_minutes_applied_from_settings(tmp_path):
    """Ayarlar sayfasındaki haber dakikaları tek bekçiye gerçekten uygulanır (önceden etkisizdi)."""
    svc = _service(tmp_path, events=[_event(minutes_from_now=50)])
    svc.worker.last_sync_time = datetime.now(UTC)
    assert svc.blocks_new_trade("EURUSD") is None              # varsayılan 45 dk: 50 dk sonraki haber dışarıda
    svc.apply_blackout_minutes(60, 15)
    assert svc.blocks_new_trade("EURUSD") == "NEWS_BLACKOUT"
    st = svc.status(["EURUSD"])
    assert (st["blackout_before_min"], st["blackout_after_min"]) == (60, 15)


def test_put_settings_updates_live_news_guard():
    from src.api.main import create_app
    from src.api import routes
    client = TestClient(create_app())
    s = client.get("/api/v1/settings").json()
    s["shields"]["news_blackout_before_min"] = 60
    try:
        assert client.put("/api/v1/settings", json=s).status_code == 200
        assert routes.news_service.guard.blackout_before == timedelta(minutes=60)
    finally:
        s["shields"]["news_blackout_before_min"] = 45
        client.put("/api/v1/settings", json=s)
    assert routes.news_service.guard.blackout_before == timedelta(minutes=45)
