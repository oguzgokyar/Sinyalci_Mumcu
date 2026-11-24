import sqlite3
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import duckdb
import polars as pl
from src.common.types import OHLCVBar


class DatabaseManager:
    """
    Tiered Database Manager:
    - SQLite (WAL mode): transactional trade history, active orders, bot state.
    - DuckDB: cold time-series bar archive, backtest data, feature store.
    """

    def __init__(self, sqlite_path: str = "data/sinyalci.db", duckdb_path: str = "data/analytics.duckdb"):
        self.sqlite_path = Path(sqlite_path)
        self.duckdb_path = Path(duckdb_path)

        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.duckdb_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_sqlite()
        self._init_duckdb()

    def _init_sqlite(self):
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit REAL NOT NULL,
                    lot_size REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    fsm_state TEXT NOT NULL,
                    entry_time TEXT NOT NULL,
                    exit_price REAL,
                    exit_time TEXT,
                    pnl REAL,
                    exit_reason TEXT
                );
            """)
            conn.commit()

    def _init_duckdb(self):
        conn = duckdb.connect(str(self.duckdb_path))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ohlcv_archive (
                symbol VARCHAR,
                timeframe VARCHAR,
                timestamp TIMESTAMP WITH TIME ZONE,
                open DOUBLE,
                high DOUBLE,
                low DOUBLE,
                close DOUBLE,
                volume DOUBLE
            );
        """)
        conn.close()

    def record_trade(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        lot_size: float,
        fsm_state: str = "ORDER_DISPATCH"
    ) -> int:
        now_str = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO trades (
                    symbol, direction, entry_price, stop_loss, take_profit, lot_size, status, fsm_state, entry_time
                ) VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?, ?)
            """, (symbol, direction, entry_price, stop_loss, take_profit, lot_size, fsm_state, now_str))
            conn.commit()
            return cursor.lastrowid or 0

    def get_open_trades(self) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM trades WHERE status = 'OPEN'")
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def close_trade(
        self,
        trade_id: int,
        exit_price: float,
        pnl: float,
        exit_reason: str
    ):
        now_str = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("""
                UPDATE trades
                SET status = 'CLOSED', exit_price = ?, exit_time = ?, pnl = ?, exit_reason = ?
                WHERE id = ?
            """, (exit_price, now_str, pnl, exit_reason, trade_id))
            conn.commit()

    def archive_bar(self, bar: OHLCVBar):
        conn = duckdb.connect(str(self.duckdb_path))
        conn.execute("""
            INSERT INTO ohlcv_archive VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            bar.symbol,
            str(bar.timeframe.value),
            bar.timestamp,
            bar.open,
            bar.high,
            bar.low,
            bar.close,
            bar.volume
        ))
        conn.close()

    def query_bars(self, symbol: str, timeframe: str, limit: int = 1000) -> pl.DataFrame:
        conn = duckdb.connect(str(self.duckdb_path))
        cursor = conn.cursor()
        rows = cursor.execute("""
            SELECT * FROM ohlcv_archive
            WHERE symbol = ? AND timeframe = ?
            ORDER BY timestamp ASC
            LIMIT ?
        """, (symbol, timeframe, limit)).fetchall()
        cols = [desc[0] for desc in cursor.description]
        conn.close()
        return pl.DataFrame(rows, schema=cols, orient="row")
