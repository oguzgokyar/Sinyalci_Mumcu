"""A6 — Acil kapatma ve kasa sıfırlama gerçek canlı fiyat ve PnL ile kaydedilir."""
import pytest
from fastapi.testclient import TestClient

from helpers_ap import open_trade


def test_panic_close_records_live_pnl(ap):
    engine, db, _, prices = ap
    tid = open_trade(db, entry=1.3100)
    prices["GBPUSD"] = 1.3110
    res = engine.close_all("PANIC_CLOSE")
    t = db.get_closed_trades(limit=1)[0]
    assert t["id"] == tid
    assert t["exit_reason"] == "PANIC_CLOSE"
    assert t["exit_price"] == pytest.approx(1.3110)
    assert t["pnl"] == pytest.approx(100.0)
    assert res["closed"] == 1


def test_panic_close_without_price_marks_noprice(ap):
    engine, db, _, prices = ap
    open_trade(db, entry=1.3100)
    engine.close_all("PANIC_CLOSE")
    t = db.get_closed_trades(limit=1)[0]
    assert t["exit_reason"] == "PANIC_CLOSE_NOPRICE"
    assert t["exit_price"] == pytest.approx(1.3100)
    assert t["pnl"] == 0.0


def test_panic_close_starts_cooldown(ap):
    engine, db, _, prices = ap
    open_trade(db)
    prices["GBPUSD"] = 1.3090
    engine.close_all("PANIC_CLOSE")
    assert engine.is_in_cooldown("GBPUSD")


def test_wallet_reset_records_live_pnl(ap):
    engine, db, _, prices = ap
    open_trade(db, direction="SELL", entry=1.3100, sl=1.3120, tp=1.3060)
    prices["GBPUSD"] = 1.3120
    engine.reset_wallet(50000.0)
    t = db.get_closed_trades(limit=1)[0]
    assert t["exit_reason"] == "WALLET_RESET"
    assert t["pnl"] == pytest.approx(-200.0)


def test_panic_route_uses_live_pnl(ap, monkeypatch):
    import src.api.routes as routes
    from src.api.main import create_app
    engine, db, _, prices = ap
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)
    open_trade(db, entry=1.3100)
    prices["GBPUSD"] = 1.3105
    r = TestClient(create_app()).post("/api/v1/control/panic_close")
    assert r.status_code == 200
    t = db.get_closed_trades(limit=1)[0]
    assert t["exit_reason"] == "PANIC_CLOSE"
    assert t["pnl"] == pytest.approx(50.0)
