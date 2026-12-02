"""Sinyal yaşam döngüsü API testleri — gerçek data/sinyalci.db'ye dokunmaz."""
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

import src.api.routes as routes
import src.ingestion.live_feed as live_feed
from src.api.main import create_app
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager


@pytest.fixture
def api(tmp_path, monkeypatch):
    prices = {}
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    engine = AutopilotEngine(db=db, screener=routes.screener_engine)
    engine.live_engine = None
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: None)  # takvim saatine bağlı olmasın
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)
    return TestClient(create_app()), db, engine, prices


def _sig(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3080, tp1=1.3140, expires_in_min=30):
    exp = (datetime.now(timezone.utc) + timedelta(minutes=expires_in_min)).isoformat()
    return db.record_signal(symbol=symbol, direction=direction, entry_price=entry, stop_loss=sl,
                            take_profit_1=tp1, take_profit_2=tp1 + (tp1 - entry), score=80,
                            reason="t", expires_at=exp)


# ---------- Faz 0.3: elle uygulama ----------

def test_manual_execute_uses_live_price(api):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3103
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "ok"
    trade = db.get_open_trades()[0]
    assert trade["entry_price"] == pytest.approx(1.3103)
    assert trade["stop_loss"] == pytest.approx(1.3080)   # mutlak seviye korunur
    assert trade["take_profit"] == pytest.approx(1.3140)
    assert db.get_signal(sid)["status"] == "EXECUTED"


def test_manual_execute_rejects_invalid(api):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3110  # +0.5R
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "error"
    assert r["code"] == "SIGNAL_INVALID"
    assert r["reason"] == "PRICE_DRIFT"
    assert db.get_open_trades() == []
    sig = db.get_signal(sid)
    assert sig["status"] == "EXPIRED"
    assert sig["invalidation_reason"] == "PRICE_DRIFT"


def test_manual_execute_warn_policy(api):
    client, db, engine, prices = api
    engine.signal_cfg = engine.signal_cfg.model_copy(update={"manual_execute_policy": "warn"})
    sid = _sig(db)
    prices["GBPUSD"] = 1.3110
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "confirm_required"
    assert r["reason"] == "PRICE_DRIFT"
    assert db.get_signal(sid)["status"] == "ACTIVE"
    r2 = client.post(f"/api/v1/signals/{sid}/execute?force=true").json()
    assert r2["status"] == "ok"
    assert db.get_open_trades()[0]["entry_price"] == pytest.approx(1.3110)


def test_manual_execute_rejects_non_active(api):
    client, db, engine, prices = api
    sid = _sig(db)
    db.expire_signal(sid, "TTL_EXPIRED")
    prices["GBPUSD"] = 1.3100
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["code"] == "SIGNAL_NOT_ACTIVE"


def test_manual_execute_requires_live_price(api):
    client, db, engine, prices = api
    sid = _sig(db)  # fiyat yok
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["code"] == "NO_LIVE_PRICE"
    assert db.get_signal(sid)["status"] == "ACTIVE"
    assert db.get_open_trades() == []


# ---------- Faz 3.1: /signals alanları ----------

def test_signals_expose_lifecycle_fields(api):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3102
    data = client.get("/api/v1/signals?status=ACTIVE").json()
    s = next(x for x in data["signals"] if x["id"] == sid)
    assert s["valid"] is True
    assert 0 < s["remaining_sec"] <= 30 * 60
    assert s["drift_r"] == pytest.approx(0.1)
    assert s["live_price"] == pytest.approx(1.3102)
    assert s["ttl_min"] == 60
    assert s["expires_at"]


def test_closed_filter_includes_expired_with_label(api):
    client, db, engine, prices = api
    sid = _sig(db)
    db.expire_signal(sid, "PRICE_DRIFT")
    data = client.get("/api/v1/signals?status=CLOSED").json()
    s = next(x for x in data["signals"] if x["id"] == sid)
    assert s["status"] == "EXPIRED"
    assert s["invalidation_label"] == "Fiyat kaçtı"


# ---------- Faz 2.2 / 3.2: ayar ve istatistik uç noktaları ----------

def test_lifecycle_config_get_returns_defaults(api):
    client, *_ = api
    cfg = client.get("/api/v1/signals/lifecycle/config").json()
    assert cfg["ttl_min_by_symbol"]["XAUUSD"] == 15
    assert cfg["max_drift_r"] == 0.25


def test_lifecycle_config_put_applies_immediately(api):
    client, db, engine, prices = api
    cfg = client.get("/api/v1/signals/lifecycle/config").json()
    cfg["ttl_min_by_symbol"]["XAUUSD"] = 30
    r = client.put("/api/v1/signals/lifecycle/config", json=cfg)
    assert r.status_code == 200
    assert engine.signal_cfg.ttl_min_by_symbol["XAUUSD"] == 30
    assert '"XAUUSD":30' in db.get_kv("signal_lifecycle_config").replace(" ", "")


def test_lifecycle_config_rejects_invalid(api):
    client, db, engine, prices = api
    cfg = client.get("/api/v1/signals/lifecycle/config").json()
    cfg["ttl_min_by_symbol"]["XAUUSD"] = 1
    r = client.put("/api/v1/signals/lifecycle/config", json=cfg)
    assert r.status_code == 422
    assert engine.signal_cfg.ttl_min_by_symbol["XAUUSD"] == 15


def test_lifecycle_endpoint_returns_config_and_stats(api):
    client, db, engine, prices = api
    a = _sig(db, symbol="XAUUSD", entry=3550, sl=3544, tp1=3562)
    db.expire_signal(a, "PRICE_DRIFT")
    data = client.get("/api/v1/signals/lifecycle").json()
    assert data["config"]["ttl_min_by_symbol"]["XAUUSD"] == 15
    assert data["stats_7d"]["by_reason"]["PRICE_DRIFT"] == 1
    assert data["reason_labels"]["TTL_EXPIRED"] == "Süre doldu"
    syms = {p["symbol"]: p for p in data["per_symbol"]}
    assert syms["XAUUSD"]["ttl_min"] == 15


# ---------- Faz 5.1: Bilgi Bankası ----------

def test_knowledge_has_signal_lifecycle_section(api):
    client, *_ = api
    data = client.get("/api/v1/knowledge").json()
    sec = next(s for s in data["sections"] if s["id"] == "signal_lifecycle")
    assert len(sec["items"]) == 8
    assert any(i.get("tunable") for i in sec["items"])
    terms = [i["term"] for i in sec["items"]]
    assert "Sinyal Yaşam Süresi (TTL)" in terms
    assert "Fiyat Kayması (R)" in terms


def test_knowledge_reflects_current_ttl(api):
    client, db, engine, prices = api
    cfg = client.get("/api/v1/signals/lifecycle/config").json()
    cfg["ttl_min_by_symbol"]["XAUUSD"] = 30
    cfg["max_drift_r"] = 0.4
    client.put("/api/v1/signals/lifecycle/config", json=cfg)
    data = client.get("/api/v1/knowledge").json()
    text = str(next(s for s in data["sections"] if s["id"] == "signal_lifecycle"))
    assert "XAUUSD 30 dk" in text
    assert "0.4R" in text


# ---------- Tek karar zinciri (INVARIANT 8): elle uygulama otopilotun kalkan ve kilitlerinden geçer ----------

def test_manual_execute_blocked_by_circuit(api, monkeypatch):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    monkeypatch.setattr(engine, "_is_locked_now", lambda: True)
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "error" and r["code"] == "CIRCUIT" and r["label"]
    assert db.get_open_trades() == [] and db.get_signal(sid)["status"] == "ACTIVE"


def test_manual_execute_blocked_when_symbol_open(api):
    client, db, engine, prices = api
    from helpers_ap import open_trade
    open_trade(db, symbol="GBPUSD")
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["code"] == "SYMBOL_OPEN" and len(db.get_open_trades()) == 1


def test_manual_execute_blocked_by_news(api, monkeypatch):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: "NEWS_BLACKOUT")
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["code"] == "NEWS_BLACKOUT" and db.get_open_trades() == []


def test_manual_execute_works_when_autopilot_off(api):
    client, db, engine, prices = api
    engine.toggle_autopilot(False)
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    assert client.post(f"/api/v1/signals/{sid}/execute").json()["status"] == "ok"


# ---------- Elle uygulama: bölge başına tek işlem (otopilotla aynı ZONE_USED kuralı) ----------

ZKEY = "GBPUSD|BUY|2026-11-25T08:00:00+00:00|1.311|1.309"


def _zone_sig(db):
    exp = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    return db.record_signal(symbol="GBPUSD", direction="BUY", entry_price=1.3100, stop_loss=1.3080,
                            take_profit_1=1.3140, take_profit_2=1.3180, score=85, reason="t",
                            expires_at=exp, zone_key=ZKEY)


def test_manual_execute_blocks_used_zone(api):
    client, db, engine, prices = api
    sid = _zone_sig(db)
    engine._mark_zone_traded(ZKEY)
    prices["GBPUSD"] = 1.3101
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "error" and r["code"] == "ZONE_USED"
    assert db.get_open_trades() == []
    assert db.get_signal(sid)["status"] == "ACTIVE"


def test_manual_execute_marks_zone_traded(api):
    client, db, engine, prices = api
    sid = _zone_sig(db)
    prices["GBPUSD"] = 1.3101
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "ok"
    assert ZKEY in engine.traded_zones


def test_manual_execute_without_zone_key_still_works(api):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    assert client.post(f"/api/v1/signals/{sid}/execute").json()["status"] == "ok"
    assert engine.traded_zones == {} or all("GBPUSD" not in k for k in engine.traded_zones)
