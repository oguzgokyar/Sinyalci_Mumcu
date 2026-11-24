import pytest
from datetime import datetime, timezone, timedelta
import polars as pl
from src.common.types import Direction
from src.smc.smt_engine import detect_smt_divergence


def create_correlated_data():
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    # EURUSD and DXY (Inverse correlation)
    # Bar 0: Reference swing
    # Bar 1: DXY creates a new Higher High (105.0 -> 106.0)
    #        EURUSD FAILS to create a Lower Low (1.0500 -> 1.0510, Higher Low!)
    # -> Bullish SMT on EURUSD!
    timestamps = [start + timedelta(hours=i) for i in range(2)]

    df_eurusd = pl.DataFrame({
        "timestamp": timestamps,
        "high": [1.0550, 1.0560],
        "low":  [1.0500, 1.0510],  # Higher low (Relatively Strong!)
        "close": [1.0530, 1.0540]
    })

    df_dxy = pl.DataFrame({
        "timestamp": timestamps,
        "high": [105.0, 106.0],   # Higher high (Broke swing high!)
        "low":  [104.5, 104.8],
        "close": [104.8, 105.8]
    })

    return df_eurusd, df_dxy


def test_inverse_bullish_smt():
    df_eurusd, df_dxy = create_correlated_data()
    smt = detect_smt_divergence(
        primary_df=df_eurusd,
        benchmark_df=df_dxy,
        primary_symbol="EURUSD",
        benchmark_symbol="DXY",
        is_inverse=True
    )
    assert smt is not None
    assert smt["has_divergence"] is True
    assert smt["direction"] == Direction.BULLISH
    assert smt["edge_multiplier"] >= 1.25
