from typing import Optional, Dict, Any, List
import json
import urllib.request
from datetime import datetime, timezone
import polars as pl
from src.common.types import Direction, OHLCVBar, TimeFrame


def detect_smt_divergence(
    primary_df: pl.DataFrame,
    benchmark_df: pl.DataFrame,
    primary_symbol: str,
    benchmark_symbol: str,
    is_inverse: bool = True
) -> Optional[Dict[str, Any]]:
    """
    Smart Money Tool (SMT) Intermarket Divergence Engine:
    Compares the structural highs and lows of two correlated assets.

    Case 1: Inverse Correlation (e.g., EURUSD vs DXY, XAUUSD vs US10Y):
    - Bullish SMT on Primary: Benchmark makes Higher High (HH), but Primary FAILS to make Lower Low (makes HL).
    - Bearish SMT on Primary: Benchmark makes Lower Low (LL), but Primary FAILS to make Higher High (makes LH).

    Case 2: Direct Correlation (e.g., XAUUSD vs XAGUSD):
    - Bullish SMT on Primary: Benchmark makes Lower Low (LL), but Primary FAILS to make Lower Low (makes HL).
    - Bearish SMT on Primary: Benchmark makes Higher High (HH), but Primary FAILS to make Higher High (makes LH).
    """
    if len(primary_df) < 2 or len(benchmark_df) < 2:
        return None

    # Check the latest swing displacement
    p_high0, p_high1 = primary_df["high"][-2], primary_df["high"][-1]
    p_low0, p_low1 = primary_df["low"][-2], primary_df["low"][-1]

    b_high0, b_high1 = benchmark_df["high"][-2], benchmark_df["high"][-1]
    b_low0, b_low1 = benchmark_df["low"][-2], benchmark_df["low"][-1]

    if is_inverse:
        # Benchmark broke High (HH), but Primary did NOT break Low (stayed HL)
        if b_high1 > b_high0 and p_low1 >= p_low0:
            return {
                "has_divergence": True,
                "direction": Direction.BULLISH,
                "primary": primary_symbol,
                "benchmark": benchmark_symbol,
                "correlation_type": "INVERSE",
                "reason": f"{benchmark_symbol} made Higher High, while {primary_symbol} held Higher Low (Bullish SMT)",
                "edge_multiplier": 1.30
            }
        # Benchmark broke Low (LL), but Primary did NOT break High (stayed LH)
        elif b_low1 < b_low0 and p_high1 <= p_high0:
            return {
                "has_divergence": True,
                "direction": Direction.BEARISH,
                "primary": primary_symbol,
                "benchmark": benchmark_symbol,
                "correlation_type": "INVERSE",
                "reason": f"{benchmark_symbol} made Lower Low, while {primary_symbol} held Lower High (Bearish SMT)",
                "edge_multiplier": 1.30
            }
    else:
        # Direct correlation:
        # Benchmark made Lower Low, but Primary held Higher Low
        if b_low1 < b_low0 and p_low1 >= p_low0:
            return {
                "has_divergence": True,
                "direction": Direction.BULLISH,
                "primary": primary_symbol,
                "benchmark": benchmark_symbol,
                "correlation_type": "DIRECT",
                "reason": f"{benchmark_symbol} made Lower Low, while {primary_symbol} held Higher Low (Direct Bullish SMT)",
                "edge_multiplier": 1.30
            }
        # Benchmark made Higher High, but Primary held Lower High
        elif b_high1 > b_high0 and p_high1 <= p_high0:
            return {
                "has_divergence": True,
                "direction": Direction.BEARISH,
                "primary": primary_symbol,
                "benchmark": benchmark_symbol,
                "correlation_type": "DIRECT",
                "reason": f"{benchmark_symbol} made Higher High, while {primary_symbol} held Lower High (Direct Bearish SMT)",
                "edge_multiplier": 1.30
            }

    return None


def fetch_yahoo_macro_bars(symbol: str, interval: str = "1h", range_str: str = "5d") -> List[OHLCVBar]:
    """
    Fetches macro benchmark bars (e.g., ^TNX for US10Y or DX-Y.NYB for DXY) from Yahoo Finance v8 API.
    Zero API key required; operates as secondary/fallback feed.
    """
    clean_sym = symbol.replace("^", "%5E")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{clean_sym}?interval={interval}&range={range_str}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SinyalciMumcu/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        chart_result = data.get("chart", {}).get("result", [])
        if not chart_result:
            return []

        entry = chart_result[0]
        timestamps = entry.get("timestamp", [])
        quote = entry.get("indicators", {}).get("quote", [{}])[0]
        opens = quote.get("open", [])
        highs = quote.get("high", [])
        lows = quote.get("low", [])
        closes = quote.get("close", [])
        volumes = quote.get("volume", [])

        bars: List[OHLCVBar] = []
        for i, ts in enumerate(timestamps):
            if i >= len(opens) or opens[i] is None or closes[i] is None:
                continue
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            o = float(opens[i])
            h = float(highs[i]) if highs[i] is not None else o
            l = float(lows[i]) if lows[i] is not None else o
            c = float(closes[i])
            v = float(volumes[i]) if (i < len(volumes) and volumes[i] is not None) else 100.0

            bars.append(OHLCVBar(
                symbol=symbol,
                timeframe=TimeFrame.H1,
                timestamp=dt,
                open=o,
                high=max(h, o, c),
                low=min(l, o, c),
                close=c,
                volume=v
            ))
        return bars
    except Exception as e:
        print(f"Error fetching Yahoo macro bars for {symbol}: {e}")
        return []
