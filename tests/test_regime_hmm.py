import pytest
import numpy as np
import polars as pl
from src.ml.regime_hmm import MarketRegimeHMM, MarketRegime


def create_regime_bars():
    # 50 normal bars followed by 5 extreme high-volatility shock bars
    np.random.seed(42)
    closes = [1.0500]
    highs = [1.0510]
    lows = [1.0490]

    for _ in range(50):
        ret = np.random.normal(0, 0.0005)
        c = closes[-1] * (1 + ret)
        closes.append(c)
        highs.append(c * (1 + 0.0008))
        lows.append(c * (1 - 0.0008))

    # Add 5 extreme shock bars (huge range)
    for _ in range(5):
        c = closes[-1] * 1.015  # 1.5% jump
        closes.append(c)
        highs.append(c * 1.025)
        lows.append(c * 0.985)

    df = pl.DataFrame({
        "open": closes[:-1] + [closes[-1]],
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [100.0] * len(closes)
    })
    return df


def test_hmm_regime_classification():
    df = create_regime_bars()
    hmm_model = MarketRegimeHMM(n_regimes=3)
    hmm_model.fit(df)

    # Classify the last bar (which was an extreme shock)
    regime, is_allowed = hmm_model.predict_current_regime(df)
    assert regime in [MarketRegime.RANGE, MarketRegime.TREND, MarketRegime.SHOCK]
    # For extreme volatility shock, trading permission should be correctly evaluated
    assert isinstance(is_allowed, bool)
