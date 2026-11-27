"""HistData indirme planı, arşiv içe alma, parite (saat kayması) ve Dukascopy iş listesinin HistData'ya uyumu."""
import importlib.util
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from src.backtest.market_data import histdata as hd
from src.backtest.market_data import store

ROOT = Path(__file__).resolve().parents[2]
UTC = timezone.utc


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_plan_archives_yearly_for_past_and_monthly_for_current_year():
    f = _script("bt_fetch_histdata")
    plan = f.plan_archives(["EURUSD"], date(2025, 11, 1), date(2026, 3, 15), done=lambda s, y, m: False)
    assert ("EURUSD", 2025, None) in plan
    assert ("EURUSD", 2026, 1) in plan and ("EURUSD", 2026, 2) in plan
    assert ("EURUSD", 2026, 3) not in plan  # içinde bulunulan ay tamamlanmadı


def test_plan_skips_done_years_and_months():
    f = _script("bt_fetch_histdata")
    done = lambda s, y, m: y == 2025 or (y, m) == (2026, 1)  # noqa: E731
    plan = f.plan_archives(["EURUSD"], date(2025, 11, 1), date(2026, 3, 15), done=done)
    assert plan == [("EURUSD", 2026, 2)]


def test_ingest_writes_months_from_start(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    f = _script("bt_fetch_histdata")
    csv = b"20241031 180000;1;1;1;1;0\n20241130 120000;2;2;2;2;0\n20241231 120000;3;3;3;3;0\n"
    written = f.ingest("EURUSD", csv, start=date(2024, 11, 1), main_months={(2024, m) for m in range(1, 13)})
    assert written == {(2024, 11): 1, (2024, 12): 1}
    assert not store.is_month_done("EURUSD", hd.SIDE, 2024, 10)
    assert store.is_month_done("EURUSD", hd.SIDE, 2024, 12)


def test_ingest_spill_into_next_month_merges_and_is_not_done(tmp_path, monkeypatch):
    """Mart arşivinin son akşamı (EDT 31.03 20:00) UTC'de 1 Nisan 00:00'a düşer: Nisan'a eklenir,
    Nisan 'tamamlandı' sayılmaz; Nisan arşivi gelince parça kaybolmaz."""
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    f = _script("bt_fetch_histdata")
    mar = b"20260330 120000;1;1;1;1;0\n20260331 200000;2;2;2;2;0\n"
    f.ingest("EURUSD", mar, start=date(2026, 1, 1), main_months={(2026, 3)})
    assert store.is_month_done("EURUSD", hd.SIDE, 2026, 3)
    assert not store.is_month_done("EURUSD", hd.SIDE, 2026, 4)
    apr = b"20260401 120000;3;3;3;3;0\n"
    f.ingest("EURUSD", apr, start=date(2026, 1, 1), main_months={(2026, 4)})
    df = pl.read_parquet(store.month_path("EURUSD", hd.SIDE, 2026, 4))
    assert df.height == 2  # 1 Nisan 00:00 UTC (Mart'tan) + 1 Nisan 16:00 UTC
    assert store.is_month_done("EURUSD", hd.SIDE, 2026, 4)


def test_ingest_spill_arriving_after_month_done_is_merged(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    f = _script("bt_fetch_histdata")
    f.ingest("EURUSD", b"20260401 120000;3;3;3;3;0\n", start=date(2026, 1, 1), main_months={(2026, 4)})
    f.ingest("EURUSD", b"20260331 200000;2;2;2;2;0\n", start=date(2026, 1, 1), main_months={(2026, 3)})
    assert pl.read_parquet(store.month_path("EURUSD", hd.SIDE, 2026, 4)).height == 2
    assert store.is_month_done("EURUSD", hd.SIDE, 2026, 4)


def test_parity_finds_zero_shift_when_aligned():
    t0 = datetime(2026, 7, 6, 8, tzinfo=UTC)
    rows = [(t0 + timedelta(minutes=i), 1.1 + 0.0003 * ((i * 7) % 13)) for i in range(600)]
    a = pl.DataFrame(rows, schema=["ts", "close"], orient="row").with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
    b = a.with_columns(pl.col("close") + 0.00001)
    r = hd.parity(a, b)
    assert r["best_shift_min"] == 0 and r["n"] > 500


def test_parity_detects_one_hour_shift():
    t0 = datetime(2026, 7, 6, 8, tzinfo=UTC)
    rows = [(t0 + timedelta(minutes=i), 1.1 + 0.0003 * ((i * 7) % 13)) for i in range(600)]
    a = pl.DataFrame(rows, schema=["ts", "close"], orient="row").with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
    b = a.with_columns(pl.col("ts") + pl.duration(hours=1))
    assert hd.parity(a, b)["best_shift_min"] == 60


def test_dukascopy_jobs_only_sample_bid_days_when_histdata_month_done():
    f = _script("bt_fetch")
    today = date(2026, 11, 27)
    hd_done = lambda s, y, m: (y, m) == (2024, 3)  # noqa: E731
    jobs = f.build_jobs(["EURUSD"], date(2024, 3, 1), today, recon_days=0, full_ask=False, hd_done=hd_done)
    mar_bid = [d for s, side, d in jobs if side == "BID" and (d.year, d.month) == (2024, 3)]
    mar_ask = [d for s, side, d in jobs if side == "ASK" and (d.year, d.month) == (2024, 3)]
    apr_bid = [d for s, side, d in jobs if side == "BID" and (d.year, d.month) == (2024, 4)]
    assert sorted(mar_bid) == sorted(mar_ask) == sorted(store.sample_days(2024, 3, today))
    assert len(apr_bid) == len(store.trading_days(2024, 4, today))  # HistData yok: tam ay


def test_dukascopy_jobs_unchanged_without_histdata():
    f = _script("bt_fetch")
    today = date(2026, 11, 27)
    a = f.build_jobs(["EURUSD"], date(2024, 3, 1), today, recon_days=2, full_ask=False)
    b = f.build_jobs(["EURUSD"], date(2024, 3, 1), today, recon_days=2, full_ask=False, hd_done=lambda *a: False)
    assert a == b
