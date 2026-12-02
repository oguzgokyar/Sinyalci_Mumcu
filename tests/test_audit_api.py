from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import src.api.routes as routes
import src.execution.autopilot_engine as ape
import src.ingestion.live_feed as live_feed
from src.api.main import create_app
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager
from tests.helpers_ap import FakeScreener, cand


@pytest.fixture
def audit_api(tmp_path, monkeypatch):
    t0 = datetime(2026, 11, 30, 12, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(ape, "_utcnow", lambda: t0)
    monkeypatch.setattr(ape, "is_in_rollover_window", lambda dt=None: False)
    prices = {"GBPUSD": 1.3100}
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    screener = FakeScreener()
    screener.next_candidates = [cand("GBPUSD", setup="BUY", score=85, price=1.3100, atr14=0.0020, bar_time=t0.isoformat())]
    engine = AutopilotEngine(db=db, screener=screener)
    engine.live_engine = None
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: None)
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)
    monkeypatch.setattr(routes, "screener_engine", screener)
    return TestClient(create_app()), db, engine, prices


def test_scan_now_and_logs_api_endpoints(audit_api):
    client, db, engine, prices = audit_api
    r = client.post("/api/v1/autopilot/scan-now").json()
    assert r["status"] == "success"

    logs = client.get("/api/v1/logs?category=SCAN&limit=20").json()
    assert logs["total"] >= 1
    assert any(x["event_type"] == "MANUAL_SCAN" for x in logs["items"])

    csv_resp = client.get("/api/v1/logs/export?format=csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "MANUAL_SCAN" in csv_resp.text


def test_signal_timeline_endpoint(audit_api):
    client, db, engine, prices = audit_api
    sid = db.record_signal("GBPUSD", "BUY", 1.3100, 1.3080, 1.3140, 1.3180, 85, "test", signal_uid="#SIG-GBP-TL1")
    db.insert_audit_event("SIGNAL", "SIGNAL_CREATED", "Oluştu", symbol="GBPUSD", signal_uid="#SIG-GBP-TL1")
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "ok"

    tl = client.get("/api/v1/logs/timeline/%23SIG-GBP-TL1").json()
    types = [x["event_type"] for x in tl["items"]]
    assert "SIGNAL_CREATED" in types
    assert "SIGNAL_EXECUTED" in types
    assert "TRADE_OPENED" in types
