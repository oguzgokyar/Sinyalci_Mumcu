from typing import Optional, Dict, Any
import polars as pl
from src.common.types import Direction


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

    Case 1: Inverse Correlation (e.g., EURUSD vs DXY):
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
                "reason": f"{benchmark_symbol} made Higher High, while {primary_symbol} held Lower High (Direct Bearish SMT)",
                "edge_multiplier": 1.30
            }

    return None
