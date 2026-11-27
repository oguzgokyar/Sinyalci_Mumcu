"""HistData ayları depoya yazılır; yükleyici ay bazında tek kaynak seçer ve ASK'yi yalnızca Dukascopy BID ile eşler."""
from datetime import date, datetime, timedelta, timezone

import polars as pl

from src.backtest import loader
from src.backtest.market_data import histdata as hd
from src.backtest.market_data import store
from src.backtest.market_data.dukascopy import empty_frame

UTC = timezone.utc


def _m1(start: datetime, n: int, price: float, step: float = 0.0001) -> pl.DataFrame:
    rows = []
    for i in range(n):
        p = price + (i % 7) * step
        rows.append((start + timedelta(minutes=i), p, p + step, p - step, p + step / 2, 1.0))
    return pl.DataFrame(rows, schema=["ts", "open", "high", "low", "close", "volume"], orient="row").with_columns(
        pl.col("ts").cast(pl.Datetime("ms", "UTC")))


def _duka_done_month(sym, y, m, df):
    store.write_month(sym, "BID", y, m, df)


def test_write_month_creates_parquet_and_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    n = store.write_month("XAUUSD", hd.SIDE, 2024, 1, _m1(datetime(2024, 1, 2, tzinfo=UTC), 10, 2000.0, 0.1))
    assert n == 10
    assert store.is_month_done("XAUUSD", hd.SIDE, 2024, 1)
    assert store.month_path("XAUUSD", hd.SIDE, 2024, 1).exists()


def test_write_month_merge_without_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    a = _m1(datetime(2024, 1, 2, tzinfo=UTC), 10, 2000.0, 0.1)
    b = _m1(datetime(2024, 1, 2, 0, 5, tzinfo=UTC), 10, 2000.0, 0.1)  # 5 dk örtüşme
    store.write_month("XAUUSD", hd.SIDE, 2024, 1, a, merge=True, mark_done=False)
    assert not store.is_month_done("XAUUSD", hd.SIDE, 2024, 1)
    n = store.write_month("XAUUSD", hd.SIDE, 2024, 1, b, merge=True, mark_done=True)
    assert n == 15 and store.is_month_done("XAUUSD", hd.SIDE, 2024, 1)


def test_loader_uses_histdata_when_no_dukascopy(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    store.write_month("EURUSD", hd.SIDE, 2024, 1, _m1(datetime(2024, 1, 2, 10, tzinfo=UTC), 30, 1.1000))
    df = loader.load_mid("EURUSD", datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 2, 1, tzinfo=UTC))
    assert df.height > 0
    assert set(df["spread_source"].unique().to_list()) == {"model"}


def test_loader_prefers_completed_dukascopy_month(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    t0 = datetime(2024, 2, 5, 10, tzinfo=UTC)
    _duka_done_month("EURUSD", 2024, 2, _m1(t0, 30, 1.2000))
    store.write_month("EURUSD", hd.SIDE, 2024, 2, _m1(t0, 30, 1.1000))
    df = loader.load_mid("EURUSD", datetime(2024, 2, 1, tzinfo=UTC), datetime(2024, 3, 1, tzinfo=UTC))
    assert df["close"].min() > 1.19  # Dukascopy fiyatları


def test_loader_histdata_month_beats_partial_dukascopy_days(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    t0 = datetime(2024, 3, 5, 10, tzinfo=UTC)
    p = store.day_path("EURUSD", "BID", date(2024, 3, 5))
    p.parent.mkdir(parents=True, exist_ok=True)
    _m1(t0, 30, 1.2000).write_parquet(p)  # ay tamamlanmamış: yalnızca bir gün
    store.write_month("EURUSD", hd.SIDE, 2024, 3, _m1(t0, 30, 1.1000))
    df = loader.load_mid("EURUSD", datetime(2024, 3, 1, tzinfo=UTC), datetime(2024, 4, 1, tzinfo=UTC))
    assert df["close"].max() < 1.11  # ayın tamamı HistData'dan, kaynak karışmaz


def test_ask_not_paired_with_histdata_bid(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    t0 = datetime(2024, 4, 9, 10, tzinfo=UTC)
    store.write_month("EURUSD", hd.SIDE, 2024, 4, _m1(t0, 30, 1.1000))
    ask = store.day_path("EURUSD", "ASK", date(2024, 4, 9))
    ask.parent.mkdir(parents=True, exist_ok=True)
    _m1(t0, 30, 1.1050).write_parquet(ask)  # Dukascopy ASK (başka kaynak)
    df = loader.load_mid("EURUSD", datetime(2024, 4, 1, tzinfo=UTC), datetime(2024, 5, 1, tzinfo=UTC))
    assert set(df["spread_source"].unique().to_list()) == {"model"}
    assert df["spread"].max() < 0.001  # 50 pip'lik kaynaklar arası fark spread sayılmadı


def test_ask_still_paired_with_dukascopy_bid(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    t0 = datetime(2024, 5, 7, 10, tzinfo=UTC)
    _duka_done_month("EURUSD", 2024, 5, _m1(t0, 30, 1.1000))
    ask = store.day_path("EURUSD", "ASK", date(2024, 5, 7))
    ask.parent.mkdir(parents=True, exist_ok=True)
    _m1(t0, 30, 1.10007).write_parquet(ask)
    df = loader.load_mid("EURUSD", datetime(2024, 5, 1, tzinfo=UTC), datetime(2024, 6, 1, tzinfo=UTC))
    assert "ask" in df["spread_source"].unique().to_list()


def test_empty_everywhere_returns_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    df = loader.load_mid("EURUSD", datetime(2024, 6, 1, tzinfo=UTC), datetime(2024, 7, 1, tzinfo=UTC))
    assert df.is_empty()
    assert empty_frame().columns == ["ts", "open", "high", "low", "close", "volume"]
