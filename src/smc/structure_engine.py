from typing import List, Tuple, Dict, Any, Optional
from datetime import datetime
import polars as pl
from src.common.types import SwingPoint, OrderBlock, Direction, TimeFrame


def detect_swings(
    df: pl.DataFrame,
    symbol: str,
    timeframe: TimeFrame,
    window: int = 2
) -> List[SwingPoint]:
    """
    Detects fractal swing highs and lows using a symmetric rolling window.
    window=1 or 2 bars on each side.
    """
    n = len(df)
    if n < 2 * window + 1:
        return []

    highs = df["high"].to_list()
    lows = df["low"].to_list()
    timestamps = df["timestamp"].to_list()

    swings: List[SwingPoint] = []

    for i in range(window, n - window):
        is_high = True
        is_low = True

        for offset in range(1, window + 1):
            if highs[i] <= highs[i - offset] or highs[i] < highs[i + offset]:
                is_high = False
            if lows[i] >= lows[i - offset] or lows[i] > lows[i + offset]:
                is_low = False

        if is_high:
            swings.append(SwingPoint(
                symbol=symbol,
                timeframe=timeframe,
                direction=Direction.BEARISH,  # Bearish swing = Swing High resistance
                price=highs[i],
                index=i,
                timestamp=timestamps[i]
            ))

        if is_low:
            swings.append(SwingPoint(
                symbol=symbol,
                timeframe=timeframe,
                direction=Direction.BULLISH,  # Bullish swing = Swing Low support
                price=lows[i],
                index=i,
                timestamp=timestamps[i]
            ))

    return swings


def detect_structure_and_obs(
    df: pl.DataFrame,
    swings: List[SwingPoint],
    symbol: str,
    timeframe: TimeFrame,
    window: int = 1,
) -> Tuple[List[Dict[str, Any]], List[OrderBlock]]:
    """
    Evaluates Break of Structure (BOS) and Change of Character (CHoCH) strictly on body closes.
    Identifies the originating Order Block (OB) preceding the break without lookahead.
    """
    events: List[Dict[str, Any]] = []
    obs: List[OrderBlock] = []

    if not swings or len(df) == 0:
        return events, obs

    closes = df["close"].to_list()
    opens = df["open"].to_list()
    highs = df["high"].to_list()
    lows = df["low"].to_list()
    timestamps = df["timestamp"].to_list()

    active_highs = [s for s in swings if s.direction == Direction.BEARISH]
    active_lows = [s for s in swings if s.direction == Direction.BULLISH]

    current_trend: Optional[Direction] = None
    ob_meta: List[Tuple[int, int]] = []  # (ob_idx, break_idx)
    seen_obs = set()

    for i in range(len(df)):
        c = closes[i]
        h = highs[i]
        l = lows[i]

        # 1. Wick-only liquidity sweeps on already-confirmed swings (no body break)
        for sh in active_highs:
            if i > sh.index + window and h > sh.price and c <= sh.price:
                sh.is_swept = True
        for sl in active_lows:
            if i > sl.index + window and l < sl.price and c >= sl.price:
                sl.is_swept = True

        # 2. Bullish Break (Price closes above a confirmed Swing High)
        for sh in list(active_highs):
            if i > sh.index + window and c > sh.price:
                break_type = "BOS" if (current_trend is None or current_trend == Direction.BULLISH) else "CHoCH"
                current_trend = Direction.BULLISH
                active_highs.remove(sh)

                events.append({
                    "type": break_type,
                    "direction": Direction.BULLISH,
                    "bar_index": i,
                    "timestamp": timestamps[i],
                    "broken_price": sh.price
                })

                lookback_range = range(sh.index, i)
                if lookback_range:
                    bear_cands = [idx for idx in lookback_range if closes[idx] < opens[idx]]
                    pool = bear_cands if bear_cands else list(lookback_range)
                    ob_idx = min(pool, key=lambda idx: lows[idx])
                    key = (Direction.BULLISH, ob_idx)
                    if key not in seen_obs:
                        seen_obs.add(key)
                        obs.append(OrderBlock(
                            symbol=symbol,
                            timeframe=timeframe,
                            direction=Direction.BULLISH,
                            top=highs[ob_idx],
                            bottom=lows[ob_idx],
                            open_price=opens[ob_idx],
                            close_price=closes[ob_idx],
                            created_at=timestamps[ob_idx],
                        ))
                        ob_meta.append((ob_idx, i))

        # 3. Bearish Break (Price closes below a confirmed Swing Low)
        for sl in list(active_lows):
            if i > sl.index + window and c < sl.price:
                break_type = "BOS" if (current_trend is None or current_trend == Direction.BEARISH) else "CHoCH"
                current_trend = Direction.BEARISH
                active_lows.remove(sl)

                events.append({
                    "type": break_type,
                    "direction": Direction.BEARISH,
                    "bar_index": i,
                    "timestamp": timestamps[i],
                    "broken_price": sl.price
                })

                lookback_range = range(sl.index, i)
                if lookback_range:
                    bull_cands = [idx for idx in lookback_range if closes[idx] > opens[idx]]
                    pool = bull_cands if bull_cands else list(lookback_range)
                    ob_idx = max(pool, key=lambda idx: highs[idx])
                    key = (Direction.BEARISH, ob_idx)
                    if key not in seen_obs:
                        seen_obs.add(key)
                        obs.append(OrderBlock(
                            symbol=symbol,
                            timeframe=timeframe,
                            direction=Direction.BEARISH,
                            top=highs[ob_idx],
                            bottom=lows[ob_idx],
                            open_price=opens[ob_idx],
                            close_price=closes[ob_idx],
                            created_at=timestamps[ob_idx],
                        ))
                        ob_meta.append((ob_idx, i))

    # Geçersizlik ve MT (%50) mitigasyonu: OB oluştuktan / kırılım tamamlandıktan sonra kapanmış mumlara kadar
    for ob, (ob_idx, break_idx) in zip(obs, ob_meta):
        for j in range(ob_idx + 1, len(df)):
            c = closes[j]
            if (ob.direction == Direction.BULLISH and c < ob.bottom) or \
               (ob.direction == Direction.BEARISH and c > ob.top):
                ob.invalidated = True
                break
            if j > break_idx and not ob.mitigated:
                if (ob.direction == Direction.BULLISH and lows[j] <= ob.mean_threshold) or \
                   (ob.direction == Direction.BEARISH and highs[j] >= ob.mean_threshold):
                    ob.mitigated = True

    return events, obs
