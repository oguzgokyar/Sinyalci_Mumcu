"""Çoklu zaman dilimi kapalı mum sentezi ve önek (lookahead-free) testi."""
from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.market_data.resample import resample

UTC = timezone.utc


def _walk(n=60 * 24 * 6, start=datetime(2026, 3, 2, 0, 0, tzinfo=UTC)):
    rng = np.random.default_rng(11)
    c = 1.10 + np.cumsum(rng.normal(0, 0.0002, n))
    o = np.concatenate([[1.10], c[:-1]])
    h = np.maximum(o, c) + 0.0001
    l = np.minimum(o, c) - 0.0001
    ts = [start + timedelta(minutes=i) for i in range(n)]
    return pl.DataFrame({"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": np.ones(n)}).with_columns(
        pl.col("ts").dt.cast_time_unit("ms")
    )


def test_bars_tf_strictly_closed_and_matches_resample():
    df = _walk()
    m = HistoricalMarket({"EURUSD": df})
    as_of = datetime(2026, 3, 4, 15, 59, tzinfo=UTC)  # H4 12:00 mumu 16:00'da kapanır -> henüz kapalı değil
    h4 = m.bars_tf("EURUSD", as_of, tf_minutes=240, limit=50, include_forming=False)
    assert h4[-1].timestamp == datetime(2026, 3, 4, 8, 0, tzinfo=UTC)

    h4_next = m.bars_tf("EURUSD", as_of + timedelta(minutes=1), tf_minutes=240, limit=50, include_forming=False)
    assert h4_next[-1].timestamp == datetime(2026, 3, 4, 12, 0, tzinfo=UTC)

    ref = resample(df.filter(pl.col("ts") < as_of + timedelta(minutes=1)), 240).filter(
        pl.col("close_ts") <= as_of + timedelta(minutes=1)
    )
    last_ref = ref.row(-1, named=True)
    assert h4_next[-1].open == pytest.approx(last_ref["open"])
    assert h4_next[-1].high == pytest.approx(last_ref["high"])
    assert h4_next[-1].low == pytest.approx(last_ref["low"])
    assert h4_next[-1].close == pytest.approx(last_ref["close"])


@pytest.mark.parametrize("tf", [15, 60, 240])
def test_bars_tf_prefix_no_lookahead(tf):
    full = _walk()
    t = datetime(2026, 3, 5, 13, 17, tzinfo=UTC)
    mf = HistoricalMarket({"EURUSD": full})
    mc = HistoricalMarket({"EURUSD": full.filter(pl.col("ts") < t)})
    assert [b.model_dump() for b in mf.bars_tf("EURUSD", t, tf)] == [b.model_dump() for b in mc.bars_tf("EURUSD", t, tf)]
