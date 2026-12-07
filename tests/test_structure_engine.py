import pytest
from datetime import datetime, timezone, timedelta
import polars as pl
from src.common.types import TimeFrame, Direction
from src.smc.structure_engine import detect_swings, detect_structure_and_obs


def create_trend_bars():
    # Construct a series of bars:
    # Swing High at index 2 (price 1.0600)
    # Swing Low at index 4 (price 1.0500)
    # Break of Structure (BOS) by body close at index 6 (close 1.0620 > 1.0600)
    # Candle 5 was the down-candle before the break -> Order Block!
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    data = {
        "timestamp": [start + timedelta(hours=i) for i in range(8)],
        "open":  [1.0520, 1.0550, 1.0580, 1.0540, 1.0510, 1.0500, 1.0570, 1.0610],
        "high":  [1.0540, 1.0590, 1.0600, 1.0560, 1.0520, 1.0530, 1.0630, 1.0640],
        "low":   [1.0510, 1.0530, 1.0560, 1.0510, 1.0490, 1.0495, 1.0560, 1.0600],
        "close": [1.0530, 1.0580, 1.0570, 1.0520, 1.0500, 1.0520, 1.0620, 1.0630],
        "volume": [100.0, 120.0, 150.0, 110.0, 130.0, 200.0, 450.0, 300.0]
    }
    return pl.DataFrame(data)


def test_detect_swings():
    df = create_trend_bars()
    swings = detect_swings(df, symbol="EURUSD", timeframe=TimeFrame.H1, window=1)
    
    assert len(swings) >= 2
    # Verify we detected swing high and low
    highs = [s for s in swings if s.direction == Direction.BEARISH]  # Swing High
    lows = [s for s in swings if s.direction == Direction.BULLISH]   # Swing Low
    assert len(highs) >= 1
    assert len(lows) >= 1
    assert highs[0].price == 1.0600
    assert lows[0].price == 1.0490


def test_detect_bos_and_order_block():
    df = create_trend_bars()
    swings = detect_swings(df, symbol="EURUSD", timeframe=TimeFrame.H1, window=1)
    events, obs = detect_structure_and_obs(df, swings, symbol="EURUSD", timeframe=TimeFrame.H1)

    # We should have a Bullish BOS at index 6
    bos_events = [e for e in events if e["type"] == "BOS" and e["direction"] == Direction.BULLISH]
    assert len(bos_events) == 1
    assert bos_events[0]["broken_price"] == 1.0600

    # Order block should be the down-candle before break (candle 4 or 5)
    assert len(obs) >= 1
    ob = obs[0]
    assert ob.direction == Direction.BULLISH
    assert ob.bottom <= 1.0500
    assert ob.mean_threshold > 0.0


def test_swing_not_broken_before_confirmation_and_prefix_equivalent():
    # Swing High at index 2 (1.0600, window=1 -> confirmed at index 3).
    # Bar 3 cannot break swing 2 using lookahead; break at bar 4 (> 2 + 1) IS valid.
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    rows = [
        (1.050, 1.052, 1.049, 1.051),  # 0
        (1.051, 1.056, 1.050, 1.055),  # 1
        (1.055, 1.060, 1.054, 1.057),  # 2: swing high 1.060 (confirmed after bar 3 closes)
        (1.057, 1.058, 1.052, 1.053),  # 3: right bar confirming swing 2
        (1.053, 1.064, 1.052, 1.063),  # 4: valid break (> 2 + 1)
    ]
    df = pl.DataFrame({
        "timestamp": [start + timedelta(hours=i) for i in range(len(rows))],
        "open": [r[0] for r in rows], "high": [r[1] for r in rows],
        "low": [r[2] for r in rows], "close": [r[3] for r in rows],
        "volume": [100.0] * len(rows),
    })
    full_sw = detect_swings(df, "EURUSD", TimeFrame.H1, window=1)
    full_ev, _ = detect_structure_and_obs(df, full_sw, "EURUSD", TimeFrame.H1, window=1)
    # Prefix at bar 3 (t=3): bar 2 swing becomes confirmed at t=3, so bar 3 itself cannot break it
    df3 = df.slice(0, 4)
    sw3 = detect_swings(df3, "EURUSD", TimeFrame.H1, window=1)
    ev3, _ = detect_structure_and_obs(df3, sw3, "EURUSD", TimeFrame.H1, window=1)
    assert [e for e in full_ev if e["bar_index"] <= 3] == ev3

    # Test with bar 3 closing above 1.060: bar 2 isn't even a swing, and if passed precomputed swings it must not trigger at i=3
    ev_no_lookahead, _ = detect_structure_and_obs(df.slice(0, 4), full_sw, "EURUSD", TimeFrame.H1, window=1)
    assert ev_no_lookahead == []


def test_is_swept_only_on_wick_sweep_not_body_break_and_initial_bear_is_bos():
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    # Swing Low at bar 1 (1.040), confirmed at bar 2.
    # Bar 3: wick sweep below 1.040 (low=1.038, close=1.042) -> is_swept=True, NO break event
    # Bar 4: body break below 1.040 (close=1.037) -> initial break must be BOS (not CHoCH!)
    rows = [
        (1.050, 1.052, 1.045, 1.046),  # 0
        (1.046, 1.048, 1.040, 1.045),  # 1: swing low 1.040
        (1.045, 1.049, 1.042, 1.047),  # 2: confirms swing low 1
        (1.047, 1.048, 1.038, 1.042),  # 3: wick sweep of 1.040
        (1.042, 1.043, 1.036, 1.037),  # 4: body break below 1.040 (first break -> BOS)
    ]
    df = pl.DataFrame({
        "timestamp": [start + timedelta(hours=i) for i in range(len(rows))],
        "open": [r[0] for r in rows], "high": [r[1] for r in rows],
        "low": [r[2] for r in rows], "close": [r[3] for r in rows],
        "volume": [100.0] * len(rows),
    })
    sw = detect_swings(df, "EURUSD", TimeFrame.H1, window=1)
    ev, _ = detect_structure_and_obs(df, sw, "EURUSD", TimeFrame.H1, window=1)
    assert len(ev) == 1
    assert ev[0]["type"] == "BOS" and ev[0]["direction"] == Direction.BEARISH
    assert sw[0].is_swept is True

    # Body break WITHOUT prior wick sweep must NOT set is_swept=True
    rows_clean_break = list(rows[:3]) + [(1.047, 1.048, 1.036, 1.037)]
    df_cb = pl.DataFrame({
        "timestamp": [start + timedelta(hours=i) for i in range(len(rows_clean_break))],
        "open": [r[0] for r in rows_clean_break], "high": [r[1] for r in rows_clean_break],
        "low": [r[2] for r in rows_clean_break], "close": [r[3] for r in rows_clean_break],
        "volume": [100.0] * len(rows_clean_break),
    })
    sw_cb = detect_swings(df_cb, "EURUSD", TimeFrame.H1, window=1)
    detect_structure_and_obs(df_cb, sw_cb, "EURUSD", TimeFrame.H1, window=1)
    assert sw_cb[0].is_swept is False


def test_ob_prefers_opposite_candle_and_tracks_mt_mitigation():
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    # Bar 1: swing high 1.060 (confirmed bar 2)
    # Bar 2: bullish candle with lowest low 1.048 (open=1.049, close=1.055)
    # Bar 3: bearish candle (opposite direction!) with low=1.050, open=1.056, close=1.051 (MT = 1.0535)
    # Bar 4: bullish BOS close 1.062 > 1.060
    # Bar 5: pulls back to 1.053 (<= MT 1.0535, > bottom 1.050) -> mitigated=True, invalidated=False
    rows = [
        (1.052, 1.055, 1.051, 1.054),  # 0
        (1.054, 1.060, 1.053, 1.056),  # 1: swing high 1.060
        (1.049, 1.056, 1.048, 1.055),  # 2: bullish low=1.048
        (1.056, 1.057, 1.050, 1.051),  # 3: bearish OB (low=1.050, MT=1.0535)
        (1.051, 1.063, 1.0505, 1.062), # 4: BOS > 1.060
        (1.062, 1.062, 1.053, 1.059),  # 5: taps MT 1.0535 -> mitigated=True
    ]
    df = pl.DataFrame({
        "timestamp": [start + timedelta(hours=i) for i in range(len(rows))],
        "open": [r[0] for r in rows], "high": [r[1] for r in rows],
        "low": [r[2] for r in rows], "close": [r[3] for r in rows],
        "volume": [100.0] * len(rows),
    })
    sw = detect_swings(df, "EURUSD", TimeFrame.H1, window=1)
    _, obs = detect_structure_and_obs(df, sw, "EURUSD", TimeFrame.H1, window=1)
    assert len(obs) == 1
    assert obs[0].bottom == pytest.approx(1.050)
    assert obs[0].mitigated is True
    assert obs[0].invalidated is False
