from typing import List
from datetime import datetime
import polars as pl
from src.common.types import FVG, Direction, TimeFrame


def calculate_atr(df: pl.DataFrame, period: int = 14) -> pl.Series:
    """Calculates Average True Range (ATR) as a Polars Series."""
    if len(df) == 0:
        return pl.Series("atr", [], dtype=pl.Float64)

    tr_df = df.select(
        pl.max_horizontal([
            pl.col("high") - pl.col("low"),
            (pl.col("high") - pl.col("close").shift(1)).abs(),
            (pl.col("low") - pl.col("close").shift(1)).abs()
        ]).fill_null(pl.col("high") - pl.col("low")).alias("tr")
    )
    window = max(1, min(period, len(df)))
    atr_series = tr_df.select(
        pl.col("tr").rolling_mean(window_size=window, min_samples=1).alias("atr")
    )["atr"]
    return atr_series


def calculate_displacement(df: pl.DataFrame, atr_period: int = 14) -> pl.DataFrame:
    """
    Displacement:
    Body >= 1.2 * ATR(14)
    Body > SMA(Body, 5)
    UpperWick <= 0.40 * Body AND LowerWick <= 0.40 * Body
    """
    atr = calculate_atr(df, period=atr_period)
    
    body = (df["close"] - df["open"]).abs()
    body_df = df.select(
        (pl.col("close") - pl.col("open")).abs().alias("body")
    )
    body_sma5 = body_df.select(
        pl.col("body").rolling_mean(window_size=min(5, len(df)), min_samples=1).alias("body_sma5")
    )["body_sma5"]

    upper_wick = pl.when(df["close"] >= df["open"]).then(
        df["high"] - df["close"]
    ).otherwise(
        df["high"] - df["open"]
    )

    lower_wick = pl.when(df["close"] >= df["open"]).then(
        df["open"] - df["low"]
    ).otherwise(
        df["close"] - df["low"]
    )

    is_displacement = (
        (body >= 1.2 * atr) &
        (body > body_sma5) &
        (upper_wick <= 0.40 * body) &
        (lower_wick <= 0.40 * body)
    )

    return df.with_columns([
        body.alias("body"),
        atr.alias("atr"),
        is_displacement.alias("is_displacement")
    ])


def detect_fvgs(
    df: pl.DataFrame,
    symbol: str,
    timeframe: TimeFrame,
    atr_period: int = 14,
    min_gap_atr_ratio: float = 0.5
) -> List[FVG]:
    """
    Detects 3-candle Fair Value Gaps and tracks their subsequent mitigation by price.
    Bullish: Low[i] > High[i-2] and Close[i-1] > High[i-2]
    Bearish: High[i] < Low[i-2] and Close[i-1] < Low[i-2]
    """
    n = len(df)
    if n < 3:
        return []
    if not df["timestamp"].is_sorted():
        df = df.sort("timestamp")

    atr = calculate_atr(df, period=atr_period)
    fvgs: List[FVG] = []

    highs = df["high"].to_list()
    lows = df["low"].to_list()
    closes = df["close"].to_list()
    timestamps = df["timestamp"].to_list()
    atr_vals = atr.to_list()

    for i in range(2, n):
        curr_atr = atr_vals[i] or (highs[i] - lows[i])

        # Bullish FVG
        if lows[i] > highs[i - 2] and closes[i - 1] > highs[i - 2]:
            gap_size = lows[i] - highs[i - 2]
            if gap_size >= min_gap_atr_ratio * curr_atr:
                top = lows[i]
                bottom = highs[i - 2]
                ce = (top + bottom) / 2.0
                created_at = timestamps[i]

                # Check future mitigation
                mitigated = False
                mitigated_at = None
                for future_idx in range(i + 1, n):
                    if lows[future_idx] <= ce:  # Tapped CE 50%
                        mitigated = True
                        mitigated_at = timestamps[future_idx]
                        break

                fvgs.append(FVG(
                    symbol=symbol,
                    timeframe=timeframe,
                    direction=Direction.BULLISH,
                    top=top,
                    bottom=bottom,
                    created_at=created_at,
                    mitigated=mitigated,
                    mitigated_at=mitigated_at
                ))

        # Bearish FVG
        elif highs[i] < lows[i - 2] and closes[i - 1] < lows[i - 2]:
            gap_size = lows[i - 2] - highs[i]
            if gap_size >= min_gap_atr_ratio * curr_atr:
                top = lows[i - 2]
                bottom = highs[i]
                ce = (top + bottom) / 2.0
                created_at = timestamps[i]

                mitigated = False
                mitigated_at = None
                for future_idx in range(i + 1, n):
                    if highs[future_idx] >= ce:
                        mitigated = True
                        mitigated_at = timestamps[future_idx]
                        break

                fvgs.append(FVG(
                    symbol=symbol,
                    timeframe=timeframe,
                    direction=Direction.BEARISH,
                    top=top,
                    bottom=bottom,
                    created_at=created_at,
                    mitigated=mitigated,
                    mitigated_at=mitigated_at
                ))

    return fvgs
