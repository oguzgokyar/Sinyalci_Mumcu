"""BT0 bağlantıları: canlı servisler kayıtları gerçekten yazıyor mu (canlı davranış değişmeden)."""
import asyncio
import json
from datetime import datetime, timezone

from helpers_ap import cand


def test_news_sync_archives_events(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_NEWS_ARCHIVE_DIR", str(tmp_path / "arch"))
    from src.ml.calendar_sync import CalendarSyncWorker
    from src.ml.news_service import NewsService
    ev = [{"title": "CPI", "country": "USD", "date": "2026-11-24T08:30:00-05:00", "impact": "High"}]
    w = CalendarSyncWorker(cache_path=tmp_path / "cal.json")
    monkeypatch.setattr(w, "_fetch_from_network", lambda: ev)
    svc = NewsService(worker=w)
    asyncio.run(svc.sync(force=True))
    files = list((tmp_path / "arch").glob("*.json"))
    assert len(files) == 1 and json.loads(files[0].read_text())["events"] == ev
    assert len(svc.guard.events) == 1  # bekçi yine yükleniyor


def test_news_archive_error_does_not_break_guard(tmp_path, monkeypatch):
    import src.ml.news_service as ns
    from src.ml.calendar_sync import CalendarSyncWorker
    ev = [{"title": "CPI", "country": "USD", "date": "2026-11-24T08:30:00-05:00", "impact": "High"}]
    w = CalendarSyncWorker(cache_path=tmp_path / "cal.json")
    monkeypatch.setattr(w, "_fetch_from_network", lambda: ev)
    monkeypatch.setattr(ns, "archive_news", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    svc = ns.NewsService(worker=w)
    asyncio.run(svc.sync(force=True))
    assert len(svc.guard.events) == 1


def test_run_cycle_writes_journal_line(ap, tmp_path, monkeypatch):
    import gzip
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path / "j"))
    engine, db, screener, prices = ap
    engine.toggle_autopilot(True)
    screener.next_candidates = [cand(ticker="EURUSD", price=1.1, score=80, setup="BUY")]
    prices["EURUSD"] = 1.1
    asyncio.run(engine.run_cycle())
    files = list((tmp_path / "j").glob("*.jsonl.gz"))
    assert len(files) == 1
    with gzip.open(files[0], "rt") as f:
        rec = json.loads(f.readline())
    assert rec["candidates"][0]["ticker"] == "EURUSD"
    assert rec["prices"]["EURUSD"] == 1.1
    assert rec["result"]["trades_opened"] == 1
    assert set(rec["state"]) >= {"open", "cooldowns", "locked"}


def test_journal_failure_does_not_break_cycle(ap, monkeypatch):
    engine, db, screener, prices = ap
    monkeypatch.setattr(engine.journal, "write", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    screener.next_candidates = []
    res = asyncio.run(engine.run_cycle())
    assert res["status"] in ("success", "circuit_breaker_active")
