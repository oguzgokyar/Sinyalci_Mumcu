import pytest
from datetime import datetime, timezone
from src.common.types import OHLCVBar, TimeFrame, OrderBlock, FVG, Direction, FSMState

def test_ohlcv_bar_validation():
    bar = OHLCVBar(
        symbol="EURUSD",
        timeframe=TimeFrame.H1,
        timestamp=datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc),
        open=1.0500,
        high=1.0550,
        low=1.0480,
        close=1.0530,
        volume=1250.0
    )
    assert bar.high >= bar.low
    assert bar.symbol == "EURUSD"

def test_ohlcv_bar_invalid_high_low():
    with pytest.raises(ValueError):
        OHLCVBar(
            symbol="EURUSD",
            timeframe=TimeFrame.H1,
            timestamp=datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc),
            open=1.0500,
            high=1.0450,  # Invalid: high < low
            low=1.0480,
            close=1.0530,
            volume=1250.0
        )

def test_fvg_consequent_encroachment():
    fvg = FVG(
        symbol="XAUUSD",
        timeframe=TimeFrame.H1,
        direction=Direction.BULLISH,
        top=2650.0,
        bottom=2640.0,
        created_at=datetime.now(timezone.utc)
    )
    assert fvg.consequent_encroachment == 2645.0
    assert fvg.mitigated is False

def test_order_block_mean_threshold():
    ob = OrderBlock(
        symbol="GBPUSD",
        timeframe=TimeFrame.H4,
        direction=Direction.BEARISH,
        top=1.2650,
        bottom=1.2600,
        open_price=1.2610,
        close_price=1.2640,
        created_at=datetime.now(timezone.utc),
        has_swept_liquidity=True,
        is_extreme=True
    )
    assert ob.mean_threshold == 1.2625
    assert ob.has_swept_liquidity is True
    assert ob.invalidated is False
