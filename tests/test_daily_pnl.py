"""A8 — Günlük kâr/zarar her gün sıfırlanır; her gün kalıcı olarak daily_pnl tablosuna kaydedilir."""
import sqlite3
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

from helpers_ap import open_trade
from src.execution.autopilot_engine import compute_day_start, day_label

UTC = timezone.utc


def _closed(db, pnl, exit_dt, symbol="GBPUSD", reason=None, entry_dt=None):
    tid = open_trade(db, symbol=symbol)
    reason = reason or ("TP1_HIT" if pnl > 0 else "SL_HIT")
    db.close_trade(tid, exit_price=1.3100, pnl=pnl, exit_reason=reason)
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE trades SET exit_time=?, entry_time=? WHERE id=?",
                     (exit_dt.isoformat(), (entry_dt or exit_dt - timedelta(minutes=30)).isoformat(), tid))
        conn.commit()
    return tid


def _tsi(engine):
    engine.circuit_cfg = engine.circuit_cfg.model_copy(update={"day_boundary": "tsi"})


def test_tsi_boundary_and_labels():
    t = datetime(2026, 11, 25, 22, 30, tzinfo=UTC)  # TSİ 26.11 01:30
    assert compute_day_start(t, "tsi") == datetime(2026, 11, 25, 21, 0, tzinfo=UTC)
    assert day_label(compute_day_start(t, "tsi"), "tsi") == "2026-11-26"
    t2 = datetime(2026, 11, 25, 20, 59, tzinfo=UTC)  # TSİ 25.11 23:59
    assert compute_day_start(t2, "tsi") == datetime(2026, 11, 24, 21, 0, tzinfo=UTC)
    assert day_label(compute_day_start(t2, "tsi"), "tsi") == "2026-11-25"
    assert day_label(datetime(2026, 11, 24, 22, 0, tzinfo=UTC), "broker") == "2026-11-25"
    assert day_label(datetime(2026, 11, 25, 0, 0, tzinfo=UTC), "utc") == "2026-11-25"


def test_new_day_resets_daily_cards(ap):
    engine, db, _, _ = ap
    _tsi(engine)
    start = compute_day_start(datetime.now(UTC), "tsi")
    _closed(db, -800.0, start - timedelta(minutes=1))  # dün (TSİ)
    _closed(db, 150.0, start + timedelta(minutes=1))   # bugün
    s = engine.get_operations_summary()
    assert s.daily_loss_usd == 0.0
    assert s.daily_profit_usd == pytest.approx(150.0)


def test_rollover_finalizes_previous_day(ap):
    engine, db, _, _ = ap
    _tsi(engine)
    d1 = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)  # TSİ 20.11
    _closed(db, 600.0, d1, symbol="XAUUSD")
    _closed(db, -200.0, d1 + timedelta(hours=1))
    engine.update_daily_ledger(now=d1 + timedelta(hours=2))
    row = db.get_daily_row("2026-11-20")
    assert row["finalized"] == 0
    engine.update_daily_ledger(now=d1 + timedelta(days=1))
    row = db.get_daily_row("2026-11-20")
    assert row["finalized"] == 1
    assert row["realized_profit"] == pytest.approx(600.0)
    assert row["realized_loss"] == pytest.approx(-200.0)
    assert row["realized_net"] == pytest.approx(400.0)
    assert row["win_count"] == 1 and row["loss_count"] == 1
    assert row["by_symbol"]["XAUUSD"]["pnl"] == pytest.approx(600.0)
    assert row["by_exit_reason"]["SL_HIT"]["n"] == 1
    assert db.get_daily_row("2026-11-21")["finalized"] == 0


def test_intraday_min_max_tracked(ap):
    engine, db, _, prices = ap
    _tsi(engine)
    open_trade(db, entry=1.3100)
    prices["GBPUSD"] = 1.3090  # -100
    engine.update_daily_ledger()
    prices["GBPUSD"] = 1.3115  # +150
    engine.update_daily_ledger()
    prices["GBPUSD"] = 1.3100
    engine.update_daily_ledger()
    row = db.get_daily_row(day_label(compute_day_start(datetime.now(UTC), "tsi"), "tsi"))
    assert row["intraday_min_net"] == pytest.approx(-100.0)
    assert row["intraday_max_net"] == pytest.approx(150.0)
    assert row["open_positions_at_close"] == 1


def test_breaker_trigger_time_recorded_once(ap):
    engine, db, _, _ = ap
    _tsi(engine)
    start = compute_day_start(datetime.now(UTC), "tsi")
    _closed(db, -2000.0, start + timedelta(minutes=5))
    engine.update_daily_ledger()
    key = day_label(start, "tsi")
    first = db.get_daily_row(key)
    assert first["breaker_triggered"] == 1 and first["breaker_triggered_at"]
    engine.update_daily_ledger()
    assert db.get_daily_row(key)["breaker_triggered_at"] == first["breaker_triggered_at"]


def test_backfill_missing_days_from_trades(ap):
    engine, db, _, _ = ap
    _tsi(engine)
    _closed(db, -300.0, datetime(2026, 11, 24, 15, 0, tzinfo=UTC))
    _closed(db, 500.0, datetime(2026, 11, 25, 15, 0, tzinfo=UTC))
    _closed(db, -100.0, datetime(2026, 11, 25, 22, 0, tzinfo=UTC))  # TSİ 26.11 01:00 -> 26.11
    engine.update_daily_ledger(now=datetime(2026, 11, 27, 9, 0, tzinfo=UTC))
    r24, r25, r26 = (db.get_daily_row(f"2026-11-2{d}") for d in (4, 5, 6))
    assert r24["realized_net"] == pytest.approx(-300.0) and r24["backfilled"] == 1 and r24["finalized"] == 1
    assert r25["realized_net"] == pytest.approx(500.0)
    assert r26["realized_net"] == pytest.approx(-100.0)
    assert r24["intraday_min_net"] is None


def test_startup_finalizes_stale_rows(ap):
    from src.execution.autopilot_engine import AutopilotEngine
    engine, db, screener, _ = ap
    _tsi(engine)
    d1 = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    _closed(db, 100.0, d1)
    engine.update_daily_ledger(now=d1)
    engine2 = AutopilotEngine(db=db, screener=screener)
    _tsi(engine2)
    engine2.update_daily_ledger(now=d1 + timedelta(days=3))
    assert db.get_daily_row("2026-11-20")["finalized"] == 1


def test_wallet_reset_keeps_daily_history(ap):
    engine, db, _, _ = ap
    _tsi(engine)
    _closed(db, 100.0, datetime(2026, 11, 20, 10, 0, tzinfo=UTC))
    engine.update_daily_ledger(now=datetime(2026, 11, 22, 10, 0, tzinfo=UTC))
    engine.reset_wallet(50000.0)
    assert db.get_daily_row("2026-11-20") is not None


def test_start_and_end_balance(ap):
    engine, db, _, _ = ap
    _tsi(engine)
    _closed(db, -1000.0, datetime(2026, 11, 19, 10, 0, tzinfo=UTC))
    _closed(db, 300.0, datetime(2026, 11, 20, 10, 0, tzinfo=UTC))
    engine.update_daily_ledger(now=datetime(2026, 11, 21, 10, 0, tzinfo=UTC))
    row = db.get_daily_row("2026-11-20")
    assert row["start_balance"] == pytest.approx(49000.0)
    assert row["end_balance"] == pytest.approx(49300.0)


def test_daily_stats_api_range(ap, monkeypatch):
    import src.api.routes as routes
    from src.api.main import create_app
    engine, db, _, _ = ap
    _tsi(engine)
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)
    _closed(db, 100.0, datetime(2026, 11, 20, 10, 0, tzinfo=UTC))
    _closed(db, -50.0, datetime(2026, 11, 21, 10, 0, tzinfo=UTC))
    engine.update_daily_ledger(now=datetime(2026, 11, 23, 10, 0, tzinfo=UTC))
    client = TestClient(create_app())
    rows = client.get("/api/v1/daily-stats", params={"from": "2026-11-20", "to": "2026-11-21"}).json()["days"]
    assert [r["day"] for r in rows] == ["2026-11-20", "2026-11-21"]
    today = client.get("/api/v1/daily-stats/today").json()
    assert today["day"] == day_label(compute_day_start(datetime.now(UTC), "tsi"), "tsi")
