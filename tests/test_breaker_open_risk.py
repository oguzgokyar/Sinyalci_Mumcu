"""E12 — Devre kesici açık pozisyonların SL riskini hesaba katar."""
import asyncio
from datetime import datetime, timezone

from helpers_ap import FakeScreener, cand, open_trade
from src.common.clock import SimClock
from src.common.settings_schema import CircuitBreakerConfig
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager

UTC = timezone.utc
NOW = datetime(2026, 11, 25, 10, 5, tzinfo=UTC)
PX = {"GBPUSD": 1.3100, "EURUSD": 1.1000, "XAUUSD": 3500.0}


def _make(tmp_path, include_open=True):
    clock = SimClock(NOW)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    db.set_kv("circuit_breaker_config", CircuitBreakerConfig(include_open_stop_risk=include_open).model_dump_json())
    eng = AutopilotEngine(db=db, screener=FakeScreener(), clock=clock,
                          price_source=lambda s: PX.get(s.upper()), rollover_fn=lambda dt: False)
    eng.news_service.blocks_new_trade = lambda *a, **k: None
    return eng, db


def test_open_stop_risk_locks_new_trades_without_double_counting_floating(tmp_path):
    eng, db = _make(tmp_path, include_open=True)
    open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3050, tp=1.3200, lot=1.0)
    open_trade(db, symbol="EURUSD", direction="BUY", entry=1.1000, sl=1.0950, tp=1.1100, lot=1.0)
    open_trade(db, symbol="XAUUSD", direction="BUY", entry=3500.0, sl=3490.0, tp=3520.0, lot=0.5)
    PX["GBPUSD"] = 1.3120  # +$200 yüzen kâr
    s = eng.get_operations_summary()
    assert s.daily_net_pnl == 200.0
    assert s.open_stop_risk_usd == 1500.0
    assert s.daily_circuit_breaker_active is True

    eng_old, db_old = _make(tmp_path / "old", include_open=False)
    open_trade(db_old, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3050, tp=1.3200, lot=1.0)
    open_trade(db_old, symbol="EURUSD", direction="BUY", entry=1.1000, sl=1.0950, tp=1.1100, lot=1.0)
    open_trade(db_old, symbol="XAUUSD", direction="BUY", entry=3500.0, sl=3490.0, tp=3520.0, lot=0.5)
    assert eng_old.get_operations_summary().daily_circuit_breaker_active is False


def test_open_risk_lock_still_manages_open_positions(tmp_path):
    eng, db = _make(tmp_path, include_open=True)
    open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3050, tp=1.3200, lot=1.0)
    open_trade(db, symbol="EURUSD", direction="BUY", entry=1.1000, sl=1.0950, tp=1.1100, lot=1.0)
    open_trade(db, symbol="XAUUSD", direction="BUY", entry=3500.0, sl=3490.0, tp=3520.0, lot=0.5)
    PX["GBPUSD"] = 1.3205  # TP1 üstünde
    eng.screener.next_candidates = [cand("GBPUSD", price=1.3205, atr14=0.0020, bar_time=NOW.replace(minute=0).isoformat())]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_closed"] == 1
