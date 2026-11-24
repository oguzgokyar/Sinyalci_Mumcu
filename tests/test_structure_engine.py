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
