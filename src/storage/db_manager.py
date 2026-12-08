import json
import sqlite3
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime, timezone, timedelta
import duckdb
import polars as pl
from src.common.types import OHLCVBar


def _parse_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class DatabaseManager:
    """
    Tiered Database Manager:
    - SQLite (WAL mode): transactional trade history, active orders, bot state.
    - DuckDB: cold time-series bar archive, backtest data, feature store.
    """

    def __init__(self, sqlite_path: str = "data/sinyalci.db", duckdb_path: str = "data/analytics.duckdb",
                 clock: Optional[Any] = None):
        # Saat portu: canlıda gerçek saat; backtest'te SimClock (kayıt zaman damgaları simülasyon saatinden)
        from src.common.clock import SystemClock
        self.clock = clock or SystemClock()
        self.sqlite_path = Path(sqlite_path)
        self.duckdb_path = Path(duckdb_path)
        self._duckdb_lock = threading.Lock()
        self._open_trades_lock = threading.Lock()
        self._open_trades_cache: Optional[List[Dict[str, Any]]] = None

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
                    signal_uid TEXT,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit REAL NOT NULL,
                    lot_size REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    fsm_state TEXT NOT NULL DEFAULT 'IN_POSITION',
                    entry_time TEXT NOT NULL,
                    exit_price REAL,
                    exit_time TEXT,
                    pnl REAL,
                    exit_reason TEXT
                );
            """)
            # Sinyaller Tablosu
            conn.execute("""
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_uid TEXT UNIQUE,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL DEFAULT 'H1',
                    direction TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit_1 REAL NOT NULL,
                    take_profit_2 REAL NOT NULL,
                    score INTEGER NOT NULL,
                    ml_prob REAL NOT NULL DEFAULT 0.0,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    created_at TEXT NOT NULL,
                    closed_at TEXT
                );
            """)

            # Mevcut tablolara eksik kolonları ekle (Migration)
            try:
                conn.execute("ALTER TABLE trades ADD COLUMN signal_uid TEXT;")
            except Exception:
                pass
            try:
                conn.execute("ALTER TABLE signals ADD COLUMN signal_uid TEXT;")
            except Exception:
                pass
            # Sinyal Yaşam Döngüsü (TTL) kolonları
            for ddl in (
                "ALTER TABLE signals ADD COLUMN expires_at TEXT;",
                "ALTER TABLE signals ADD COLUMN invalidation_reason TEXT;",
                "ALTER TABLE signals ADD COLUMN setup_miss_count INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE signals ADD COLUMN zone_key TEXT;",
            ):
                try:
                    conn.execute(ddl)
                except Exception:
                    pass

            conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_uid ON trades(signal_uid);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_signals_symbol ON signals(symbol);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_signals_uid ON signals(signal_uid);")

            # Sanal Kasa (Paper Account & Settings) Tablosu
            conn.execute("""
                CREATE TABLE IF NOT EXISTS system_kv (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)

            # Günlük kâr/zarar arşivi (her gün bir satır; kesinleşen satırlar silinmez)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_pnl (
                    day TEXT PRIMARY KEY,
                    day_boundary TEXT NOT NULL,
                    day_start_utc TEXT NOT NULL,
                    day_end_utc TEXT NOT NULL,
                    realized_profit REAL NOT NULL DEFAULT 0,
                    realized_loss REAL NOT NULL DEFAULT 0,
                    realized_net REAL NOT NULL DEFAULT 0,
                    win_count INTEGER NOT NULL DEFAULT 0,
                    loss_count INTEGER NOT NULL DEFAULT 0,
                    zero_count INTEGER NOT NULL DEFAULT 0,
                    trades_closed INTEGER NOT NULL DEFAULT 0,
                    trades_opened INTEGER NOT NULL DEFAULT 0,
                    start_balance REAL,
                    end_balance REAL,
                    unrealized_at_close REAL,
                    equity_at_close REAL,
                    open_positions_at_close INTEGER,
                    intraday_min_net REAL,
                    intraday_max_net REAL,
                    breaker_triggered INTEGER NOT NULL DEFAULT 0,
                    breaker_triggered_at TEXT,
                    loss_limit_usd REAL,
                    by_symbol TEXT,
                    by_exit_reason TEXT,
                    finalized INTEGER NOT NULL DEFAULT 0,
                    backfilled INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
            """)
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    category TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'INFO',
                    symbol TEXT,
                    signal_uid TEXT,
                    trade_id INTEGER,
                    source TEXT NOT NULL DEFAULT 'autopilot',
                    summary TEXT NOT NULL,
                    details_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(ts DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_cat_ts ON audit_events(category, ts DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_symbol ON audit_events(symbol);
                CREATE INDEX IF NOT EXISTS idx_audit_uid ON audit_events(signal_uid);
                CREATE INDEX IF NOT EXISTS idx_audit_trade ON audit_events(trade_id);
            """)
            conn.commit()

    def _init_duckdb(self):
        with self._duckdb_lock:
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
        fsm_state: str = "IN_POSITION",
        signal_uid: Optional[str] = None
    ) -> int:
        now_str = self.clock.now().isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO trades (
                    symbol, direction, entry_price, stop_loss, take_profit, lot_size, status, fsm_state, entry_time, signal_uid
                ) VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?)
            """, (symbol, direction, entry_price, stop_loss, take_profit, lot_size, fsm_state, now_str, signal_uid))
            conn.commit()
            trade_id = cursor.lastrowid or 0
        with self._open_trades_lock:
            self._open_trades_cache = None
        return trade_id

    def update_trade_fsm(self, trade_id: int, fsm_state: str, stop_loss: Optional[float] = None):
        """Updates FSM state (e.g. IN_POSITION -> RISK_FREE -> RUNNER_TRAIL) and optionally moves SL."""
        with sqlite3.connect(self.sqlite_path) as conn:
            if stop_loss is not None:
                conn.execute("""
                    UPDATE trades SET fsm_state = ?, stop_loss = ? WHERE id = ?
                """, (fsm_state, stop_loss, trade_id))
            else:
                conn.execute("""
                    UPDATE trades SET fsm_state = ? WHERE id = ?
                """, (fsm_state, trade_id))
            conn.commit()
        with self._open_trades_lock:
            self._open_trades_cache = None

    def get_open_trades(self) -> List[Dict[str, Any]]:
        with self._open_trades_lock:
            if self._open_trades_cache is not None:
                return [dict(row) for row in self._open_trades_cache]
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM trades WHERE status = 'OPEN'")
            rows = [dict(row) for row in cursor.fetchall()]
        with self._open_trades_lock:
            self._open_trades_cache = [dict(row) for row in rows]
        return [dict(row) for row in rows]

    def close_trade(
        self,
        trade_id: int,
        exit_price: float,
        pnl: float,
        exit_reason: str
    ) -> bool:
        """İşlemi kapatır. Zaten kapalıysa dokunmaz ve False döner (çift kapanış koruması)."""
        now_str = self.clock.now().isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            cur = conn.execute("""
                UPDATE trades
                SET status = 'CLOSED', exit_price = ?, exit_time = ?, pnl = ?, exit_reason = ?
                WHERE id = ? AND status = 'OPEN'
            """, (exit_price, now_str, pnl, exit_reason, trade_id))
            conn.commit()
            closed = cur.rowcount > 0
        with self._open_trades_lock:
            self._open_trades_cache = None
        return closed

    def get_closed_trades(self, limit: int = 50) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM trades WHERE status = 'CLOSED' ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_closed_trades_since(self, since_iso: str) -> List[Dict[str, Any]]:
        """since_iso (UTC ISO) ve sonrasında kapanmış işlemler (günlük PnL için)."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM trades WHERE status = 'CLOSED' AND exit_time >= ? ORDER BY id DESC",
                (since_iso,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_closed_trades_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında kapanmış işlemler."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM trades WHERE status = 'CLOSED' AND exit_time >= ? AND exit_time < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]

    def count_trades_opened_between(self, start_iso: str, end_iso: str) -> int:
        with sqlite3.connect(self.sqlite_path) as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM trades WHERE entry_time >= ? AND entry_time < ?", (start_iso, end_iso)
            ).fetchone()[0]

    def get_trades_opened_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında açılmış tüm işlemler."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM trades WHERE entry_time >= ? AND entry_time < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_signals_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında oluşturulmuş tüm sinyaller."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM signals WHERE created_at >= ? AND created_at < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]

    def count_symbol_trades_opened_since(self, symbol: str, since_iso: str) -> int:
        with sqlite3.connect(self.sqlite_path) as conn:
            return int(conn.execute(
                "SELECT COUNT(*) FROM trades WHERE UPPER(symbol) = ? AND entry_time >= ?",
                (symbol.upper(), since_iso),
            ).fetchone()[0])

    def sum_closed_pnl_before(self, before_iso: str) -> float:
        with sqlite3.connect(self.sqlite_path) as conn:
            return float(conn.execute(
                "SELECT COALESCE(SUM(COALESCE(pnl, 0)), 0) FROM trades WHERE status = 'CLOSED' AND exit_time < ?",
                (before_iso,),
            ).fetchone()[0])

    def get_closed_exit_times_before(self, before_iso: str) -> List[str]:
        with sqlite3.connect(self.sqlite_path) as conn:
            rows = conn.execute(
                "SELECT exit_time FROM trades WHERE status = 'CLOSED' AND exit_time IS NOT NULL AND exit_time < ?",
                (before_iso,),
            ).fetchall()
            return [r[0] for r in rows]

    # ==========================
    # Günlük kâr/zarar arşivi
    # ==========================
    _DAILY_JSON_FIELDS = ("by_symbol", "by_exit_reason")

    def upsert_daily_row(self, row: Dict[str, Any]) -> None:
        data = dict(row)
        for f in self._DAILY_JSON_FIELDS:
            if f in data and not isinstance(data[f], str) and data[f] is not None:
                data[f] = json.dumps(data[f], ensure_ascii=False)
        data["updated_at"] = self.clock.now().isoformat()
        cols = list(data.keys())
        placeholders = ", ".join("?" for _ in cols)
        updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c != "day")
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                f"INSERT INTO daily_pnl ({', '.join(cols)}) VALUES ({placeholders}) "
                f"ON CONFLICT(day) DO UPDATE SET {updates}",
                [data[c] for c in cols],
            )
            conn.commit()

    def _decode_daily(self, r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        for f in self._DAILY_JSON_FIELDS:
            try:
                d[f] = json.loads(d[f]) if d.get(f) else {}
            except Exception:
                d[f] = {}
        return d

    def get_daily_row(self, day: str) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            r = conn.execute("SELECT * FROM daily_pnl WHERE day = ?", (day,)).fetchone()
            return self._decode_daily(r) if r else None

    def get_daily_rows(self, day_from: Optional[str] = None, day_to: Optional[str] = None) -> List[Dict[str, Any]]:
        q = "SELECT * FROM daily_pnl WHERE 1=1"
        args: List[Any] = []
        if day_from:
            q += " AND day >= ?"
            args.append(day_from)
        if day_to:
            q += " AND day <= ?"
            args.append(day_to)
        q += " ORDER BY day"
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            return [self._decode_daily(r) for r in conn.execute(q, args).fetchall()]

    def get_unfinalized_daily_rows(self) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            return [self._decode_daily(r) for r in conn.execute(
                "SELECT * FROM daily_pnl WHERE finalized = 0").fetchall()]

    def get_closed_trade_stats(self) -> Dict[str, Any]:
        """Tüm kapanmış işlemler için limitsiz toplam PnL ve sayılar."""
        with sqlite3.connect(self.sqlite_path) as conn:
            row = conn.execute("""
                SELECT COUNT(*),
                       COALESCE(SUM(COALESCE(pnl, 0)), 0),
                       COALESCE(SUM(CASE WHEN COALESCE(pnl, 0) > 0 THEN 1 ELSE 0 END), 0),
                       COALESCE(SUM(CASE WHEN COALESCE(pnl, 0) < 0 THEN 1 ELSE 0 END), 0)
                FROM trades WHERE status = 'CLOSED'
            """).fetchone()
            return {"count": row[0], "pnl": row[1], "wins": row[2], "losses": row[3]}

    # ==========================
    # Sinyal Yönetim Metotları
    # ==========================

    def record_signal(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        stop_loss: float,
        take_profit_1: float,
        take_profit_2: float,
        score: int,
        reason: str,
        timeframe: str = "H1",
        ml_prob: float = 0.0,
        signal_uid: Optional[str] = None,
        expires_at: Optional[str] = None,
        zone_key: Optional[str] = None,
    ) -> int:
        now_dt = self.clock.now()
        now_str = now_dt.isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            cursor = conn.cursor()
            # Aynı sembol + yönde HÂLÂ GEÇERLİ (süresi dolmamış) aktif sinyal varsa mükerrer ekleme.
            # Süresi dolmuş ama henüz süpürülmemiş kayıt yenisini bloklamaz; önce EXPIRED yapılır.
            cursor.execute("""
                SELECT id, expires_at FROM signals
                WHERE symbol = ? AND direction = ? AND status = 'ACTIVE'
                ORDER BY id DESC
            """, (symbol, direction))
            for sig_id, exp in cursor.fetchall():
                if exp and _parse_utc(exp) <= now_dt:
                    conn.execute("""
                        UPDATE signals SET status = 'EXPIRED', invalidation_reason = 'TTL_EXPIRED', closed_at = ?
                        WHERE id = ?
                    """, (now_str, sig_id))
                    continue
                conn.commit()
                return sig_id

            cursor.execute("""
                INSERT INTO signals (
                    symbol, timeframe, direction, entry_price, stop_loss,
                    take_profit_1, take_profit_2, score, ml_prob, reason, status, created_at, signal_uid,
                    expires_at, zone_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
            """, (symbol, timeframe, direction, entry_price, stop_loss,
                  take_profit_1, take_profit_2, score, ml_prob, reason, now_str, signal_uid, expires_at, zone_key))
            conn.commit()
            return cursor.lastrowid or 0

    def get_signals(self, status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if status:
                cursor.execute("""
                    SELECT * FROM signals WHERE status = ? ORDER BY id DESC LIMIT ?
                """, (status.upper(), limit))
            else:
                cursor.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def update_signal_status(self, signal_id: int, status: str):
        now_str = self.clock.now().isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("""
                UPDATE signals SET status = ?, closed_at = ? WHERE id = ?
            """, (status.upper(), now_str, signal_id))
            conn.commit()

    # ==========================
    # Sinyal Yaşam Döngüsü (TTL)
    # ==========================

    def get_signal(self, signal_id: int) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM signals WHERE id = ?", (signal_id,)).fetchone()
            return dict(row) if row else None

    def expire_signal(self, signal_id: int, reason: str):
        now_str = self.clock.now().isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("""
                UPDATE signals SET status = 'EXPIRED', invalidation_reason = ?, closed_at = ?
                WHERE id = ? AND status = 'ACTIVE'
            """, (reason, now_str, signal_id))
            conn.commit()

    def bump_setup_miss(self, signal_id: int) -> int:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("UPDATE signals SET setup_miss_count = setup_miss_count + 1 WHERE id = ?", (signal_id,))
            conn.commit()
            row = conn.execute("SELECT setup_miss_count FROM signals WHERE id = ?", (signal_id,)).fetchone()
            return int(row[0]) if row else 0

    def reset_setup_miss(self, signal_id: int):
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("UPDATE signals SET setup_miss_count = 0 WHERE id = ?", (signal_id,))
            conn.commit()

    def backfill_signal_expiry(self, compute_expires_at: Callable[[datetime, str], datetime]) -> int:
        """Eski (expires_at'i olmayan) ACTIVE sinyallere sembol kuralına göre bitiş zamanı yazar."""
        with sqlite3.connect(self.sqlite_path) as conn:
            rows = conn.execute(
                "SELECT id, created_at, symbol FROM signals WHERE status = 'ACTIVE' AND expires_at IS NULL"
            ).fetchall()
            for sig_id, created, symbol in rows:
                exp = compute_expires_at(_parse_utc(created), symbol)
                conn.execute("UPDATE signals SET expires_at = ? WHERE id = ?", (exp.isoformat(), sig_id))
            conn.commit()
            return len(rows)

    def get_signal_lifecycle_stats(self, days: int = 7) -> Dict[str, Any]:
        since = (self.clock.now() - timedelta(days=days)).isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            rows = conn.execute("""
                SELECT status, invalidation_reason, created_at, closed_at FROM signals
                WHERE created_at >= ? AND status != 'ACTIVE'
            """, (since,)).fetchall()
        by_reason: Dict[str, int] = {}
        lives: List[float] = []
        executed = 0
        cancelled = 0
        for status, reason, created, closed in rows:
            if status == "EXECUTED":
                executed += 1
            elif status == "CANCELLED":
                cancelled += 1
            elif status == "EXPIRED":
                key = reason or "TTL_EXPIRED"
                by_reason[key] = by_reason.get(key, 0) + 1
                if created and closed:
                    lives.append(max(0.0, (_parse_utc(closed) - _parse_utc(created)).total_seconds()))
        return {
            "days": days,
            "by_reason": by_reason,
            "expired_total": sum(by_reason.values()),
            "executed": executed,
            "cancelled": cancelled,
            "avg_life_sec": int(sum(lives) / len(lives)) if lives else 0,
        }

    # ==========================
    # Sistem KV & Sanal Kasa
    # ==========================

    def get_kv(self, key: str, default: str = "") -> str:
        with sqlite3.connect(self.sqlite_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM system_kv WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row[0] if row else default

    def save_trade_geometry(self, value: str):
        """Persist geometry and cancel pending old-geometry signals atomically."""
        conn = sqlite3.connect(self.sqlite_path)
        try:
            with conn:
                conn.execute("INSERT INTO system_kv(key,value) VALUES (?,?) "
                             "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                             ("trade_geometry_config", value))
                conn.execute("UPDATE signals SET status='CANCELLED', invalidation_reason='CONFIG_CHANGED', "
                             "closed_at=? WHERE status='ACTIVE'", (self.clock.now().isoformat(),))
        finally:
            conn.close()

    def set_kv(self, key: str, value: str):
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("""
                INSERT INTO system_kv (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """, (key, value))
            conn.commit()

    def archive_bar(self, bar: OHLCVBar):
        with self._duckdb_lock:
            conn = duckdb.connect(str(self.duckdb_path))
            try:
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
            finally:
                conn.close()

    def archive_bars_batch(self, bars: List[OHLCVBar]):
        if not bars:
            return
        with self._duckdb_lock:
            conn = duckdb.connect(str(self.duckdb_path))
            try:
                data = [
                    (
                        b.symbol,
                        str(b.timeframe.value),
                        b.timestamp,
                        b.open,
                        b.high,
                        b.low,
                        b.close,
                        b.volume
                    )
                    for b in bars
                ]
                conn.executemany("""
                    INSERT INTO ohlcv_archive VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, data)
            finally:
                conn.close()

    def query_bars(self, symbol: str, timeframe: str, limit: int = 1000) -> pl.DataFrame:
        with self._duckdb_lock:
            conn = duckdb.connect(str(self.duckdb_path))
            try:
                cursor = conn.cursor()
                rows = cursor.execute("""
                    SELECT * FROM ohlcv_archive
                    WHERE symbol = ? AND timeframe = ?
                    ORDER BY timestamp ASC
                    LIMIT ?
                """, (symbol, timeframe, limit)).fetchall()
                cols = [desc[0] for desc in cursor.description]
                return pl.DataFrame(rows, schema=cols, orient="row")
            finally:
                conn.close()

    # ==========================
    # İşlem / Sinyal / Tarama Loglama
    # ==========================

    def insert_audit_event(
        self,
        category: str,
        event_type: str,
        summary: str,
        *,
        severity: str = "INFO",
        symbol: Optional[str] = None,
        signal_uid: Optional[str] = None,
        trade_id: Optional[int] = None,
        source: str = "autopilot",
        details: Optional[Dict[str, Any]] = None,
        ts: Optional[str] = None,
    ) -> int:
        ts_val = ts or self.clock.now().isoformat()
        sym_val = symbol.strip().upper() if symbol else None
        payload = json.dumps(details, ensure_ascii=False, default=str) if details is not None else None
        with sqlite3.connect(self.sqlite_path, timeout=10.0) as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_events (
                    ts, category, event_type, severity, symbol, signal_uid, trade_id, source, summary, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts_val,
                    category.upper(),
                    event_type.upper(),
                    severity.upper(),
                    sym_val,
                    signal_uid,
                    trade_id,
                    source,
                    summary,
                    payload,
                ),
            )
            conn.commit()
            return cur.lastrowid or 0

    @staticmethod
    def _decode_audit_row(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        raw = d.pop("details_json", None)
        try:
            d["details"] = json.loads(raw) if raw else {}
        except Exception:
            d["details"] = {}
        return d

    def query_audit_events(
        self,
        *,
        category: Optional[str] = None,
        symbol: Optional[str] = None,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        signal_uid: Optional[str] = None,
        trade_id: Optional[int] = None,
        q: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        where = ["1=1"]
        args: List[Any] = []
        if category and category.upper() != "ALL":
            where.append("category = ?")
            args.append(category.upper())
        if symbol and symbol.upper() != "ALL":
            where.append("symbol = ?")
            args.append(symbol.strip().upper())
        if event_type:
            where.append("event_type = ?")
            args.append(event_type.strip().upper())
        if severity:
            where.append("severity = ?")
            args.append(severity.strip().upper())
        if signal_uid:
            where.append("signal_uid = ?")
            args.append(signal_uid.strip())
        if trade_id is not None:
            where.append("trade_id = ?")
            args.append(int(trade_id))
        if since:
            where.append("ts >= ?")
            args.append(since)
        if until:
            where.append("ts <= ?")
            args.append(until)
        if q:
            like = f"%{q.strip()}%"
            where.append("(summary LIKE ? OR COALESCE(symbol,'') LIKE ? OR COALESCE(signal_uid,'') LIKE ? OR event_type LIKE ?)")
            args.extend([like, like, like, like])

        where_sql = " AND ".join(where)
        lim = max(1, min(int(limit), 500))
        off = max(0, int(offset))
        with sqlite3.connect(self.sqlite_path, timeout=10.0) as conn:
            conn.row_factory = sqlite3.Row
            total = int(conn.execute(f"SELECT COUNT(*) FROM audit_events WHERE {where_sql}", args).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM audit_events WHERE {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
                (*args, lim, off),
            ).fetchall()
        return {"total": total, "items": [self._decode_audit_row(r) for r in rows]}

    def get_signal_timeline(self, signal_uid: str) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path, timeout=10.0) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE signal_uid = ? ORDER BY id ASC",
                (signal_uid.strip(),),
            ).fetchall()
        return [self._decode_audit_row(r) for r in rows]

    def prune_audit_events(self, scan_days: int = 30, default_days: int = 180) -> int:
        now = self.clock.now()
        scan_cut = (now - timedelta(days=scan_days)).isoformat()
        def_cut = (now - timedelta(days=default_days)).isoformat()
        with sqlite3.connect(self.sqlite_path, timeout=10.0) as conn:
            cur1 = conn.execute("DELETE FROM audit_events WHERE category = 'SCAN' AND ts < ?", (scan_cut,))
            cur2 = conn.execute("DELETE FROM audit_events WHERE category != 'SCAN' AND ts < ?", (def_cut,))
            conn.commit()
            return int((cur1.rowcount or 0) + (cur2.rowcount or 0))
