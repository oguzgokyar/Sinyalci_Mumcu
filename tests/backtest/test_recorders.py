import gzip
import json
from datetime import datetime, timedelta, timezone

import polars as pl

from src.backtest import recorder
from src.backtest.paths import journal_dir, market_dir, news_archive_dir


def _raw_bars(n, start, step_min, open_last=True):
    bars = []
    for i in range(n):
        t = start + timedelta(minutes=step_min * i)
        bars.append({"openTime": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "open": 1.0 + i, "high": 2.0 + i,
                     "low": 0.5 + i, "close": 1.5 + i, "tickVolume": 10, "isOpen": open_last and i == n - 1})
    return list(reversed(bars))  # Biquote en yeni mumu önce verir


def test_recorder_appends_closed_bars_only(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    start = datetime(2026, 11, 27, 8, tzinfo=timezone.utc)
    fetch = lambda sym, iv, limit: _raw_bars(4, start, 60)
    n = recorder.record_biquote(["EURUSD"], intervals=("1h",), fetch=fetch)
    df = pl.read_parquet(tmp_path / "biquote" / "EURUSD" / "1h" / "2026-11.parquet")
    assert n == 3 and df.height == 3
    assert df["ts"].max() == start + timedelta(hours=2)  # oluşan (isOpen) mum kaydedilmedi


def test_recorder_dedupes(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    start = datetime(2026, 11, 27, 8, tzinfo=timezone.utc)
    recorder.record_biquote(["EURUSD"], intervals=("1h",), fetch=lambda s, i, l: _raw_bars(4, start, 60))
    added = recorder.record_biquote(["EURUSD"], intervals=("1h",), fetch=lambda s, i, l: _raw_bars(5, start, 60))
    df = pl.read_parquet(tmp_path / "biquote" / "EURUSD" / "1h" / "2026-11.parquet")
    assert added == 1 and df.height == 4 and df["ts"].is_unique().all()


def test_recorder_survives_fetch_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))

    def boom(*a):
        raise OSError("ağ yok")

    assert recorder.record_biquote(["EURUSD"], intervals=("1h",), fetch=boom) == 0


def test_news_archive_written_once_per_week_version(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_NEWS_ARCHIVE_DIR", str(tmp_path))
    ev = [{"title": "CPI", "country": "USD", "date": "2026-11-24T08:30:00-05:00", "impact": "High"}]
    now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    p1 = recorder.archive_news(ev, now=now)
    assert p1 is not None and p1.name == "2026-W48.json"
    assert recorder.archive_news(ev, now=now) is None  # aynı içerik tekrar yazılmaz
    ev2 = ev + [{"title": "GDP", "country": "USD", "date": "2026-11-25T08:30:00-05:00", "impact": "High"}]
    assert recorder.archive_news(ev2, now=now) == p1
    assert json.loads(p1.read_text())["events"] == ev2


def test_journal_line_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    w = recorder.JournalWriter()
    now = datetime(2026, 11, 27, 12, 0, 18, tzinfo=timezone.utc)
    w.write({"ts": now.isoformat(), "candidates": [], "result": {"status": "success"}}, now=now)
    w.write({"ts": now.isoformat(), "candidates": [], "result": {"status": "busy"}}, now=now)
    with gzip.open(tmp_path / "2026-11-27.jsonl.gz", "rt") as f:
        lines = [json.loads(x) for x in f]
    assert [l["result"]["status"] for l in lines] == ["success", "busy"]
    assert all(l["v"] == recorder.JOURNAL_VERSION for l in lines)


def test_journal_rotation(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    old = tmp_path / "2026-10-01.jsonl.gz"
    keep = tmp_path / "2026-11-20.jsonl.gz"
    for p in (old, keep):
        with gzip.open(p, "wt") as f:
            f.write("{}\n")
    recorder.JournalWriter(retention_days=30).write({"ts": "x"}, now=datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert not old.exists() and keep.exists()


def test_journal_bars_stored_only_when_closed_set_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    w = recorder.JournalWriter()
    closed = [{"t": "2026-11-27T10:00:00+00:00", "o": 1, "h": 2, "l": 0.5, "c": 1.5}]
    forming = {"t": "2026-11-27T11:00:00+00:00", "o": 1.5, "h": 1.6, "l": 1.4, "c": 1.55}
    a = w.bars_entry("EURUSD", closed, forming)
    b = w.bars_entry("EURUSD", closed, forming)
    assert "closed" in a and "closed" not in b and a["closed_hash"] == b["closed_hash"]
