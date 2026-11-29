"""BT3.1 + V1 — Geçmiş piyasa: oluşan mum, kapanmış mumlar, fiyat ve lookahead (önek) özelliği."""
from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.execution.screener_engine import score_symbol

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
    hf, hc = mf.bars_h4("EURUSD", t), mc.bars_h4("EURUSD", t)
    assert [b.model_dump() for b in hf] == [b.model_dump() for b in hc]
    cf = score_symbol("EURUSD", bf, hf, t).model_dump()
    cc = score_symbol("EURUSD", bc, hc, t).model_dump()
    assert cf == cc


def test_weekend_gap_gives_stale_last_bar():
    df = random_walk_m1(start=datetime(2026, 3, 6, 18, 0, tzinfo=UTC), n=180)  # Cuma 18:00–21:00
    m = HistoricalMarket({"EURUSD": df})
    bars = m.bars("EURUSD", datetime(2026, 3, 7, 12, 0, tzinfo=UTC))
    assert bars[-1].timestamp == datetime(2026, 3, 6, 20, tzinfo=UTC)


def test_price_none_when_symbol_has_no_recent_quote():
    """Kapalı piyasa / veri boşluğu: son M1 5 dk'dan eskiyse canlıdaki gibi 'tick yok' (None)."""
    df = random_walk_m1(n=600)  # 00:00 → 09:59
    m = HistoricalMarket({"EURUSD": df})
    assert m.price("EURUSD", datetime(2026, 3, 2, 10, 5, tzinfo=UTC)) is not None   # son mum 09:59, 6 dk önce kapandı? 10:00 kapanışı → 5 dk
    assert m.price("EURUSD", datetime(2026, 3, 2, 10, 6, tzinfo=UTC)) is None
    assert m.price("EURUSD", datetime(2026, 3, 2, 12, 0, tzinfo=UTC)) is None


def test_no_entry_on_symbol_without_quotes_while_others_trade():
    from src.backtest.runner import BacktestRunner, RunConfig
    from src.execution.screener_engine import ScreenerCandidate
    eur = random_walk_m1(n=60 * 6)
    nas = random_walk_m1(n=60 * 3, p0=18000.0, vol=2.0)  # 03:00'te kapanıyor
    m = HistoricalMarket({"EURUSD": eur, "NAS100": nas})

    def scorer(sym, bars, h4, now):
        p = bars[-1].close
        return ScreenerCandidate(ticker=sym, price=p, setup="BUY", score=100, reason="t", block=None,
                                 sl=p - 2 * (p * 0.002), fvg_bottom=p * 0.999, fvg_top=p * 1.001,
                                 updated_at=now.isoformat(), atr14=p * 0.002, bar_time=bars[-1].timestamp.isoformat())
    cfg = RunConfig(symbols=["NAS100"], start=datetime(2026, 3, 2, 4, tzinfo=UTC), end=datetime(2026, 3, 2, 6, tzinfo=UTC),
                    cadence_min=0)
    res = BacktestRunner(m, cfg, scorer=scorer).run()
    assert not res.trades and any(b["reason"] == "NO_LIVE_PRICE" for b in res.blocked)


def test_h4_bars_utc_aligned_closed_only():
    """H4 = UTC 00/04/08… kovaları (Biquote ile aynı), yalnızca kapanmış kovalar, kapanmış H1'lerden toplanır."""
    df = random_walk_m1(n=60 * 13)                       # 00:00 → 12:59
    m = HistoricalMarket({"EURUSD": df})
    t = datetime(2026, 3, 2, 13, 0, tzinfo=UTC)
    h4 = m.bars_h4("EURUSD", t, limit=10)
    assert [b.timestamp.hour for b in h4] == [0, 4, 8]  # 12:00 kovası henüz kapanmadı
    h1 = m.bars("EURUSD", t, 50, include_forming=False)
    assert h4[1].open == h1[4].open and h4[1].close == h1[7].close
    assert h4[1].high == max(b.high for b in h1[4:8]) and h4[1].low == min(b.low for b in h1[4:8])
    assert m.bars_h4("EURUSD", datetime(2026, 3, 2, 11, 59, tzinfo=UTC), limit=10)[-1].timestamp.hour == 4
