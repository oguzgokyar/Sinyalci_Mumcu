"""Otopilot <-> Sinyal Yaşam Döngüsü entegrasyon testleri (ağ erişimi yok, geçici DB)."""
import asyncio
from datetime import datetime, timezone, timedelta

import pytest

import src.execution.autopilot_engine as ape
import src.ingestion.live_feed as live_feed
from src.common.settings_schema import SignalLifecycleConfig
from src.execution.autopilot_engine import AutopilotEngine
from src.execution.screener_engine import ScreenerCandidate
from src.storage.db_manager import DatabaseManager


class FakeScreener:
    DEFAULT_WATCHLIST = ["GBPUSD"]

    def __init__(self):
        self.watchlist = list(self.DEFAULT_WATCHLIST)
        self.cached_radar = {}
        self.last_scan_time = None
        self.next_candidates = []

    async def scan_all(self, timeframe=None):
        self.last_scan_time = datetime.now(timezone.utc)
        return list(self.next_candidates)


def cand(ticker="GBPUSD", setup="BUY", score=80, price=1.3100):
    return ScreenerCandidate(
        ticker=ticker, price=price, setup=setup, score=score, reason="test",
        rsi=50.0, ema10=price, sma50=price, updated_at=datetime.now(timezone.utc).isoformat(),
    )


@pytest.fixture
def env(tmp_path, monkeypatch):
    prices = {}
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    monkeypatch.setattr(ape, "is_in_rollover_window", lambda dt=None: False)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    screener = FakeScreener()
    engine = AutopilotEngine(db=db, screener=screener)
    monkeypatch.setattr(engine.news_guard, "is_in_blackout", lambda *a, **k: False)
    return engine, db, screener, prices


def run(engine):
    return asyncio.run(engine.run_cycle())


def _active_signal(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3080, tp1=1.3140,
                   expires_in_min=30):
    exp = (datetime.now(timezone.utc) + timedelta(minutes=expires_in_min)).isoformat()
    return db.record_signal(
        symbol=symbol, direction=direction, entry_price=entry, stop_loss=sl,
        take_profit_1=tp1, take_profit_2=tp1 + (tp1 - entry), score=80, reason="t",
        expires_at=exp,
    )


# ---------- Faz 0.1 ----------

def test_autopilot_marks_signal_executed(env):
    engine, db, screener, prices = env
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand()]
    run(engine)
    assert len(db.get_signals(status="EXECUTED")) == 1
    assert len(db.get_signals(status="ACTIVE")) == 0
    assert len(db.get_open_trades()) == 1


def test_new_signal_gets_expires_at(env):
    engine, db, screener, prices = env
    engine.enabled = False  # sadece sinyal üretilsin
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand()]
    run(engine)
    sig = db.get_signals(status="ACTIVE")[0]
    created = datetime.fromisoformat(sig["created_at"])
    expires = datetime.fromisoformat(sig["expires_at"])
    assert timedelta(0) < expires - created <= timedelta(minutes=60)


# ---------- Faz 2.1: süpürücü ----------

def test_sweep_expires_old_signal(env):
    engine, db, screener, prices = env
    prices["GBPUSD"] = 1.3101
    sid = _active_signal(db, expires_in_min=-1)
    run(engine)
    sig = db.get_signal(sid)
    assert sig["status"] == "EXPIRED"
    assert sig["invalidation_reason"] == "TTL_EXPIRED"


def test_sweep_expires_on_price_drift(env):
    engine, db, screener, prices = env
    prices["GBPUSD"] = 1.3108  # +0.40R
    sid = _active_signal(db)
    res = run(engine)
    assert db.get_signal(sid)["invalidation_reason"] == "PRICE_DRIFT"
    assert res["signals_expired"] == 1


def test_sweep_runs_during_circuit_breaker(env):
    engine, db, screener, prices = env
    tid = db.record_trade(symbol="EURUSD", direction="BUY", entry_price=1.1, stop_loss=1.09,
                          take_profit=1.12, lot_size=1.0)
    db.close_trade(tid, exit_price=1.08, pnl=-5000.0, exit_reason="SL_HIT")
    prices["GBPUSD"] = 1.3108
    sid = _active_signal(db)
    res = run(engine)
    assert res["status"] == "circuit_breaker_active"
    assert db.get_signal(sid)["status"] == "EXPIRED"


def test_setup_loss_needs_grace_scans(env):
    engine, db, screener, prices = env
    engine.enabled = False
    prices["GBPUSD"] = 1.3101
    sid = _active_signal(db)
    screener.next_candidates = [cand(setup="NONE", score=40)]
    run(engine)
    run(engine)
    assert db.get_signal(sid)["status"] == "ACTIVE"
    run(engine)
    sig = db.get_signal(sid)
    assert sig["status"] == "EXPIRED"
    assert sig["invalidation_reason"] == "SETUP_INVALIDATED"


def test_setup_recovery_resets_miss_counter(env):
    engine, db, screener, prices = env
    engine.enabled = False
    prices["GBPUSD"] = 1.3101
    sid = _active_signal(db)
    screener.next_candidates = [cand(setup="NONE", score=40)]
    run(engine)
    run(engine)
    screener.next_candidates = [cand(setup="BUY", score=70)]
    run(engine)
    assert db.get_signal(sid)["setup_miss_count"] == 0


def test_sweep_skips_when_no_live_price(env):
    engine, db, screener, prices = env
    # Canlı fiyat yok; radar önbelleğinde uzak bir fiyat var -> önbellekle karar verilmemeli
    screener.cached_radar["GBPUSD"] = cand(price=1.3200)
    sid = _active_signal(db)
    run(engine)
    assert db.get_signal(sid)["status"] == "ACTIVE"


def test_disabled_lifecycle_is_noop(env):
    engine, db, screener, prices = env
    engine.signal_cfg = SignalLifecycleConfig(enabled=False)
    prices["GBPUSD"] = 1.3108
    sid = _active_signal(db, expires_in_min=-5)
    run(engine)
    assert db.get_signal(sid)["status"] == "ACTIVE"


# ---------- Faz 2.2: KV'den konfig ----------

def test_lifecycle_config_loaded_from_kv(tmp_path):
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    db.set_kv("signal_lifecycle_config", SignalLifecycleConfig(ttl_min_by_symbol={"XAUUSD": 30}).model_dump_json())
    engine = AutopilotEngine(db=db, screener=FakeScreener())
    assert engine.signal_cfg.ttl_min_by_symbol == {"XAUUSD": 30}


def test_corrupt_kv_falls_back_to_defaults(tmp_path):
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    db.set_kv("signal_lifecycle_config", "{bozuk json")
    engine = AutopilotEngine(db=db, screener=FakeScreener())
    assert engine.signal_cfg.ttl_min_by_symbol["XAUUSD"] == 15


def test_save_signal_lifecycle_config_applies_and_persists(env):
    engine, db, screener, prices = env
    engine.save_signal_lifecycle_config(SignalLifecycleConfig(ttl_min_by_symbol={"GBPUSD": 20}))
    assert engine.signal_cfg.ttl_min_by_symbol == {"GBPUSD": 20}
    reloaded = AutopilotEngine(db=db, screener=screener)
    assert reloaded.signal_cfg.ttl_min_by_symbol == {"GBPUSD": 20}


def test_engine_backfills_legacy_signals_with_symbol_ttl(tmp_path):
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    sid = db.record_signal(symbol="XAUUSD", direction="SELL", entry_price=3550, stop_loss=3556,
                           take_profit_1=3538, take_profit_2=3526, score=80, reason="eski")
    AutopilotEngine(db=db, screener=FakeScreener())
    sig = db.get_signal(sid)
    created = datetime.fromisoformat(sig["created_at"])
    # XAUUSD 15 dk (H1 tavanı daha geç olamaz)
    assert datetime.fromisoformat(sig["expires_at"]) - created <= timedelta(minutes=15)


# ---------- Devre Kesici & Günlük PnL ----------
from src.common.settings_schema import CircuitBreakerConfig  # noqa: E402
from src.execution.autopilot_engine import compute_day_start  # noqa: E402


def _closed_trade(db, pnl, exit_time=None, symbol="EURUSD"):
    """Kapanmış işlem yazar; exit_time verilirse geçmiş tarihe çeker."""
    import sqlite3
    tid = db.record_trade(symbol=symbol, direction="BUY", entry_price=1.1, stop_loss=1.09,
                          take_profit=1.12, lot_size=1.0)
    db.close_trade(tid, exit_price=1.08, pnl=pnl, exit_reason="SL_HIT" if pnl < 0 else "TP_HIT")
    if exit_time is not None:
        with sqlite3.connect(db.sqlite_path) as conn:
            conn.execute("UPDATE trades SET exit_time = ? WHERE id = ?", (exit_time, tid))
            conn.commit()
    return tid


def _yesterday_iso():
    return (datetime.now(timezone.utc) - timedelta(days=1, hours=1)).isoformat()


def test_yesterdays_loss_does_not_lock_today(env):
    engine, db, screener, prices = env
    _closed_trade(db, -5000.0, exit_time=_yesterday_iso())
    s = engine.get_operations_summary()
    assert s.daily_loss_usd == 0.0
    assert s.daily_circuit_breaker_active is False
    assert s.realized_pnl == -5000.0          # kasa tüm geçmişi yansıtır
    assert s.current_balance == s.initial_balance - 5000.0


def test_daily_loss_and_profit_are_split(env):
    engine, db, screener, prices = env
    _closed_trade(db, -300.0)
    _closed_trade(db, -200.0)
    _closed_trade(db, 450.0)
    s = engine.get_operations_summary()
    assert s.daily_loss_usd == -500.0 and s.daily_loss_count == 2
    assert s.daily_profit_usd == 450.0 and s.daily_profit_count == 1
    assert s.daily_net_pnl == -50.0


def test_summary_not_limited_to_200_trades(env):
    engine, db, screener, prices = env
    for _ in range(205):
        _closed_trade(db, 1.0, exit_time=_yesterday_iso())
    s = engine.get_operations_summary()
    assert s.total_trades_count == 205 and s.realized_pnl == 205.0


def test_locked_still_creates_signals_but_opens_no_trade(env):
    engine, db, screener, prices = env
    _closed_trade(db, -5000.0)
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand()]
    res = run(engine)
    assert res["status"] == "circuit_breaker_active"
    assert res["signals_created"] == 1 and res["trades_opened"] == 0 and res["trades_blocked"] == 1
    assert db.get_open_trades() == []


def test_locked_with_signal_generation_off_creates_nothing(env):
    engine, db, screener, prices = env
    engine.save_circuit_breaker_config(CircuitBreakerConfig(generate_signals_when_locked=False))
    _closed_trade(db, -5000.0)
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand()]
    res = run(engine)
    assert res["status"] == "circuit_breaker_active" and "signals_created" not in res
    assert db.get_signals(status="ACTIVE") == []


def test_breaker_disabled_allows_trades_over_limit(env):
    engine, db, screener, prices = env
    engine.save_circuit_breaker_config(CircuitBreakerConfig(enabled=False))
    _closed_trade(db, -5000.0)
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand()]
    s = engine.get_operations_summary()
    assert s.circuit_limit_exceeded is True and s.daily_circuit_breaker_active is False
    res = run(engine)
    assert res["status"] == "success" and res["trades_opened"] == 1


def test_override_today_unlocks_and_can_be_reverted(env):
    engine, db, screener, prices = env
    _closed_trade(db, -5000.0)
    assert engine.get_operations_summary().daily_circuit_breaker_active is True
    engine.override_circuit_breaker_today(True)
    s = engine.get_operations_summary()
    assert s.daily_circuit_breaker_active is False and s.circuit_override_active is True
    engine.override_circuit_breaker_today(False)
    assert engine.get_operations_summary().daily_circuit_breaker_active is True


def test_override_from_past_day_expires_automatically(env):
    engine, db, screener, prices = env
    _closed_trade(db, -5000.0)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
    engine.save_circuit_breaker_config(CircuitBreakerConfig(override_day=yesterday))
    assert engine.get_operations_summary().daily_circuit_breaker_active is True


def test_circuit_config_persists_and_corrupt_kv_falls_back(tmp_path):
    db = DatabaseManager(sqlite_path=str(tmp_path / "c.db"), duckdb_path=str(tmp_path / "c.duckdb"))
    e1 = AutopilotEngine(db=db, screener=FakeScreener())
    e1.save_circuit_breaker_config(CircuitBreakerConfig(enabled=False, day_boundary="broker"))
    e2 = AutopilotEngine(db=db, screener=FakeScreener())
    assert e2.circuit_cfg.enabled is False and e2.circuit_cfg.day_boundary == "broker"
    db.set_kv("circuit_breaker_config", "{bozuk")
    assert AutopilotEngine(db=db, screener=FakeScreener()).circuit_cfg == CircuitBreakerConfig()


def test_compute_day_start_boundaries():
    t = datetime(2026, 11, 25, 7, 4, tzinfo=timezone.utc)
    assert compute_day_start(t, "utc") == datetime(2026, 11, 25, 0, 0, tzinfo=timezone.utc)
    assert compute_day_start(t, "broker") == datetime(2026, 11, 24, 22, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 25, 22, 30, tzinfo=timezone.utc)
    assert compute_day_start(t2, "broker") == datetime(2026, 11, 25, 22, 0, tzinfo=timezone.utc)


# ---------- TP1 tam kapanış ----------

def _open_trade(db, direction="BUY", entry=1.3100, sl=1.3080, tp=1.3140, fsm="IN_POSITION"):
    return db.record_trade(symbol="GBPUSD", direction=direction, entry_price=entry,
                           stop_loss=sl, take_profit=tp, lot_size=1.0, fsm_state=fsm)


def test_tp1_closes_trade_fully(env):
    engine, db, screener, prices = env
    engine.enabled = False
    tid = _open_trade(db)
    prices["GBPUSD"] = 1.3145  # TP1 (1.3140) aşıldı
    res = run(engine)
    assert db.get_open_trades() == []
    closed = db.get_closed_trades(limit=1)[0]
    assert closed["id"] == tid
    assert closed["exit_reason"] == "TP1_HIT"
    assert closed["exit_price"] == pytest.approx(1.3140)
    assert closed["pnl"] > 0
    assert res["trades_closed"] == 1


def test_tp1_sell_closes(env):
    engine, db, screener, prices = env
    engine.enabled = False
    _open_trade(db, direction="SELL", entry=1.3100, sl=1.3120, tp=1.3060)
    prices["GBPUSD"] = 1.3055
    run(engine)
    assert db.get_closed_trades(limit=1)[0]["exit_reason"] == "TP1_HIT"


def test_sl_still_closes_and_no_risk_free_transition(env):
    engine, db, screener, prices = env
    engine.enabled = False
    _open_trade(db)
    prices["GBPUSD"] = 1.3070
    run(engine)
    assert db.get_closed_trades(limit=1)[0]["exit_reason"] == "SL_HIT"


def test_price_between_levels_keeps_trade_open(env):
    engine, db, screener, prices = env
    engine.enabled = False
    _open_trade(db)
    prices["GBPUSD"] = 1.3110
    run(engine)
    t = db.get_open_trades()
    assert len(t) == 1 and t[0]["fsm_state"] == "IN_POSITION"


def test_legacy_risk_free_trade_closes_at_tp1(env):
    engine, db, screener, prices = env
    engine.enabled = False
    _open_trade(db, direction="SELL", entry=1.3100, sl=1.3099, tp=1.3060, fsm="RISK_FREE")
    prices["GBPUSD"] = 1.3050
    run(engine)
    assert db.get_closed_trades(limit=1)[0]["exit_reason"] == "TP1_HIT"


def test_close_trade_is_idempotent(env):
    engine, db, screener, prices = env
    tid = _open_trade(db)
    assert db.close_trade(tid, exit_price=1.3140, pnl=10.0, exit_reason="TP1_HIT") is True
    assert db.close_trade(tid, exit_price=1.3000, pnl=-99.0, exit_reason="SL_HIT") is False
    assert db.get_closed_trades(limit=1)[0]["exit_reason"] == "TP1_HIT"
