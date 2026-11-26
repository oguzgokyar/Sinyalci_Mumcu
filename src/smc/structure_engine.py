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
    timeframe: TimeFrame
) -> Tuple[List[Dict[str, Any]], List[OrderBlock]]:
    """
    Evaluates Break of Structure (BOS) and Change of Character (CHoCH) strictly on body closes.
    Identifies the originating Order Block (OB) preceding the break.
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

    # Track unmitigated active swing levels
    active_highs = [s for s in swings if s.direction == Direction.BEARISH]
    active_lows = [s for s in swings if s.direction == Direction.BULLISH]

    current_trend = Direction.BULLISH
    ob_indices: List[int] = []

    for i in range(len(df)):
        c = closes[i]

        # Check Bullish Break (Price closes above an active Swing High)
        for sh in list(active_highs):
            if i > sh.index and c > sh.price:
                # Body close confirmed above swing high!
                break_type = "BOS" if current_trend == Direction.BULLISH else "CHoCH"
                current_trend = Direction.BULLISH
                sh.is_swept = True
                active_highs.remove(sh)

                events.append({
                    "type": break_type,
                    "direction": Direction.BULLISH,
                    "bar_index": i,
                    "timestamp": timestamps[i],
                    "broken_price": sh.price
                })

                # Find the lowest candle between swing high and break (The Order Block)
                lookback_range = range(sh.index, i)
                if lookback_range:
                    ob_idx = min(lookback_range, key=lambda idx: lows[idx])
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
                    ob_indices.append(ob_idx)

        # Check Bearish Break (Price closes below an active Swing Low)
        for sl in list(active_lows):
            if i > sl.index and c < sl.price:
                break_type = "BOS" if current_trend == Direction.BEARISH else "CHoCH"
                current_trend = Direction.BEARISH
                sl.is_swept = True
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
                    ob_idx = max(lookback_range, key=lambda idx: highs[idx])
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
                    ob_indices.append(ob_idx)

    # Geçersizlik: OB mumundan sonra bir mum GÖVDESİ uzak kenarın ötesinde kapanırsa blok bozulmuştur.
    # (Fitille geçmek süpürmedir, geçersizlik değildir.)
    for ob, ob_idx in zip(obs, ob_indices):
        for j in range(ob_idx + 1, len(df)):
            c = closes[j]
            if (ob.direction == Direction.BULLISH and c < ob.bottom) or \
               (ob.direction == Direction.BEARISH and c > ob.top):
                ob.invalidated = True
                break

    return events, obs
