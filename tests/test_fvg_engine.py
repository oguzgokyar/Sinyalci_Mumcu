import pytest
from datetime import datetime, timezone, timedelta
import polars as pl
from src.common.types import TimeFrame, Direction
from src.smc.fvg_engine import detect_fvgs, calculate_displacement


def create_sample_bars():
    # 5 bars creating a clear Bullish FVG at bar 2
    # Bar 0: Low 1.0500, High 1.0510, Close 1.0505
    # Bar 1 (Displacement): Open 1.0510, Low 1.0508, High 1.0560, Close 1.0558 (Big body: 48 pips)
    # Bar 2: Low 1.0520, High 1.0565, Close 1.0535
    # Gap exists between Bar 0 High (1.0510) and Bar 2 Low (1.0520) -> GapSize = 0.0010 (10 pips)
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    data = {
        "timestamp": [start + timedelta(hours=i) for i in range(5)],
        "open":  [1.0500, 1.0510, 1.0535, 1.0530, 1.0515],
        "high":  [1.0510, 1.0560, 1.0565, 1.0540, 1.0525],
        "low":   [1.0490, 1.0508, 1.0520, 1.0512, 1.0505],  # Bar 4 dips into gap
        "close": [1.0505, 1.0558, 1.0535, 1.0520, 1.0510],
        "volume": [100.0, 800.0, 300.0, 150.0, 120.0]
    }
    return pl.DataFrame(data)


def test_displacement_detection():
    df = create_sample_bars()
    disp = calculate_displacement(df)
    assert "is_displacement" in disp.columns
    # Bar 1 should be a displacement candle
    assert disp["is_displacement"][1] == True


def test_fvg_detection_and_mitigation():
    df = create_sample_bars()
    fvgs = detect_fvgs(df, symbol="EURUSD", timeframe=TimeFrame.H1, min_gap_atr_ratio=0.2)
    
    # Exactly 1 bullish FVG should be found
    assert len(fvgs) >= 1
    bullish_fvg = [f for f in fvgs if f.direction == Direction.BULLISH][0]
    assert round(bullish_fvg.bottom, 4) == 1.0510  # Bar 0 High
    assert round(bullish_fvg.top, 4) == 1.0520     # Bar 2 Low
    assert round(bullish_fvg.consequent_encroachment, 5) == 1.0515

    # Bar 4 low is 1.0505, which is lower than CE (1.0515), so it should be marked mitigated!
    assert bullish_fvg.mitigated == True


def test_fvg_prefix_no_lookahead_leak_into_earlier_slice():
    df = create_sample_bars()
    # At bar 2 (right as FVG completes, before bar 3/4 tap CE), FVG exists and must NOT be mitigated yet
    fvgs_at_2 = detect_fvgs(df.slice(0, 3), symbol="EURUSD", timeframe=TimeFrame.H1, min_gap_atr_ratio=0.2)
    assert len(fvgs_at_2) == 1
    assert fvgs_at_2[0].mitigated is False

    # Passing full df with bar 3/4 tapping CE marks it mitigated
    fvgs_at_4 = detect_fvgs(df, symbol="EURUSD", timeframe=TimeFrame.H1, min_gap_atr_ratio=0.2)
    assert fvgs_at_4[0].created_at == fvgs_at_2[0].created_at
    assert fvgs_at_4[0].mitigated is True


def test_fvg_handles_out_of_order_timestamps_and_stays_prefix_equivalent():
    df = create_sample_bars()
    # Reverse input df; detect_fvgs should normalize chronological order rather than miscomputing gap
    fvgs_rev = detect_fvgs(df.reverse(), symbol="EURUSD", timeframe=TimeFrame.H1, min_gap_atr_ratio=0.2)
    fvgs_ok = detect_fvgs(df, symbol="EURUSD", timeframe=TimeFrame.H1, min_gap_atr_ratio=0.2)
    assert len(fvgs_rev) == len(fvgs_ok) == 1
    assert fvgs_rev[0].bottom == pytest.approx(fvgs_ok[0].bottom)
    assert fvgs_rev[0].top == pytest.approx(fvgs_ok[0].top)
