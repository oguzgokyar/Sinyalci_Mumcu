"""BT3.1 + V1 — Geçmiş piyasa: oluşan mum, kapanmış mumlar, fiyat ve lookahead (önek) özelliği."""
from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.execution.screener_engine import score_bars

UTC = timezone.utc


def random_walk_m1(seed=7, start=datetime(2026, 3, 2, 0, 0, tzinfo=UTC), n=60 * 24 * 5, p0=1.10, vol=0.0003):
    rng = np.random.default_rng(seed)
    closes = p0 + np.cumsum(rng.normal(0, vol, n))
    opens = np.concatenate([[p0], closes[:-1]])
    hi = np.maximum(opens, closes) + np.abs(rng.normal(0, vol / 2, n))
    lo = np.minimum(opens, closes) - np.abs(rng.normal(0, vol / 2, n))
    ts = [start + timedelta(minutes=i) for i in range(n)]
    return pl.DataFrame({"ts": ts, "open": opens, "high": hi, "low": lo, "close": closes,
                         "volume": np.ones(n)}).with_columns(pl.col("ts").dt.cast_time_unit("ms"))


def test_forming_bar_from_m1_until_as_of():
    df = random_walk_m1(n=600)
    m = HistoricalMarket({"EURUSD": df})
    as_of = datetime(2026, 3, 2, 5, 20, tzinfo=UTC)
    bars = m.bars("EURUSD", as_of)
    f = bars[-1]
    assert f.timestamp == datetime(2026, 3, 2, 5, tzinfo=UTC)
    mins = df.filter((pl.col("ts") >= datetime(2026, 3, 2, 5, tzinfo=UTC)) & (pl.col("ts") < as_of))
    assert mins.height == 20
    assert f.open == pytest.approx(mins["open"][0]) and f.close == pytest.approx(mins["close"][-1])
    assert f.high == pytest.approx(mins["high"].max()) and f.low == pytest.approx(mins["low"].min())
    assert bars[-2].timestamp == datetime(2026, 3, 2, 4, tzinfo=UTC)


def test_price_is_last_closed_m1_mid_close():
    df = random_walk_m1(n=600)
    m = HistoricalMarket({"EURUSD": df})
    as_of = datetime(2026, 3, 2, 5, 20, tzinfo=UTC)
    assert m.price("EURUSD", as_of) == pytest.approx(df.filter(pl.col("ts") == as_of - timedelta(minutes=1))["close"][0])


def test_bars_limit_and_no_forming_option():
    m = HistoricalMarket({"EURUSD": random_walk_m1()})
    as_of = datetime(2026, 3, 5, 12, 30, tzinfo=UTC)
    assert len(m.bars("EURUSD", as_of, limit=50)) == 50
    closed = m.bars("EURUSD", as_of, limit=50, include_forming=False)
    assert closed[-1].timestamp == datetime(2026, 3, 5, 11, tzinfo=UTC)


@pytest.mark.parametrize("hours", [60, 75, 99])
def test_no_lookahead_prefix_equivalence(hours):
    """V1: t anında veri t'de kesilmiş piyasa ile tam veri piyasası aynı mumları, fiyatı ve adayı vermeli."""
    full = random_walk_m1()
    t = datetime(2026, 3, 2, tzinfo=UTC) + timedelta(hours=hours, minutes=37)
    cut = full.filter(pl.col("ts") < t)
    mf, mc = HistoricalMarket({"EURUSD": full}), HistoricalMarket({"EURUSD": cut})
    bf, bc = mf.bars("EURUSD", t), mc.bars("EURUSD", t)
    assert [b.model_dump() for b in bf] == [b.model_dump() for b in bc]
    assert mf.price("EURUSD", t) == mc.price("EURUSD", t)
    cf = score_bars("EURUSD", bf, now=t).model_dump()
    cc = score_bars("EURUSD", bc, now=t).model_dump()
    assert cf == cc


def test_weekend_gap_gives_stale_last_bar():
    df = random_walk_m1(start=datetime(2026, 3, 6, 18, 0, tzinfo=UTC), n=180)  # Cuma 18:00–21:00
    m = HistoricalMarket({"EURUSD": df})
    bars = m.bars("EURUSD", datetime(2026, 3, 7, 12, 0, tzinfo=UTC))
    assert bars[-1].timestamp == datetime(2026, 3, 6, 20, tzinfo=UTC)
