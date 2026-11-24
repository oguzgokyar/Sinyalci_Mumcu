import pytest
from datetime import datetime, timezone, timedelta
import polars as pl
from src.common.types import Direction
from src.smc.cisd_trigger import detect_cisd_trigger


def create_cisd_sample():
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    # Series of 3 red candles (bearish delivery into a POI):
    # Candle 0: Open 1.0540, Close 1.0530 (Red)
    # Candle 1: Open 1.0530, Close 1.0520 (Red)
    # Candle 2: Open 1.0520, Close 1.0510 (Red, taps POI)
    # Candle 3: Open 1.0510, High 1.0545, Low 1.0505, Close 1.0542 (Strong Green candle closing ABOVE 1.0540!)
    # -> Bullish CISD triggered at Candle 3!
    data = {
        "timestamp": [start + timedelta(minutes=15 * i) for i in range(4)],
        "open":  [1.0540, 1.0530, 1.0520, 1.0510],
        "high":  [1.0545, 1.0532, 1.0522, 1.0545],
        "low":   [1.0528, 1.0518, 1.0508, 1.0505],
        "close": [1.0530, 1.0520, 1.0510, 1.0542],
        "volume": [50.0, 60.0, 80.0, 250.0]
    }
    return pl.DataFrame(data)


def test_bullish_cisd_detection():
    df = create_cisd_sample()
    triggers = detect_cisd_trigger(df, expected_direction=Direction.BULLISH)
    
    assert len(triggers) == 1
    trig = triggers[0]
    assert trig["direction"] == Direction.BULLISH
    assert trig["bar_index"] == 3
    assert trig["trigger_price"] == 1.0542
    assert trig["extreme_wick"] == 1.0505  # Protective Stop anchor
