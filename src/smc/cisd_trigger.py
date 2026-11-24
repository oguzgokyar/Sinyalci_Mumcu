from typing import List, Dict, Any, Optional
from datetime import datetime
import polars as pl
from src.common.types import Direction


def detect_cisd_trigger(
    df: pl.DataFrame,
    expected_direction: Direction,
    max_lookback: int = 10
) -> List[Dict[str, Any]]:
    """
    TTrades Change in State of Delivery (CISD) engine:
    - Bullish CISD: When price is reversing up from a POI, it must close with a candle BODY
      above the highest OPEN of the preceding consecutive down-close (bearish) candle sequence.
    - Bearish CISD: When price is reversing down from a POI, it must close with a candle BODY
      below the lowest OPEN of the preceding consecutive up-close (bullish) candle sequence.
    """
    n = len(df)
    if n < 2:
        return []

    opens = df["open"].to_list()
    closes = df["close"].to_list()
    highs = df["high"].to_list()
    lows = df["low"].to_list()
    timestamps = df["timestamp"].to_list()

    triggers: List[Dict[str, Any]] = []

    for i in range(1, n):
        c_i = closes[i]
        o_i = opens[i]

        if expected_direction == Direction.BULLISH:
            # Current candle is green (Bullish expansion)
            if c_i > o_i:
                # Find preceding consecutive bearish candles
                lookback_opens = []
                lookback_lows = []
                for k in range(i - 1, max(-1, i - 1 - max_lookback), -1):
                    if closes[k] <= opens[k]:  # Red / Bearish candle
                        lookback_opens.append(opens[k])
                        lookback_lows.append(lows[k])
                    else:
                        break  # End of consecutive bearish series

                if lookback_opens:
                    target_reference_open = max(lookback_opens)
                    # CISD Trigger Condition: Current body close strictly above the series open
                    if c_i > target_reference_open:
                        lowest_wick = min(lows[i], min(lookback_lows))
                        triggers.append({
                            "direction": Direction.BULLISH,
                            "bar_index": i,
                            "timestamp": timestamps[i],
                            "trigger_price": c_i,
                            "reference_open": target_reference_open,
                            "extreme_wick": lowest_wick
                        })

        elif expected_direction == Direction.BEARISH:
            # Current candle is red (Bearish expansion)
            if c_i < o_i:
                lookback_opens = []
                lookback_highs = []
                for k in range(i - 1, max(-1, i - 1 - max_lookback), -1):
                    if closes[k] >= opens[k]:  # Green / Bullish candle
                        lookback_opens.append(opens[k])
                        lookback_highs.append(highs[k])
                    else:
                        break

                if lookback_opens:
                    target_reference_open = min(lookback_opens)
                    if c_i < target_reference_open:
                        highest_wick = max(highs[i], max(lookback_highs))
                        triggers.append({
                            "direction": Direction.BEARISH,
                            "bar_index": i,
                            "timestamp": timestamps[i],
                            "trigger_price": c_i,
                            "reference_open": target_reference_open,
                            "extreme_wick": highest_wick
                        })

    return triggers
