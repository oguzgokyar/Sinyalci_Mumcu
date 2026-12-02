import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from src.common.clock import SimClock
from src.storage.db_manager import DatabaseManager


def test_audit_events_table_and_indexes_created(tmp_path):
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    with sqlite3.connect(db.sqlite_path) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(audit_events)").fetchall()}
        idxs = {r[1] for r in conn.execute("PRAGMA index_list(audit_events)").fetchall()}
    assert {
        "id", "ts", "category", "event_type", "severity",
        "symbol", "signal_uid", "trade_id", "source", "summary", "details_json",
    } <= cols
    assert {"idx_audit_ts", "idx_audit_cat_ts", "idx_audit_symbol", "idx_audit_uid", "idx_audit_trade"} <= idxs


def test_insert_query_timeline_and_prune(tmp_path):
    t0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    clock = SimClock(t0)
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)

    eid1 = db.insert_audit_event(
        category="SIGNAL",
        event_type="SIGNAL_CREATED",
        summary="XAUUSD BUY sinyali üretildi (85/100)",
        symbol="xauusd",
        signal_uid="#SIG-XAU-2611-AA11",
        details={"score": 85},
    )
    clock.set(clock.now() + timedelta(minutes=5))
    eid2 = db.insert_audit_event(
        category="TRADE",
        event_type="TRADE_OPENED",
        summary="XAUUSD BUY açıldı",
        symbol="XAUUSD",
        signal_uid="#SIG-XAU-2611-AA11",
        trade_id=7,
        details={"lot": 0.4},
    )
    clock.set(clock.now() + timedelta(days=40))
    db.insert_audit_event(
        category="SCAN",
        event_type="MANUAL_SCAN",
        summary="Manuel tarama tamamlandı",
        symbol="EURUSD",
    )
    old_ts = (clock.now() - timedelta(days=35)).isoformat()
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute(
            "INSERT INTO audit_events (ts, category, event_type, severity, summary) "
            "VALUES (?, 'SCAN', 'SCAN_HOURLY_SUMMARY', 'INFO', 'eski')",
            (old_ts,),
        )
        conn.commit()

    assert eid1 > 0 and eid2 > eid1

    res = db.query_audit_events(category="TRADE", symbol="XAUUSD", limit=10)
    assert res["total"] == 1
    assert res["items"][0]["trade_id"] == 7
    assert res["items"][0]["details"]["lot"] == 0.4

    tl = db.get_signal_timeline("#SIG-XAU-2611-AA11")
    assert [r["event_type"] for r in tl] == ["SIGNAL_CREATED", "TRADE_OPENED"]

    pruned = db.prune_audit_events(scan_days=30, default_days=180)
    assert pruned == 1
    assert db.query_audit_events(category="SCAN")["total"] == 1


def test_audit_logger_emits_callback_and_respects_disabled(tmp_path):
    from src.storage.event_logger import AuditLogger

    t0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=SimClock(t0))
    seen = []
    al = AuditLogger(db=db, on_event=seen.append)
    eid = al.log("SIGNAL", "SIGNAL_CREATED", "test sinyal", symbol="EURUSD", signal_uid="#SIG-1")
    assert eid is not None
    assert len(seen) == 1
    assert seen[0]["event_type"] == "SIGNAL_CREATED"

    al.enabled = False
    assert al.log("SIGNAL", "SIGNAL_CREATED", "yoksayılmalı") is None
    assert db.query_audit_events()["total"] == 1


def test_scan_diff_tracker_logs_only_changes_hourly_and_manual(tmp_path):
    from src.storage.event_logger import AuditLogger, ScanDiffTracker

    t0 = datetime(2026, 11, 30, 12, 5, tzinfo=timezone.utc)
    clock = SimClock(t0)
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    al = AuditLogger(db=db, clock=clock)
    tracker = ScanDiffTracker()

    cand = SimpleNamespace(ticker="XAUUSD", setup="NONE", score=20, reason="NO_ZONE")
    res1 = {
        "status": "success",
        "candidates_scanned": 1,
        "signals_created": 0,
        "trades_opened": 0,
        "trades_blocked": 0,
        "blocked": [],
        "trace": [{"symbol": "XAUUSD", "code": "NO_DIRECTION", "score": 20, "setup": "NONE"}],
    }

    tracker.record_cycle(al, [cand], res1, clock.now(), manual=False)
    assert db.query_audit_events(category="SCAN")["total"] == 2

    clock.set(clock.now() + timedelta(seconds=18))
    tracker.record_cycle(al, [cand], res1, clock.now(), manual=False)
    assert db.query_audit_events(category="SCAN")["total"] == 2

    clock.set(clock.now() + timedelta(seconds=18))
    cand2 = SimpleNamespace(ticker="XAUUSD", setup="NONE", score=40, reason="WAIT_ZONE")
    res2 = {**res1, "trace": [{"symbol": "XAUUSD", "code": "LOW_SCORE", "score": 40, "setup": "NONE"}]}
    tracker.record_cycle(al, [cand2], res2, clock.now(), manual=False)
    assert db.query_audit_events(event_type="SCAN_STATE_CHANGE")["total"] == 2

    tracker.record_cycle(al, [cand2], res2, clock.now(), manual=True)
    assert db.query_audit_events(event_type="MANUAL_SCAN")["total"] == 1


def test_autopilot_logs_signal_trade_open_and_sl_close(ap, monkeypatch):
    import asyncio
    import src.execution.autopilot_engine as ape
    from tests.helpers_ap import cand

    engine, db, screener, prices = ap
    t0 = datetime(2026, 11, 30, 12, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(ape, "_utcnow", lambda: t0)
    screener.next_candidates = [cand("GBPUSD", setup="BUY", score=85, price=1.3100, atr14=0.0020, bar_time=t0.isoformat())]
    prices["GBPUSD"] = 1.3100

    res = asyncio.run(engine.run_cycle(manual=True))
    assert res["trades_opened"] == 1

    sig_events = db.query_audit_events(category="SIGNAL")["items"]
    tr_open_events = db.query_audit_events(event_type="TRADE_OPENED")["items"]
    assert any(e["event_type"] == "SIGNAL_CREATED" for e in sig_events)
    assert len(tr_open_events) == 1
    assert tr_open_events[0]["symbol"] == "GBPUSD"

    prices["GBPUSD"] = 1.3000
    closed = engine.manage_positions()
    assert len(closed) == 1
    tr_close_events = db.query_audit_events(event_type="TRADE_CLOSED")["items"]
    assert len(tr_close_events) == 1
    assert tr_close_events[0]["details"]["reason"] == "SL_HIT"


def test_backtest_runner_disables_audit_logger(tmp_path):
    from src.backtest.runner import BacktestRunner, RunConfig

    cfg = RunConfig(
        symbols=["EURUSD"],
        start=datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc),
        end=datetime(2026, 11, 27, 11, 0, tzinfo=timezone.utc),
    )
    runner = BacktestRunner(market=None, cfg=cfg, workdir=tmp_path)
    runner._build_engine()
    assert runner.engine.audit_logger.enabled is False

