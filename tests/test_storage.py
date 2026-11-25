import os
import pytest
from datetime import datetime, timezone
from src.common.types import OHLCVBar, TimeFrame
from src.storage.db_manager import DatabaseManager


def test_sqlite_trade_execution_logging(tmp_path):
    sqlite_file = str(tmp_path / "test_sinyalci.db")
    duckdb_file = str(tmp_path / "test_analytics.duckdb")
    db = DatabaseManager(sqlite_path=sqlite_file, duckdb_path=duckdb_file)

    # Test trade insert and fetch
    trade_id = db.record_trade(
        symbol="XAUUSD",
        direction="BULLISH",
        entry_price=2650.0,
        stop_loss=2640.0,
        take_profit=2675.0,
        lot_size=0.5,
        fsm_state="ORDER_DISPATCH"
    )
    assert trade_id > 0

    open_trades = db.get_open_trades()
    assert len(open_trades) == 1
    assert open_trades[0]["symbol"] == "XAUUSD"
    assert open_trades[0]["status"] == "OPEN"

    # Close trade
    db.close_trade(trade_id=trade_id, exit_price=2670.0, pnl=1000.0, exit_reason="TP1_HIT")
    open_trades_after = db.get_open_trades()
    assert len(open_trades_after) == 0


def test_duckdb_bar_append_and_query(tmp_path):
    sqlite_file = str(tmp_path / "test_sinyalci.db")
    duckdb_file = str(tmp_path / "test_analytics.duckdb")
    db = DatabaseManager(sqlite_path=sqlite_file, duckdb_path=duckdb_file)

    bar = OHLCVBar(
        symbol="EURUSD",
        timeframe=TimeFrame.H1,
        timestamp=datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc),
        open=1.0500,
        high=1.0550,
        low=1.0480,
        close=1.0530,
        volume=1200.0
    )
    db.archive_bar(bar)

    df = db.query_bars(symbol="EURUSD", timeframe="H1")
    assert len(df) == 1
    assert df["close"][0] == 1.0530


def test_duckdb_batch_and_concurrency(tmp_path):
    sqlite_file = str(tmp_path / "test_sinyalci2.db")
    duckdb_file = str(tmp_path / "test_analytics2.duckdb")
    db = DatabaseManager(sqlite_path=sqlite_file, duckdb_path=duckdb_file)

    bars = [
        OHLCVBar(
            symbol="EURUSD",
            timeframe=TimeFrame.H1,
            timestamp=datetime(2026, 11, 24, 10 + i, 0, tzinfo=timezone.utc),
            open=1.0500 + i * 0.001,
            high=1.0550 + i * 0.001,
            low=1.0480 + i * 0.001,
            close=1.0530 + i * 0.001,
            volume=1000.0 + i * 10
        )
        for i in range(5)
    ]
    db.archive_bars_batch(bars)

    df = db.query_bars(symbol="EURUSD", timeframe="H1")
    assert len(df) == 5



# ==========================================
# Sinyal Yaşam Döngüsü (TTL) — DB katmanı
# ==========================================
import sqlite3
from datetime import timedelta


def _sig_db(tmp_path):
    return DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))


def _rec(db, symbol="GBPUSD", direction="BUY", expires_at=None, uid=None):
    return db.record_signal(
        symbol=symbol, direction=direction, entry_price=1.31, stop_loss=1.308,
        take_profit_1=1.314, take_profit_2=1.318, score=80, reason="test",
        signal_uid=uid, expires_at=expires_at,
    )


def test_signal_expiry_columns_migrate(tmp_path):
    db = _sig_db(tmp_path)
    with sqlite3.connect(db.sqlite_path) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(signals)")}
    assert {"expires_at", "invalidation_reason", "setup_miss_count"} <= cols


def test_record_signal_stores_expires_at(tmp_path):
    db = _sig_db(tmp_path)
    exp = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    sid = _rec(db, expires_at=exp)
    sig = db.get_signal(sid)
    assert sig["expires_at"] == exp
    assert sig["setup_miss_count"] == 0


def test_expire_signal_sets_reason(tmp_path):
    db = _sig_db(tmp_path)
    sid = _rec(db)
    db.expire_signal(sid, "PRICE_DRIFT")
    sig = db.get_signal(sid)
    assert sig["status"] == "EXPIRED"
    assert sig["invalidation_reason"] == "PRICE_DRIFT"
    assert sig["closed_at"]


def test_record_signal_dedupe_respects_expiry(tmp_path):
    db = _sig_db(tmp_path)
    future = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()

    live_id = _rec(db, symbol="EURUSD", expires_at=future)
    assert _rec(db, symbol="EURUSD", expires_at=future) == live_id  # hâlâ geçerli -> aynı kayıt

    stale_id = _rec(db, symbol="GBPUSD", expires_at=past)
    new_id = _rec(db, symbol="GBPUSD", expires_at=future)
    assert new_id != stale_id
    stale = db.get_signal(stale_id)
    assert stale["status"] == "EXPIRED"
    assert stale["invalidation_reason"] == "TTL_EXPIRED"


def test_setup_miss_counter(tmp_path):
    db = _sig_db(tmp_path)
    sid = _rec(db)
    assert db.bump_setup_miss(sid) == 1
    assert db.bump_setup_miss(sid) == 2
    db.reset_setup_miss(sid)
    assert db.get_signal(sid)["setup_miss_count"] == 0


def test_backfill_expires_at_for_legacy_active(tmp_path):
    db = _sig_db(tmp_path)
    sid = _rec(db)  # expires_at None (eski kayıt gibi)
    n = db.backfill_signal_expiry(lambda created, symbol: created + timedelta(minutes=60))
    assert n == 1
    sig = db.get_signal(sid)
    created = datetime.fromisoformat(sig["created_at"])
    assert datetime.fromisoformat(sig["expires_at"]) == created + timedelta(minutes=60)


def test_backfill_uses_symbol_specific_rule(tmp_path):
    db = _sig_db(tmp_path)
    xau = _rec(db, symbol="XAUUSD")
    eur = _rec(db, symbol="EURUSD")
    ttl = {"XAUUSD": 15, "EURUSD": 60}
    db.backfill_signal_expiry(lambda created, symbol: created + timedelta(minutes=ttl[symbol]))
    for sid, minutes in ((xau, 15), (eur, 60)):
        sig = db.get_signal(sid)
        created = datetime.fromisoformat(sig["created_at"])
        assert datetime.fromisoformat(sig["expires_at"]) == created + timedelta(minutes=minutes)


def test_lifecycle_stats_groups_by_reason(tmp_path):
    db = _sig_db(tmp_path)
    a = _rec(db, symbol="XAUUSD")
    b = _rec(db, symbol="EURUSD")
    c = _rec(db, symbol="USDJPY")
    d = _rec(db, symbol="GBPUSD")
    db.expire_signal(a, "TTL_EXPIRED")
    db.expire_signal(b, "PRICE_DRIFT")
    db.expire_signal(c, "PRICE_DRIFT")
    db.update_signal_status(d, "EXECUTED")
    stats = db.get_signal_lifecycle_stats(days=7)
    assert stats["by_reason"]["PRICE_DRIFT"] == 2
    assert stats["by_reason"]["TTL_EXPIRED"] == 1
    assert stats["executed"] == 1
    assert stats["expired_total"] == 3
    assert stats["avg_life_sec"] >= 0
