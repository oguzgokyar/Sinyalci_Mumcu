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
