"""A2 — İşlem canlı mid ile açılır; bayat/kaymış OHLC verisiyle işlem açılmaz."""
import asyncio
from datetime import datetime, timezone, timedelta

import pytest

from helpers_ap import cand


def _now_bar():
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


def test_entry_uses_live_mid_not_candidate_price(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.31040
    screener.next_candidates = [cand(price=1.31000, atr14=0.0020, bar_time=_now_bar())]
    asyncio.run(engine.run_cycle())
    t = db.get_open_trades()[0]
    assert t["entry_price"] == pytest.approx(1.31040)


def test_sl_tp_from_live_entry(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.31040
    screener.next_candidates = [cand(price=1.31000, atr14=0.0020, bar_time=_now_bar())]
    asyncio.run(engine.run_cycle())
    t = db.get_open_trades()[0]
    # SMC v2: SL yapıdan (adayın OB ötesi seviyesi, 1.3080), giriş ve TP canlı fiyattan (2R)
    assert t["stop_loss"] == pytest.approx(1.3080)
    assert t["take_profit"] == pytest.approx(1.31040 + 2 * (1.31040 - 1.3080))


def test_gbp_20251125_drift_rejected(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.30870  # canlı
    screener.next_candidates = [cand(setup="SELL", price=1.30632, atr14=0.0019, bar_time=_now_bar())]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert db.get_signals(status="ACTIVE") == [] and db.get_signals(status="EXECUTED") == []
    assert {"symbol": "GBPUSD", "reason": "FEED_DRIFT"} in res["blocked"]


def test_stale_bar_rejected(ap, monkeypatch):
    import src.execution.autopilot_engine as ape
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    now = datetime.now(timezone.utc).replace(minute=30)
    monkeypatch.setattr(ape, "_utcnow", lambda: now)
    old = (now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)).isoformat()
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=old)]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "FEED_STALE"} in res["blocked"]


def test_bar_grace_first_minutes(ap, monkeypatch):
    import src.execution.autopilot_engine as ape
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    now = datetime.now(timezone.utc).replace(minute=2, second=0, microsecond=0)
    monkeypatch.setattr(ape, "_utcnow", lambda: now)
    prev_bar = (now.replace(minute=0) - timedelta(hours=1)).isoformat()
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=prev_bar)]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 1


def test_no_live_price_rejected(ap):
    engine, db, screener, prices = ap
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_now_bar())]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "NO_LIVE_PRICE"} in res["blocked"]


def test_candidate_carries_atr_and_bar_time():
    from src.execution.screener_engine import ScreenerCandidate
    fields = ScreenerCandidate.model_fields
    assert "atr14" in fields and "bar_time" in fields and "drift_atr" in fields and "feed_stale" in fields
