import lzma
import struct
from datetime import date, datetime, timezone

import polars as pl
import pytest

from src.backtest import paths
from src.backtest.market_data import store
from src.backtest.market_data.dukascopy import DataUnavailable


def _bi5(rows):
    return lzma.compress(b"".join(struct.pack(">5if", *r) for r in rows), format=lzma.FORMAT_ALONE)


def _fake_fetcher(log, fail_on=None):
    def fetch(symbol, day, side, **kw):
        log.append((symbol, day, side))
        if fail_on and day == fail_on:
            raise DataUnavailable("503")
        base = 110000 if side == "BID" else 110010
        return _bi5([(m * 60, base, base + 1, base - 1, base + 2, 1.0) for m in range(3)])
    return fetch


def test_market_dir_isolated_in_tests():
    assert "sinyalci_test_" in str(paths.market_dir())


def test_trading_days_skip_saturday_and_today():
    days = store.trading_days(2026, 11, today=date(2026, 11, 27))
    assert date(2026, 11, 7) not in days  # Cumartesi
    assert max(days) == date(2026, 11, 26)  # bugün dahil değil (gün dosyası tamamlanmadı)


def test_download_month_writes_parquet_and_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    log = []
    n = store.download_month("EURUSD", "BID", 2026, 2, fetcher=_fake_fetcher(log), today=date(2026, 11, 27))
    assert n == 24 * 3  # Şubat 2026: 28 gün − 4 Cumartesi; fikstür her güne 3 mum verir
    p = tmp_path / "m1" / "EURUSD" / "BID" / "2026-02.parquet"
    assert p.exists() and p.with_suffix(".done").exists()
    assert not list((tmp_path / "m1" / "EURUSD" / "BID").glob("days/*"))  # gün dosyaları birleştirilip silindi


def test_progress_survives_failed_day(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    log = []
    with pytest.raises(DataUnavailable):
        store.download_month("EURUSD", "BID", 2026, 2, fetcher=_fake_fetcher(log, fail_on=date(2026, 2, 12)),
                             today=date(2026, 11, 27))
    done_before = len(log) - 1
    log2 = []
    store.download_month("EURUSD", "BID", 2026, 2, fetcher=_fake_fetcher(log2), today=date(2026, 11, 27))
    assert date(2026, 2, 2) not in [d for _, d, _ in log2]  # inmiş günler yeniden istenmez
    assert len(log2) == 24 - done_before


def test_resume_skips_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    log = []
    store.download_month("EURUSD", "BID", 2026, 2, fetcher=_fake_fetcher(log), today=date(2026, 11, 27))
    first = len(log)
    store.download_month("EURUSD", "BID", 2026, 2, fetcher=_fake_fetcher(log), today=date(2026, 11, 27))
    assert len(log) == first


def test_current_month_not_compacted_but_loadable(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    log = []
    store.download_month("EURUSD", "BID", 2026, 11, fetcher=_fake_fetcher(log), today=date(2026, 11, 27))
    assert not (tmp_path / "m1" / "EURUSD" / "BID" / "2026-11.done").exists()
    assert max(d for _, d, _ in log) == date(2026, 11, 26)
    df = store.load_m1("EURUSD", "BID", datetime(2026, 11, 1, tzinfo=timezone.utc), datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert df.height == len(log) * 3


def test_sample_days_two_per_month():
    days = store.sample_days(2026, 2, today=date(2026, 11, 27), per_month=2)
    assert len(days) == 2 and all(d.weekday() in (1, 2) for d in days)


def test_load_range_spans_months_and_filters_flat(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    d = tmp_path / "m1" / "EURUSD" / "BID"
    d.mkdir(parents=True)
    ts = [datetime(2026, 1, 31, 23, 59, tzinfo=timezone.utc), datetime(2026, 2, 1, 22, 0, tzinfo=timezone.utc),
          datetime(2026, 2, 1, 22, 1, tzinfo=timezone.utc)]
    mk = lambda t, o, h, l, c, v: pl.DataFrame({"ts": [t], "open": [o], "high": [h], "low": [l], "close": [c], "volume": [v]}).with_columns(pl.col("ts").dt.cast_time_unit("ms"))
    mk(ts[0], 1.1, 1.2, 1.0, 1.1, 1.0).write_parquet(d / "2026-01.parquet")
    pl.concat([mk(ts[1], 1.1, 1.1, 1.1, 1.1, 0.0), mk(ts[2], 1.1, 1.2, 1.0, 1.15, 2.0)]).write_parquet(d / "2026-02.parquet")
    df = store.load_m1("EURUSD", "BID", datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 3, 1, tzinfo=timezone.utc))
    assert df["ts"].to_list() == [ts[0], ts[2]]  # düz ve hacimsiz mum elendi


def test_manifest_hash_stable(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    store.download_month("EURUSD", "BID", 2026, 2, fetcher=_fake_fetcher([]), today=date(2026, 11, 27))
    h1 = store.manifest_hash()
    assert h1 == store.manifest_hash() and len(h1) == 64


def test_pacer_backs_off_and_recovers():
    p = store.Pacer(base=3, max_wait=600)
    assert p.on_fail() == 30 and p.on_fail() == 60 and p.on_fail() == 120
    for _ in range(10):
        p.on_fail()
    assert p.on_fail() == 600
    assert p.on_success() == 3
