"""A4 — Devre kesici işlem açılmadan hemen önce yeniden kontrol edilir; run_cycle aynı anda iki kez çalışmaz."""
import asyncio

from helpers_ap import cand, open_trade


def _loss_during_scan(db, amount=-2000.0):
    def hook():
        tid = open_trade(db, symbol="XAUUSD", entry=3500.0, sl=3494.0, tp=3512.0, lot=0.5)
        db.close_trade(tid, exit_price=3460.0, pnl=amount, exit_reason="SL_HIT")
    return hook


def test_breaker_rechecked_before_each_trade(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020)]
    screener.scan_hook = _loss_during_scan(db)  # limit (-1500) tarama sırasında aşılır
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert res["trades_opened"] == 0
    assert any(b.get("reason") == "CIRCUIT" for b in res["blocked"])


def test_trade_opens_when_limit_not_reached(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020)]
    screener.scan_hook = _loss_during_scan(db, amount=-100.0)
    res = asyncio.run(engine.run_cycle())
    assert res["trades_opened"] == 1


def test_concurrent_run_cycle_returns_busy(ap):
    engine, db, screener, prices = ap
    screener.scan_delay = 0.2

    async def both():
        return await asyncio.gather(engine.run_cycle(), engine.run_cycle())

    r1, r2 = asyncio.run(both())
    statuses = sorted([r1["status"], r2["status"]])
    assert statuses.count("busy") == 1
