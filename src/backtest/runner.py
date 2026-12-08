"""BT3.3 — Geri oynatma motoru.

Canlı `AutopilotEngine` sınıfının KENDİSİ çalıştırılır; yalnızca portlar değişir:
- saat: SimClock (karar ve kayıt zamanları simülasyon saatinden)
- fiyat: HistoricalMarket (as_of'ta kapanmış son M1 mid kapanışı)
- tarayıcı: aynı `score_bars` fonksiyonu, M1'den kurulan kapanmış + oluşan H1 mumlarıyla
- durum: geçici SQLite (canlı DB'ye asla dokunulmaz), karar günlüğü kapalı

Zaman modeli: dakika dakika ilerlenir. Her M1 mumu kapandığında açık pozisyonlar o mumun yolunda
yönetilir (önce ters uç → SL, sonra lehte uç → TP; aynı mumda ikisi de görülürse SL kabul edilir).
SL dolumu seviyeden (boşlukla açılışta açılıştan), TP dolumu seviyeden. Karar döngüsü her
`cadence_min` dakikada bir (canlıda 18 sn) çalışır.
"""
import asyncio
import json
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from src.backtest.market import HistoricalMarket, MIN_MS
from src.common.clock import SimClock
from src.execution.screener_engine import score_bars
from src.ingestion.live_feed import is_in_rollover_window

# Canlıdan kopyalanan ayar anahtarları (KV). RunConfig.kv bunları geçersiz kılabilir.
LIVE_KV_KEYS = ("trade_geometry_config", "reentry_cooldown_min", "paper_initial_balance", "paper_risk_pct", "daily_drawdown_limit_pct",
                "signal_lifecycle_config", "circuit_breaker_config", "market_calendar_guard", "chain_experiment_config")


@dataclass
class RunConfig:
    symbols: List[str]
    start: datetime
    end: datetime
    cadence_min: int = 5           # 0 → yalnızca H1 kapanışında (hızlı mod)
    kv: Dict[str, str] = field(default_factory=dict)
    seed: int = 1
    include_forming: bool = True
    news: Optional[Any] = None     # blocks_new_trade(symbol, now) sağlayan nesne; None → haber filtresi yok
    initial_state: Optional[Callable[[Any], None]] = None  # db → None: açık işlem/cooldown/bölge tohumlama (V4)


@dataclass
class RunResult:
    trades: List[Dict[str, Any]]
    blocked: List[Dict[str, Any]]
    signals: List[Dict[str, Any]]
    cycles: int
    config: Dict[str, Any]
    accounting: Dict[str, Any] = field(default_factory=dict)


class _NullJournal:
    def write(self, *a, **k):
        return None

    def bars_entry(self, *a, **k):
        return {}


class _NoNews:
    guard = None

    def blocks_new_trade(self, symbol, now=None):
        return None

    def is_stale(self, now=None):
        return False


class _SimScreener:
    """ScreenerEngine ile aynı arayüz; mumları geçmiş piyasadan alır, puanlamayı aynı score_bars yapar."""

    def __init__(self, market: HistoricalMarket, clock: SimClock, scorer: Callable, include_forming: bool,
                 pass_live_price: bool = False):
        self.market, self.clock, self.scorer, self.include_forming = market, clock, scorer, include_forming
        self.pass_live_price = pass_live_price
        self.closed_only: bool = False
        self.exp_cfg: Optional[Any] = None
        self.watchlist: List[str] = []
        self.cached_radar: Dict[str, Any] = {}
        self.last_scan_time: Optional[datetime] = None
        self.last_bars: Dict[str, Any] = {}

    async def scan_all(self, timeframe=None):
        now = self.clock.now()
        inc = False if self.closed_only else self.include_forming
        n_bars = 100 if (self.exp_cfg and self.exp_cfg.strategy_core == "sweep_reversal") else 50
        out = []
        for sym in self.watchlist:
            bars = self.market.bars(sym, now, n_bars, inc)
            if self.pass_live_price and self.exp_cfg and self.exp_cfg.strategy_core == "sweep_reversal":
                c = self.scorer(sym, bars, now, live_price=self.market.price(sym, now))
            else:
                c = self.scorer(sym, bars, now)
            if bars and len(bars) >= 15:
                self.cached_radar[sym.upper()] = c
            out.append(c)
        out.sort(key=lambda x: x.score, reverse=True)
        self.last_scan_time = now
        return out


class _PathPrices:
    """Fiyat portu. mode='close': as_of fiyatı. 'adverse'/'favorable': o M1 mumunun yol uçları."""

    def __init__(self, market: HistoricalMarket, clock: SimClock):
        self.market, self.clock = market, clock
        self.mode = "close"
        self.bar: Dict[str, tuple] = {}
        self.open_info: Dict[str, tuple] = {}

    def __call__(self, sym: str) -> Optional[float]:
        sym = sym.upper()
        if self.mode == "close" or sym not in self.bar or sym not in self.open_info:
            return self.market.price(sym, self.clock.now())
        o, h, l, c = self.bar[sym]
        d, sl, tp = self.open_info[sym]
        buy = d in ("BUY", "BULLISH")
        if self.mode == "adverse":
            if buy:
                return (o if o <= sl else sl) if l <= sl else l
            return (o if o >= sl else sl) if h >= sl else h
        return h if buy else l


class BacktestRunner:
    def __init__(self, market: Optional[HistoricalMarket], cfg: RunConfig, scorer: Optional[Callable] = None,
                 workdir: Optional[Path] = None):
        self.market, self.cfg = market, cfg
        self.exp_cfg = None
        self._uses_default_scorer = scorer is None
        self.scorer = scorer or (
            lambda sym, bars, now, live_price=None: score_bars(sym, bars, now=now, exp_cfg=self.exp_cfg, live_price=live_price)
        )
        self._own_dir = workdir is None
        self.workdir = Path(workdir or tempfile.mkdtemp(prefix="bt_run_", dir=_scratch()))

    def _build_engine(self):
        from src.execution.autopilot_engine import AutopilotEngine
        from src.storage.db_manager import DatabaseManager
        self.clock = SimClock(self.cfg.start)
        db = DatabaseManager(sqlite_path=str(self.workdir / "bt.db"), duckdb_path=str(self.workdir / "bt.duckdb"),
                             clock=self.clock)
        db.set_kv("autopilot_enabled", "true")
        db.set_kv("watchlist_symbols", json.dumps([s.upper() for s in self.cfg.symbols]))
        for k, v in self.cfg.kv.items():
            db.set_kv(k, v)
        if self.cfg.initial_state:
            self.cfg.initial_state(db)
        self.prices = _PathPrices(self.market, self.clock)
        self.screener = _SimScreener(self.market, self.clock, self.scorer, self.cfg.include_forming,
                                     pass_live_price=self._uses_default_scorer)
        n = {"i": 0}

        def uid(sym):
            n["i"] += 1
            return f"#BT-{sym[:3].upper()}-{n['i']:06d}"

        eng = AutopilotEngine(db=db, screener=self.screener, news_service=self.cfg.news or _NoNews(),
                              clock=self.clock, price_source=self.prices, uid_fn=uid,
                              rollover_fn=lambda dt: is_in_rollover_window(dt))
        eng.journal = _NullJournal()
        eng.audit_logger.enabled = False
        self.exp_cfg = eng.exp_cfg
        self.screener.exp_cfg = eng.exp_cfg
        self.screener.closed_only = bool(eng.exp_cfg.closed_only)
        self.db, self.engine = db, eng

    def _refresh_open(self):
        self.open_trades = self.db.get_open_trades()
        self.prices.open_info = {t["symbol"].upper(): (t["direction"], t["stop_loss"], t["take_profit"])
                                 for t in self.open_trades}

    def _path_step(self, minute_ms: int):
        """minute_ms dakikasının M1 mumu kapandı: açık pozisyonları bu mumun yolunda yönet."""
        if not self.open_trades:
            return
        bars, touched = {}, False
        for t in self.open_trades:
            sym = t["symbol"].upper()
            b = self.market.minute_bar(sym, minute_ms)
            if b is None:
                continue
            bars[sym] = b
            o, h, l, c = b
            buy = t["direction"] in ("BUY", "BULLISH")
            sl, tp = t["stop_loss"], t["take_profit"]
            if (buy and (l <= sl or h >= tp)) or (not buy and (h >= sl or l <= tp)):
                touched = True
        if not touched:
            return
        self.clock.set(datetime.fromtimestamp((minute_ms + MIN_MS) / 1000, tz=timezone.utc))
        self.prices.bar = bars
        for mode in ("adverse", "favorable"):
            self.prices.mode = mode
            closed = self.engine.manage_positions()
            if closed:
                self._refresh_open()
        self.prices.mode, self.prices.bar = "close", {}

    def _set_market(self, market: HistoricalMarket):
        self.market = market
        self.prices.market = market
        self.screener.market = market

    async def _loop(self, minutes, blocked: List[Dict[str, Any]]) -> int:
        cycles = 0
        cad = self.cfg.cadence_min
        start_ms = int(self.cfg.start.timestamp() * 1000)
        for m in minutes:
            m = int(m)
            self._path_step(m)
            as_of_ms = m + MIN_MS
            if as_of_ms < start_ms:
                continue
            minute_of_hour = (as_of_ms // MIN_MS) % 60
            due = (minute_of_hour == 0) if cad == 0 else ((as_of_ms // MIN_MS) % cad == 0)
            if not due:
                continue
            now = datetime.fromtimestamp(as_of_ms / 1000, tz=timezone.utc)
            self.clock.set(now)
            res = await self.engine.run_cycle()
            cycles += 1
            for b in res.get("blocked", []):
                blocked.append({"time": now.isoformat(), **b})
            if res.get("trades_opened") or res.get("trades_closed"):
                self._refresh_open()
        return cycles

    def _capture_spreads(self):
        """Parça piyasası bellekten atılmadan önce giriş/çıkış spread'lerini kaydet."""
        for t in self._read_trades():
            for side, col in (("entry", "entry_time"), ("exit", "exit_time")):
                key = (t["id"], side)
                if key in self._spreads or not t.get(col):
                    continue
                v = self.market.spread(t["symbol"], datetime.fromisoformat(t[col]))
                if v is not None:
                    self._spreads[key] = v

    async def _run(self, chunks=None) -> RunResult:
        """chunks: [(market_yükleyici, başlangıç, bitiş), ...] — uzun dönemler için ay ay bellek dostu koşu.
        Motor durumu (açık pozisyon, cooldown, kullanılan bölgeler) aynı DB'de kaldığı için parçalar arasında korunur."""
        if chunks is None:
            chunks = [(lambda: self.market, self.cfg.start, self.cfg.end)]
        self._spreads: Dict[tuple, float] = {}
        blocked: List[Dict[str, Any]] = []
        cycles = 0
        for i, (load, c0, c1) in enumerate(chunks):
            market = load()
            if i == 0:
                self.market = market
                self._build_engine()
                self._refresh_open()
            else:
                self._set_market(market)
            lo = c0 - timedelta(minutes=1) if i == 0 else c0
            cycles += await self._loop(self.market.all_minutes(lo, c1), blocked)
            self._capture_spreads()
        trades = self._collect_trades()
        signals = self.db.get_signals(limit=10_000_000)
        accounting = self._accounting(trades)
        return RunResult(trades=trades, blocked=blocked, signals=signals, cycles=cycles, accounting=accounting,
                         config={"symbols": self.cfg.symbols, "start": self.cfg.start.isoformat(),
                                 "end": self.cfg.end.isoformat(), "cadence_min": self.cfg.cadence_min,
                                 "kv": self.cfg.kv, "include_forming": self.cfg.include_forming,
                                 "seed": self.cfg.seed, "chunks": len(chunks),
                                 "news": "none" if self.cfg.news is None else type(self.cfg.news).__name__})

    def _accounting(self, trades: List[Dict[str, Any]]) -> Dict[str, Any]:
        """V3: Σ işlem PnL = bakiye değişimi = günlük defter toplamı (canlı defter kodu, sim saatle)."""
        self.engine.update_daily_ledger(self.clock.now())
        closed_pnl = round(sum(t["pnl"] or 0.0 for t in trades if t["status"] == "CLOSED"), 2)
        s = self.engine.get_operations_summary()
        bal = round(s.current_balance - s.initial_balance, 2)
        ledger = round(sum(r["realized_net"] or 0.0 for r in self.db.get_daily_rows()), 2)
        ok = abs(closed_pnl - bal) < 0.05 and abs(closed_pnl - ledger) < 0.05
        return {"sum_trade_pnl": closed_pnl, "balance_change": bal, "ledger_sum": ledger, "ok": ok,
                "ledger_days": len(self.db.get_daily_rows())}

    def _read_trades(self) -> List[Dict[str, Any]]:
        import sqlite3
        conn = sqlite3.connect(self.workdir / "bt.db")
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute(
            "SELECT t.*, s.score AS signal_score, s.reason AS signal_reason FROM trades t "
            "LEFT JOIN signals s ON s.signal_uid = t.signal_uid ORDER BY t.id")]  # P0.3: sinyal üst verisi
        conn.close()
        return rows

    def _collect_trades(self) -> List[Dict[str, Any]]:
        rows = self._read_trades()
        for t in rows:
            risk = abs(t["entry_price"] - t["stop_loss"]) or float("nan")
            t["entry_spread"] = self._spreads.get((t["id"], "entry"), 0.0)
            if t["status"] == "CLOSED" and t["exit_price"] is not None:
                t["exit_spread"] = self._spreads.get((t["id"], "exit"), 0.0)
                sign = 1 if t["direction"] in ("BUY", "BULLISH") else -1
                t["r_gross"] = round(sign * (t["exit_price"] - t["entry_price"]) / risk, 6)
                t["r_net"] = round(t["r_gross"] - (t["entry_spread"] / 2 + t["exit_spread"] / 2) / risk, 6)
            else:
                t["exit_spread"] = None
                t["r_gross"] = t["r_net"] = None
        return rows

    def run(self, chunks=None) -> RunResult:
        try:
            return asyncio.run(self._run(chunks))
        finally:
            if self._own_dir:
                shutil.rmtree(self.workdir, ignore_errors=True)


def _scratch() -> str:
    import os
    d = os.environ.get("SINYALCI_TEST_TMP") or os.environ.get("TMPDIR") or "/tmp"
    Path(d).mkdir(parents=True, exist_ok=True)
    return d
