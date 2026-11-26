"""A3 — Otomatik ve elle tüm kapanışlar aynı yeniden giriş bekleme süresini başlatır ve süre kalıcıdır."""
import asyncio
from datetime import datetime, timezone, timedelta

import pytest

from helpers_ap import open_trade, cand


def _expiry(engine, sym="GBPUSD"):
    return engine.symbol_cooldowns[sym]


def test_sl_exit_sets_cooldown(ap):
    engine, db, _, prices = ap
    open_trade(db)
    prices["GBPUSD"] = 1.3070
    engine.manage_positions()
    assert db.get_closed_trades(limit=1)[0]["exit_reason"] == "SL_HIT"
    assert engine.is_in_cooldown("GBPUSD")


def test_tp_exit_sets_cooldown(ap):
    engine, db, _, prices = ap
    open_trade(db)
    prices["GBPUSD"] = 1.3145
    engine.manage_positions()
    assert db.get_closed_trades(limit=1)[0]["exit_reason"] == "TP1_HIT"
    assert engine.is_in_cooldown("GBPUSD")


def test_manual_and_auto_same_duration(ap):
    engine, db, _, prices = ap
    engine.reentry_cooldown_min = 15.0
    open_trade(db, symbol="GBPUSD")
    prices["GBPUSD"] = 1.3070
    engine.manage_positions()
    tid = open_trade(db, symbol="EURUSD", entry=1.0900, sl=1.0880, tp=1.0940)
    prices["EURUSD"] = 1.0905
    engine.close_single_position(tid)
    now = datetime.now(timezone.utc)
    for sym in ("GBPUSD", "EURUSD"):
        left = (_expiry(engine, sym) - now).total_seconds() / 60
        assert 14.5 < left <= 15.0


def test_no_reentry_after_sl_next_cycle(ap):
    engine, db, screener, prices = ap
    engine.reentry_cooldown_min = 15.0
    open_trade(db)
    prices["GBPUSD"] = 1.3070  # SL'in altında: aynı döngüde kapanır
    screener.next_candidates = [cand(price=1.3070, atr14=0.0020)]
    asyncio.run(engine.run_cycle())
    asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []


def test_cooldown_persists_across_engine_restart(ap):
    from src.execution.autopilot_engine import AutopilotEngine
    engine, db, screener, prices = ap
    engine.reentry_cooldown_min = 15.0
    engine.set_symbol_cooldown("XAUUSD")
    engine2 = AutopilotEngine(db=db, screener=screener)
    assert engine2.is_in_cooldown("XAUUSD")


def test_expired_cooldowns_are_dropped_on_load(ap):
    from src.execution.autopilot_engine import AutopilotEngine
    engine, db, screener, _ = ap
    engine.set_symbol_cooldown("XAUUSD", minutes=-1)
    engine2 = AutopilotEngine(db=db, screener=screener)
    assert "XAUUSD" not in engine2.symbol_cooldowns
