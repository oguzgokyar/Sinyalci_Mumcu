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


def _h4(bars):
    """Aynı mum dizisini H4 olarak kullanmak için 4 saat geri kaydır (hepsi `now` anında kapanmış olsun)."""
    from datetime import timedelta as td
    return [x.model_copy(update={"timestamp": x.timestamp - td(hours=4)}) for x in bars]


def test_candidate_carries_smc_v2_zone_fields():
    """Bölge başına tek işlem anahtarı (zone_key) SMC v2 kurulumunun OB'sinden gelir; FVG ve SL de adayda."""
    from datetime import timedelta as td
    import src.execution.screener_engine as se
    from src.smc import v2
    from test_smc_v2 import BULL, mk, T0 as T1
    b = mk(BULL)
    p = v2.Params(min_h1_bars=5, min_h4_bars=5)
    c = se.score_symbol("GBPUSD", b + [b[-1].model_copy(update={"timestamp": b[-1].timestamp + td(hours=1),
                                                                "close": 1.003, "low": 1.003})],
                        _h4(b), T1 + td(hours=10, minutes=30), p)
    assert c.block is None and c.setup == "BUY" and c.score == 100
    assert (c.ob_top, c.ob_bottom, c.ob_created_at) == (1.000, 0.990, (T1 + td(hours=5)).isoformat())
    assert (c.fvg_bottom, c.fvg_top) == (1.000, 1.004) and c.sl < c.ob_bottom


def test_candidate_without_setup_has_no_zone():
    import src.execution.screener_engine as se
    from src.smc import v2
    from test_smc_v2 import BULL, mk, mirror, T0 as T1
    from datetime import timedelta as td
    b = mk(BULL)
    c = se.score_symbol("GBPUSD", b, _h4(mk(mirror(BULL))), T1 + td(hours=10), v2.Params(min_h1_bars=5, min_h4_bars=5))
    assert c.block == "NO_ZONE" and c.setup == "NONE" and c.ob_top is None and c.sl is None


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
