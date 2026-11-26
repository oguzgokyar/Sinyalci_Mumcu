"""A7 — OB geçersizliği (gövde kapanışı) ve bölge başına tek işlem."""
import asyncio
import json
from datetime import datetime, timezone, timedelta

import polars as pl

from helpers_ap import cand
from src.common.types import Direction, OHLCVBar, OrderBlock, TimeFrame
from src.smc.structure_engine import detect_structure_and_obs, detect_swings

T0 = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)


def _df(rows):
    return pl.DataFrame({
        "timestamp": [T0 + timedelta(hours=i) for i in range(len(rows))],
        "open": [r[0] for r in rows], "high": [r[1] for r in rows],
        "low": [r[2] for r in rows], "close": [r[3] for r in rows],
        "volume": [100.0] * len(rows),
    })


BASE = [
    (10.0, 11.0, 9.0, 10.0),
    (10.0, 12.0, 10.0, 11.5),   # swing high 12
    (11.5, 11.6, 10.5, 10.8),
    (10.8, 11.0, 9.5, 9.8),     # OB mumu (en düşük dip) 9.5-11.0
    (9.8, 12.5, 9.7, 12.4),     # 12 üstünde gövde kapanışı -> boğa kırılımı
    (12.4, 12.6, 11.0, 11.2),
]


def _bull_obs(rows):
    df = _df(rows)
    swings = detect_swings(df, symbol="X", timeframe=TimeFrame.H1, window=1)
    _, obs = detect_structure_and_obs(df, swings, symbol="X", timeframe=TimeFrame.H1)
    return [o for o in obs if o.direction == Direction.BULLISH]


def test_ob_invalidated_on_body_close_beyond_distal():
    ob = _bull_obs(BASE + [(11.2, 11.3, 9.0, 9.2)])[0]
    assert ob.bottom == 9.5
    assert ob.invalidated is True


def test_wick_beyond_distal_does_not_invalidate():
    ob = _bull_obs(BASE + [(11.2, 11.3, 9.0, 9.8)])[0]
    assert ob.invalidated is False


def test_flags_not_hardcoded_true():
    ob = _bull_obs(BASE)[0]
    assert ob.has_swept_liquidity is False and ob.is_extreme is False


def _screen_with_ob(monkeypatch, invalidated):
    import src.execution.screener_engine as se
    bars = []
    for i in range(50):
        c = 1.0000 + i * 0.0010
        bars.append(OHLCVBar(symbol="GBPUSD", timeframe=TimeFrame.H1, timestamp=T0 + timedelta(hours=i),
                             open=c - 0.0004, high=c + 0.0005, low=c - 0.0006, close=c, volume=100.0))
    last = bars[-1]
    ob = OrderBlock(symbol="GBPUSD", timeframe=TimeFrame.H1, direction=Direction.BULLISH,
                    top=last.low + 0.0002, bottom=last.low - 0.0010, open_price=last.low, close_price=last.low - 0.0005,
                    created_at=T0 + timedelta(hours=40), invalidated=invalidated)
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: bars)
    monkeypatch.setattr(se, "detect_structure_and_obs", lambda *a, **k: ([], [ob]))
    return se.ScreenerEngine(watchlist=["GBPUSD"]).analyze_symbol("GBPUSD"), ob


def test_valid_ob_tap_gets_points_and_zone_fields(monkeypatch):
    c, ob = _screen_with_ob(monkeypatch, invalidated=False)
    assert "Order Block" in c.reason
    assert c.ob_top == ob.top and c.ob_bottom == ob.bottom
    assert c.ob_created_at == ob.created_at.isoformat()


def test_invalidated_ob_gets_no_tap_points(monkeypatch):
    c, _ = _screen_with_ob(monkeypatch, invalidated=True)
    assert "Order Block" not in c.reason
    assert c.ob_top is None


def _zone_cand(**kw):
    now_bar = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()
    return cand(price=1.3100, atr14=0.0020, bar_time=now_bar, ob_top=1.3105, ob_bottom=1.3090,
                ob_created_at="2026-11-25T11:00:00+00:00", **kw)


def test_zone_traded_once(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [_zone_cand()]
    asyncio.run(engine.run_cycle())
    tid = db.get_open_trades()[0]["id"]
    db.close_trade(tid, exit_price=1.3080, pnl=-200.0, exit_reason="SL_HIT")
    engine.clear_symbol_cooldown()
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "ZONE_USED"} in res["blocked"]


def test_other_zone_still_allowed(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [_zone_cand()]
    asyncio.run(engine.run_cycle())
    db.close_trade(db.get_open_trades()[0]["id"], exit_price=1.3080, pnl=-200.0, exit_reason="SL_HIT")
    engine.clear_symbol_cooldown()
    c2 = _zone_cand()
    c2.ob_created_at = "2026-11-25T15:00:00+00:00"
    screener.next_candidates = [c2]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 1


def test_traded_zones_expire(ap):
    from src.execution.autopilot_engine import AutopilotEngine, TRADED_ZONES_KV_KEY
    engine, db, screener, prices = ap
    c = _zone_cand()
    key = engine.zone_key(c)
    old = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    db.set_kv(TRADED_ZONES_KV_KEY, json.dumps({key: old}))
    engine2 = AutopilotEngine(db=db, screener=screener)
    assert key not in engine2.traded_zones
