from datetime import datetime, timedelta, timezone

import polars as pl
import pytest

from src.backtest.market_data import resample as rs
from src.backtest.market_data import quality, parity

UTC = timezone.utc


def _m1(start, n, price=1.1, step=0.0001, sym_gap=None):
    rows = []
    for i in range(n):
        t = start + timedelta(minutes=i)
        if sym_gap and sym_gap[0] <= t < sym_gap[1]:
            continue
        p = price + i * step
        rows.append({"ts": t, "open": p, "high": p + 0.0002, "low": p - 0.0001, "close": p + step / 2, "volume": 1.0})
    return pl.DataFrame(rows).with_columns(pl.col("ts").dt.cast_time_unit("ms"))


def test_h1_utc_buckets_and_close_ts():
    df = _m1(datetime(2026, 11, 26, 9, 30, tzinfo=UTC), 120)
    h1 = rs.resample(df, 60)
    assert h1["ts"].to_list() == [datetime(2026, 11, 26, h, tzinfo=UTC) for h in (9, 10, 11)]
    assert h1["close_ts"][0] == datetime(2026, 11, 26, 10, tzinfo=UTC)
    assert h1["n_minutes"].to_list() == [30, 60, 30]


def test_ohlc_aggregation():
    df = _m1(datetime(2026, 11, 26, 10, tzinfo=UTC), 60)
    b = rs.resample(df, 60).row(0, named=True)
    assert b["open"] == pytest.approx(df["open"][0])
    assert b["high"] == pytest.approx(df["high"].max())
    assert b["low"] == pytest.approx(df["low"].min())
    assert b["close"] == pytest.approx(df["close"][-1])


def test_mid_from_bid_ask():
    bid = _m1(datetime(2026, 11, 26, 10, tzinfo=UTC), 3)
    ask = bid.with_columns([(pl.col(c) + 0.0002) for c in ("open", "high", "low", "close")])
    mid = rs.to_mid(bid, ask, symbol="EURUSD")
    assert mid["close"][0] == pytest.approx(bid["close"][0] + 0.0001)
    assert mid["spread"][0] == pytest.approx(0.0002)
    assert mid["spread_source"][0] == "ask"


def test_mid_uses_spread_model_when_ask_missing():
    bid = _m1(datetime(2026, 11, 26, 10, tzinfo=UTC), 3)
    model = {h: 0.0004 for h in range(24)}
    mid = rs.to_mid(bid, None, symbol="EURUSD", spread_by_hour=model)
    assert mid["close"][0] == pytest.approx(bid["close"][0] + 0.0002)
    assert mid["spread_source"][0] == "model"


def test_spread_model_median_by_hour():
    bid = _m1(datetime(2026, 11, 26, 10, tzinfo=UTC), 120)
    ask = bid.with_columns([(pl.col(c) + pl.when(pl.col("ts").dt.hour() == 10).then(0.0002).otherwise(0.0006))
                            for c in ("open", "high", "low", "close")])
    m = rs.spread_model(bid, ask, symbol="EURUSD")
    assert m[10] == pytest.approx(0.0002) and m[11] == pytest.approx(0.0006)
    assert m[3] == pytest.approx(rs.DEFAULT_SPREAD["EURUSD"])  # veri olmayan saat: varsayılan


def test_weekday_gap_detected_weekend_not_gap():
    start = datetime(2026, 11, 25, 10, tzinfo=UTC)  # Çarşamba
    df = _m1(start, 180, sym_gap=(start + timedelta(minutes=60), start + timedelta(minutes=80)))
    r = quality.report(df)
    assert r["weekday_gaps"] == 1 and r["max_gap_min"] == 21
    fri = datetime(2026, 11, 27, 21, 50, tzinfo=UTC)
    wk = pl.concat([_m1(fri, 5), _m1(datetime(2026, 11, 29, 22, 5, tzinfo=UTC), 5)])
    assert quality.report(wk)["weekday_gaps"] == 0


def test_duplicates_counted():
    df = _m1(datetime(2026, 11, 25, 10, tzinfo=UTC), 5)
    r = quality.report(pl.concat([df, df.head(2)]))
    assert r["duplicates"] == 2


def test_parity_report_shape_and_units():
    t0 = datetime(2026, 11, 26, 0, tzinfo=UTC)
    duk = pl.DataFrame({"ts": [t0 + timedelta(hours=i) for i in range(3)], "open": [1.1] * 3, "high": [1.2] * 3,
                        "low": [1.0] * 3, "close": [1.15] * 3}).with_columns(pl.col("ts").dt.cast_time_unit("ms"))
    bq = duk.with_columns([(pl.col(c) + 0.00003) for c in ("open", "high", "low", "close")])
    r = parity.report("EURUSD", bq, duk)
    assert r["n"] == 3 and r["unit"] == "pip"
    assert r["mean_abs"]["close"] == pytest.approx(0.3, abs=1e-6)
    assert r["ok"] is True
    bad = parity.report("EURUSD", duk.with_columns(pl.col("close") + 0.0010), duk)
    assert bad["ok"] is False


def test_quality_closures_follow_market_calendar_winter_and_symbol():
    """Kapanış saatleri tek kaynaktan (market_calendar.market_closed): yaz saati ve sembol farkı."""
    # Kış: XAU/NAS CME günlük arası 22:00–23:00 UTC normaldir (eski sabit 20:55–22:05 kuralı bunu boşluk sayıyordu)
    tue = datetime(2026, 12, 1, 21, 0, tzinfo=UTC)
    xau = pl.concat([_m1(tue, 59), _m1(datetime(2026, 12, 1, 23, 0, tzinfo=UTC), 30)])
    assert quality.report(xau, symbol="XAUUSD")["weekday_gaps"] == 0
    # Aynı boşluk FX'te gerçek boşluktur (FX'te günlük ara yok)
    assert quality.report(xau, symbol="EURUSD")["weekday_gaps"] == 1
    # Kış hafta sonu: Cuma 21:59 → Pazar 22:00 UTC
    wk = pl.concat([_m1(datetime(2026, 12, 4, 21, 50, tzinfo=UTC), 10), _m1(datetime(2026, 12, 6, 22, 0, tzinfo=UTC), 5)])
    assert quality.report(wk, symbol="EURUSD")["weekday_gaps"] == 0
    # Noel: FX kapalı → boşluk değil
    xmas = pl.concat([_m1(datetime(2026, 12, 24, 21, 50, tzinfo=UTC), 10), _m1(datetime(2026, 12, 25, 22, 5, tzinfo=UTC), 5)])
    assert quality.report(xmas, symbol="EURUSD")["weekday_gaps"] == 0
