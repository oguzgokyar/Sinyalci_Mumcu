import asyncio
import json
import threading
import uuid
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, Field

from src.common.types import Direction, TimeFrame
from src.storage.db_manager import DatabaseManager
from src.storage.event_logger import AuditLogger, ScanDiffTracker
from src.execution.screener_engine import ScreenerEngine, ScreenerCandidate
from src.ml.news_guard import NewsGuard
from src.ml.news_service import NewsService
from src.ingestion.live_feed import is_in_rollover_window, SYMBOL_ALIAS_MAP
from src.common.settings_schema import (
    SignalLifecycleConfig, CircuitBreakerConfig, MarketCalendarGuardConfig, ChainExperimentConfig, ChartDisplayConfig, TradeGeometryConfig,
)
from src.common import market_calendar
from src.execution.signal_lifecycle import compute_expires_at, evaluate_signal
from src.backtest.recorder import JournalWriter
from src.execution import decision_chain as chain

SIGNAL_LIFECYCLE_KV_KEY = "signal_lifecycle_config"
CIRCUIT_BREAKER_KV_KEY = "circuit_breaker_config"
COOLDOWNS_KV_KEY = "symbol_cooldowns"
TRADED_ZONES_KV_KEY = "traded_zones"
MARKET_CALENDAR_KV_KEY = "market_calendar_guard"
CHAIN_EXP_KV_KEY = "chain_experiment_config"
CHART_DISPLAY_KV_KEY = "chart_display_config"
TRADED_ZONE_TTL = timedelta(days=7)
BROKER_DAY_START_HOUR_UTC = 22
TSI_DAY_START_HOUR_UTC = 21  # TSİ (UTC+3) gece yarısı
DAY_START_HOUR_UTC = {"utc": 0, "broker": BROKER_DAY_START_HOUR_UTC, "tsi": TSI_DAY_START_HOUR_UTC}


# Giriş kapısı (A2): OHLC fiyatı canlı fiyattan bu kadar ATR'den fazla saparsa veri bayat sayılır
MAX_FEED_DRIFT_ATR = 0.25
# Saat başından sonra yeni H1 mumunun gelmesi için tanınan tolerans
BAR_GRACE = timedelta(minutes=3)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def compute_day_start(now: datetime, boundary: str = "utc") -> datetime:
    """Günlük hesabın başlangıcı: UTC 00:00, broker günü (22:00 UTC) veya TSİ gece yarısı (21:00 UTC)."""
    now = now.astimezone(timezone.utc)
    hour = DAY_START_HOUR_UTC.get(boundary, 0)
    start = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if start > now:
        start -= timedelta(days=1)
    return start


def day_label(day_start: datetime, boundary: str = "utc") -> str:
    """Gün anahtarı (YYYY-MM-DD): UTC → aynı tarih; TSİ → yerel tarih; broker → işlem günü (ertesi tarih)."""
    hour = DAY_START_HOUR_UTC.get(boundary, 0)
    shift = timedelta(hours=(24 - hour) % 24)
    return (day_start.astimezone(timezone.utc) + shift).date().isoformat()


def generate_signal_uid(symbol: str, now: Optional[datetime] = None) -> str:
    """Generates unique tracking UID: e.g. #SIG-XAU-2611-9F2B"""
    now = now or _utcnow()
    sym_short = symbol[:3].upper()
    date_part = now.strftime("%y%m")
    hex_part = uuid.uuid4().hex[:4].upper()
    return f"#SIG-{sym_short}-{date_part}-{hex_part}"


def calculate_trade_metrics(
    symbol: str,
    direction: str,
    entry: float,
    curr_price: float,
    sl: float,
    tp: float,
    lot: float
) -> Tuple[float, float, float, float, float, float]:
    """
    Calculates: (pnl_usd, tp_val_usd, sl_risk_usd, dist_tp_pips, dist_sl_pips, pip_size)
    Handles Forex (100,000 contract size), JPY pairs, Gold (100 oz), Silver (5000 oz), Indices (1.0).
    """
    sym = symbol.upper()
    is_gold = "XAU" in sym
    is_silver = "XAG" in sym
    is_nas = "NAS" in sym or "TEC" in sym or "US30" in sym or "SPX" in sym
    is_jpy = "JPY" in sym

    if is_gold:
        pip_size = 0.1
        contract_size = 100.0
    elif is_silver:
        pip_size = 0.01
        contract_size = 5000.0
    elif is_nas:
        pip_size = 1.0
        contract_size = 1.0
    elif is_jpy:
        pip_size = 0.01
        contract_size = 100000.0
    else:  # Standard Forex (EURUSD, GBPUSD, etc.)
        pip_size = 0.0001
        contract_size = 100000.0

    is_buy = direction in ["BUY", "BULLISH"]

    if is_buy:
        price_diff = curr_price - entry
        dist_tp = max(0.0, tp - curr_price)
        dist_sl = max(0.0, curr_price - sl)
        tp_diff = tp - entry
        sl_diff = abs(entry - sl)
    else:
        price_diff = entry - curr_price
        dist_tp = max(0.0, curr_price - tp)
        dist_sl = max(0.0, sl - curr_price)
        tp_diff = entry - tp
        sl_diff = abs(sl - entry)

    if is_jpy and curr_price > 0:
        pnl_usd = (price_diff * lot * contract_size) / curr_price
        tp_val_usd = (tp_diff * lot * contract_size) / curr_price
        sl_risk_usd = (sl_diff * lot * contract_size) / curr_price
    else:
        pnl_usd = price_diff * lot * contract_size
        tp_val_usd = tp_diff * lot * contract_size
        sl_risk_usd = sl_diff * lot * contract_size

    dist_tp_pips = round(dist_tp / pip_size, 1)
    dist_sl_pips = round(dist_sl / pip_size, 1)

    return (
        round(pnl_usd, 2),
        round(tp_val_usd, 2),
        round(sl_risk_usd, 2),
        dist_tp_pips,
        dist_sl_pips,
        pip_size
    )


def evaluate_exit(direction: str, sl: float, tp: float, price: float, fsm: str):
    """SL/TP1 çıkış kararı. (reason, exit_price) veya None döner.

    - SL: anlık fiyattan dolar (slippage gerçekçi). fsm RISK_FREE ise BE_EXIT (eski kayıtlar).
    - TP1: take_profit seviyesinden dolar, tam kapanış.
    SL önce kontrol edilir (aynı anda ikisi geçerliyse muhafazakar davran).
    """
    is_buy = direction in ("BUY", "BULLISH")
    sl_hit = price <= sl if is_buy else price >= sl
    tp_hit = price >= tp if is_buy else price <= tp
    if sl_hit:
        return ("BE_EXIT" if fsm == "RISK_FREE" else "SL_HIT", price)
    if tp_hit:
        return ("TP1_HIT", tp)
    return None


class PaperPosition(BaseModel):
    id: int
    signal_uid: Optional[str] = None
    symbol: str
    direction: str
    entry_price: float
    current_price: float
    sl: float
    tp1: float
    tp2: float
    lot_size: float
    pnl: float
    pnl_pct: float
    target_pnl_usd: float
    max_risk_usd: float
    distance_to_tp_pips: float
    distance_to_sl_pips: float
    status: str  # OPEN, CLOSED
    fsm_state: str  # IN_POSITION, RISK_FREE, RUNNER_TRAIL
    entry_time: str
    holding_minutes: int
    exit_time: Optional[str] = None
    exit_reason: Optional[str] = None


class AutopilotState(BaseModel):
    enabled: bool = True
    initial_balance: float = 50000.0
    current_balance: float = 50000.0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    equity: float = 50000.0
    open_positions_count: int = 0
    total_trades_count: int = 0
    winning_trades_count: int = 0
    losing_trades_count: int = 0
    win_rate_pct: float = 0.0
    risk_pct_per_trade: float = 1.0  # 1%
    risk_per_trade_usd: float = 500.0  # 1% of balance
    target_profit_usd: float = 1000.0  # 1:2 RR
    daily_drawdown_limit_pct: float = 3.0
    daily_circuit_breaker_active: bool = False
    reentry_cooldown_min: float = 1.0
    last_scan_time: Optional[str] = None
    # Günlük PnL (gün sınırı: circuit_breaker_config.day_boundary)
    daily_loss_usd: float = 0.0          # Bugün kapanan zararlı işlemlerin toplamı (<= 0)
    daily_profit_usd: float = 0.0        # Bugün kapanan kârlı işlemlerin toplamı (>= 0)
    daily_net_pnl: float = 0.0           # Günlük zarar + kâr + yüzen
    daily_loss_count: int = 0
    daily_profit_count: int = 0
    daily_loss_limit_usd: float = 0.0    # Negatif eşik
    day_start: Optional[str] = None
    # Devre kesici durumu
    circuit_breaker_enabled: bool = True
    circuit_limit_exceeded: bool = False
    circuit_override_active: bool = False
    generate_signals_when_locked: bool = True
    open_stop_risk_usd: float = 0.0


class _ModuleClock:
    """Varsayılan saat: modül düzeyindeki _utcnow (testler onu sabitleyebilir)."""

    def now(self) -> datetime:
        return _utcnow()


class AutopilotEngine:
    """
    Autonomous Trading & Paper Trading Manager for Sinyalci Mumcu.
    Features:
    - Unique Signal UID Tracking (#SIG-SYM-YYMM-HEX) throughout trade life
    - Parallel Multi-Symbol screener scan with dynamic symbol list
    - Live Floating PnL calculation against Biquote real-time price
    - Paper Trading execution: IN_POSITION -> TP1_HIT (tam kapanış) / SL_HIT -> CLOSED
    - Daily Drawdown Circuit Breaker & News/Rollover guards
    """

    def __init__(self, db: DatabaseManager, screener: ScreenerEngine, news_service: Optional[NewsService] = None,
                 clock: Optional[Any] = None, price_source: Optional[Any] = None,
                 uid_fn: Optional[Any] = None, rollover_fn: Optional[Any] = None):
        # Portlar (BT2): canlıda varsayılanlar bugünkü davranışın aynısı; backtest SimClock, geçmiş fiyat,
        # deterministik UID ve kendi rollover fonksiyonunu verir. Karar kodu iki ortamda da aynıdır.
        self.clock = clock or _ModuleClock()
        self.price_source = price_source
        self.uid_fn = uid_fn or (lambda sym: generate_signal_uid(sym, self.clock.now()))
        self.rollover_fn = rollover_fn or (lambda dt: is_in_rollover_window(dt))
        self.db = db
        self.screener = screener
        # Tek haber kaynağı (A5): routes.py kokpitle aynı örneği verir
        self.news_service = news_service or NewsService()
        self.news_guard = self.news_service.guard
        self.is_running = False
        self.live_engine: Optional[Any] = None
        self.chart_cfg: ChartDisplayConfig = ChartDisplayConfig()
        self.symbol_cooldowns: Dict[str, datetime] = {}
        # BT0.3: karar günlüğü (her döngünün girdileri + kararı); canlı davranışı değiştirmez
        self.journal = JournalWriter()
        self._cycle_ctx: Dict[str, Any] = {}
        self.pipeline_stats = chain.PipelineStats()
        self.audit_logger = AuditLogger(db=self.db, clock=self.clock)
        self._scan_tracker = ScanDiffTracker()
        self._last_locked_state: Optional[bool] = None
        self._exit_lock = threading.Lock()

        self._load_config()

    def set_symbol_cooldown(self, symbol: str, minutes: Optional[float] = None):
        """Sets re-entry cooldown on a symbol to prevent immediate duplicate trades (defaults to configured minutes, e.g. 1.0 min)."""
        dur = self.reentry_cooldown_min if minutes is None else minutes
        now = self.clock.now()
        self.symbol_cooldowns[symbol.upper()] = now + timedelta(minutes=dur)
        self._persist_cooldowns()

    def clear_symbol_cooldown(self, symbol: Optional[str] = None):
        """Clears cooldown for a specific symbol or all symbols."""
        if symbol:
            self.symbol_cooldowns.pop(symbol.upper(), None)
        else:
            self.symbol_cooldowns.clear()
        self._persist_cooldowns()

    def _persist_cooldowns(self):
        """Bekleme sürelerini KV'ye yazar; yeniden başlatmada sıfırlanmasın."""
        data = {s: t.isoformat() for s, t in self.symbol_cooldowns.items()}
        self.db.set_kv(COOLDOWNS_KV_KEY, json.dumps(data))

    def _load_cooldowns(self):
        now = self.clock.now()
        try:
            raw = json.loads(self.db.get_kv(COOLDOWNS_KV_KEY, "") or "{}")
            self.symbol_cooldowns = {
                s: datetime.fromisoformat(t) for s, t in raw.items() if datetime.fromisoformat(t) > now
            }
        except Exception:
            self.symbol_cooldowns = {}

    def is_in_cooldown(self, symbol: str, current_time: Optional[datetime] = None) -> bool:
        """Returns True if symbol is within the re-entry cooldown window."""
        if current_time is None:
            current_time = self.clock.now()
        expiry = self.symbol_cooldowns.get(symbol.upper())
        if expiry and current_time < expiry:
            return True
        return False

    def _load_config(self):
        val = self.db.get_kv("autopilot_enabled", "true")
        self.enabled = val.lower() == "true"
        try:
            self.initial_balance = float(self.db.get_kv("paper_initial_balance", "50000.0"))
        except ValueError:
            self.initial_balance = 50000.0

        try:
            self.risk_pct = float(self.db.get_kv("paper_risk_pct", "1.0"))
        except ValueError:
            self.risk_pct = 1.0

        try:
            self.daily_drawdown_limit_pct = float(self.db.get_kv("daily_drawdown_limit_pct", "3.0"))
        except ValueError:
            self.daily_drawdown_limit_pct = 3.0

        try:
            self.reentry_cooldown_min = float(self.db.get_kv("reentry_cooldown_min", "1.0"))
        except ValueError:
            self.reentry_cooldown_min = 1.0

        raw_cfg = self.db.get_kv(SIGNAL_LIFECYCLE_KV_KEY, "")
        try:
            self.signal_cfg = SignalLifecycleConfig.model_validate_json(raw_cfg) if raw_cfg else SignalLifecycleConfig()
        except Exception:
            self.signal_cfg = SignalLifecycleConfig()
        raw_cb = self.db.get_kv(CIRCUIT_BREAKER_KV_KEY, "")
        try:
            self.circuit_cfg = CircuitBreakerConfig.model_validate_json(raw_cb) if raw_cb else CircuitBreakerConfig()
        except Exception:
            self.circuit_cfg = CircuitBreakerConfig()
        raw_mc = self.db.get_kv(MARKET_CALENDAR_KV_KEY, "")
        try:
            self.calendar_cfg = MarketCalendarGuardConfig.model_validate_json(raw_mc) if raw_mc else MarketCalendarGuardConfig()
        except Exception:
            self.calendar_cfg = MarketCalendarGuardConfig()
        self.geometry_error = None
        try:
            raw_geometry = self.db.get_kv("trade_geometry_config", "")
            self.geometry_cfg = TradeGeometryConfig.model_validate_json(raw_geometry) if raw_geometry else TradeGeometryConfig()
        except ValueError:
            self.geometry_cfg = TradeGeometryConfig()
            self.geometry_error = "SL/TP yapılandırması geçersiz"
        raw_exp = self.db.get_kv(CHAIN_EXP_KV_KEY, "")
        self.exp_cfg_error: Optional[str] = None
        try:
            self.exp_cfg = ChainExperimentConfig.model_validate_json(raw_exp) if raw_exp else ChainExperimentConfig()
        except Exception as e:
            # Bozuk ayar sessizce eski stratejiye dönmesin: yeni işlem CONFIG_INVALID ile kilitlenir
            self.exp_cfg = ChainExperimentConfig()
            self.exp_cfg_error = f"{CHAIN_EXP_KV_KEY} okunamadı: {type(e).__name__}"
            print(f"UYARI: {self.exp_cfg_error} — yeni işlem açılışı kilitlendi")
        if hasattr(self, "screener") and hasattr(self.screener, "exp_cfg"):
            self.screener.exp_cfg = self.exp_cfg
        raw_chart = self.db.get_kv(CHART_DISPLAY_KV_KEY, "")
        try:
            self.chart_cfg = ChartDisplayConfig.model_validate_json(raw_chart) if raw_chart else ChartDisplayConfig()
        except Exception:
            self.chart_cfg = ChartDisplayConfig()
        le = self.live_engine
        if le is not None and hasattr(le, "chart_candle_limit"):
            le.chart_candle_limit = self.chart_cfg.candle_count
        if self.signal_cfg.enabled:
            self._backfill_legacy_signals()
        self._load_cooldowns()
        self._load_traded_zones()

    # ---------- A7: bölge başına tek işlem ----------
    @staticmethod
    def zone_key(cand: ScreenerCandidate, fallback: bool = False) -> Optional[str]:
        if cand.ob_created_at and cand.ob_top is not None and cand.ob_bottom is not None:
            return f"{cand.ticker.upper()}|{cand.setup}|{cand.ob_created_at}|{round(cand.ob_top, 5)}|{round(cand.ob_bottom, 5)}"
        if fallback and cand.bar_time and cand.price > 0:
            p = round(cand.price, 5)
            return f"{cand.ticker.upper()}|{cand.setup}|{cand.bar_time}|{p}|{p}"
        return None

    def _is_zone_used(self, cand: ScreenerCandidate, zkey: Optional[str]) -> bool:
        if zkey and zkey in self.traded_zones:
            return True
        ratio = self.exp_cfg.zone_overlap_ratio if getattr(self, "exp_cfg", None) else 0.0
        if ratio and ratio > 0 and cand.ob_bottom is not None and cand.ob_top is not None:
            sym_u = cand.ticker.upper()
            cur_span = (cand.ob_bottom, cand.ob_top)
            for k in self.traded_zones:
                parts = k.split("|")
                if len(parts) != 5 or parts[0] != sym_u or parts[1] != cand.setup:
                    continue
                try:
                    top_s, bot_s = float(parts[3]), float(parts[4])
                except ValueError:
                    continue
                if chain.zones_overlap(cur_span, (bot_s, top_s)) >= ratio:
                    return True
        return False

    def zone_used_by_key(self, zkey: Optional[str]) -> bool:
        """Sinyalde saklı bölge anahtarıyla ZONE_USED kontrolü (elle uygulama; otopilotla aynı kural)."""
        if not zkey:
            return False
        parts = zkey.split("|")
        try:
            top, bottom = float(parts[3]), float(parts[4])
        except (IndexError, ValueError):
            return zkey in self.traded_zones
        probe = SimpleNamespace(ticker=parts[0], setup=parts[1], ob_top=top, ob_bottom=bottom)
        return self._is_zone_used(probe, zkey)

    def save_trade_geometry_config(self, cfg: TradeGeometryConfig) -> TradeGeometryConfig:
        if cfg != self.geometry_cfg or self.geometry_error:
            self.db.save_trade_geometry(cfg.model_dump_json())
            self.geometry_cfg = cfg
            self.geometry_error = None
        return cfg

    def save_chain_experiment_config(self, cfg: ChainExperimentConfig) -> ChainExperimentConfig:
        self.db.set_kv(CHAIN_EXP_KV_KEY, cfg.model_dump_json())
        self.exp_cfg = cfg
        self.exp_cfg_error = None
        if hasattr(self, "screener") and hasattr(self.screener, "exp_cfg"):
            self.screener.exp_cfg = cfg
        return cfg

    def save_chart_display_config(self, cfg: ChartDisplayConfig) -> ChartDisplayConfig:
        """Kokpit grafik mum sayısını kalıcı yazar ve canlı motora uygular."""
        self.db.set_kv(CHART_DISPLAY_KV_KEY, cfg.model_dump_json())
        self.chart_cfg = cfg
        le = self.live_engine
        if le is not None and hasattr(le, "chart_candle_limit"):
            le.chart_candle_limit = cfg.candle_count
        return cfg

    def _load_traded_zones(self):
        cutoff = self.clock.now() - TRADED_ZONE_TTL
        try:
            raw = json.loads(self.db.get_kv(TRADED_ZONES_KV_KEY, "") or "{}")
            self.traded_zones = {k: v for k, v in raw.items() if datetime.fromisoformat(v) > cutoff}
        except Exception:
            self.traded_zones = {}

    def _mark_zone_traded(self, key: str):
        self.traded_zones[key] = self.clock.now().isoformat()
        self.db.set_kv(TRADED_ZONES_KV_KEY, json.dumps(self.traded_zones))

    def save_market_calendar_config(self, cfg: MarketCalendarGuardConfig) -> MarketCalendarGuardConfig:
        """Piyasa takvimi kalkanı ayarlarını kalıcı yazar ve çalışan motora anında uygular."""
        self.db.set_kv(MARKET_CALENDAR_KV_KEY, cfg.model_dump_json())
        self.calendar_cfg = cfg
        return cfg

    def calendar_block(self, symbol: str, now: datetime):
        """Yeni işlemi engelleyen takvim nedeni (tatil, kapalı seans, NY rollover...) ya da None."""
        cfg = self.calendar_cfg
        extra = None
        if cfg.enabled and cfg.use_ff_holidays and hasattr(self.news_service, "holidays"):
            try:
                extra = self.news_service.holidays()
            except Exception:
                extra = None
        return market_calendar.evaluate(symbol, now, cfg, extra=extra, rollover_fn=self.rollover_fn)

    def save_circuit_breaker_config(self, cfg: CircuitBreakerConfig) -> CircuitBreakerConfig:
        """Devre kesici ayarlarını kalıcı yazar ve çalışan motora anında uygular."""
        self.db.set_kv(CIRCUIT_BREAKER_KV_KEY, cfg.model_dump_json())
        self.circuit_cfg = cfg
        return cfg

    def override_circuit_breaker_today(self, active: bool = True) -> CircuitBreakerConfig:
        """Bugünkü kilidi elle açar (ertesi gün kendiliğinden biter) veya geri alır."""
        boundary = self.circuit_cfg.day_boundary
        day_key = day_label(compute_day_start(self.clock.now(), boundary), boundary)
        cfg = self.circuit_cfg.model_copy(update={"override_day": day_key if active else None})
        return self.save_circuit_breaker_config(cfg)

    def _backfill_legacy_signals(self) -> int:
        cfg = self.signal_cfg
        return self.db.backfill_signal_expiry(lambda created, symbol: compute_expires_at(created, symbol, cfg))

    def save_signal_lifecycle_config(self, cfg: SignalLifecycleConfig) -> SignalLifecycleConfig:
        """Sinyal yaşam döngüsü ayarlarını kalıcı yazar ve çalışan motora anında uygular."""
        self.db.set_kv(SIGNAL_LIFECYCLE_KV_KEY, cfg.model_dump_json())
        self.signal_cfg = cfg
        if cfg.enabled:
            self._backfill_legacy_signals()
        return cfg

    def reset_wallet(self, initial_balance: float = 50000.0):
        """Resets paper wallet balance and wipes open simulated trades."""
        self.initial_balance = initial_balance
        self.db.set_kv("paper_initial_balance", str(initial_balance))
        # Tüm açık işlemleri canlı fiyat ve gerçek PnL ile kapat
        res = self.close_all("WALLET_RESET")
        self.audit_logger.log(
            "SYSTEM",
            "WALLET_RESET",
            f"Sanal kasa ${initial_balance:,.2f} olarak sıfırlandı ({res['closed']} açık işlem kapatıldı)",
            source="manual",
            details={"initial_balance": initial_balance, **res},
        )

    def close_all(self, reason: str) -> Dict[str, Any]:
        """Tüm açık işlemleri canlı mid fiyat ve gerçek PnL ile kapatır (acil kapatma / kasa sıfırlama).

        Canlı fiyat alınamazsa giriş fiyatından 0 PnL ile kapatılır ve neden `<reason>_NOPRICE` olarak işaretlenir.
        """
        closed = 0
        noprice = 0
        for t in self.db.get_open_trades():
            sym = t["symbol"]
            price = self.get_realtime_price(sym, fallback_price=None, allow_cache=False)
            if price and price > 0:
                pnl, _, _, _, _, _ = calculate_trade_metrics(
                    sym, t["direction"], t["entry_price"], price, t["stop_loss"], t["take_profit"], t["lot_size"]
                )
                ok = self.db.close_trade(t["id"], exit_price=price, pnl=round(pnl, 2), exit_reason=reason)
                exit_px, real_pnl, real_reason = price, round(pnl, 2), reason
            else:
                noprice += 1
                real_reason = f"{reason}_NOPRICE"
                ok = self.db.close_trade(t["id"], exit_price=t["entry_price"], pnl=0.0,
                                         exit_reason=real_reason)
                exit_px, real_pnl = t["entry_price"], 0.0
            if ok:
                closed += 1
                self.set_symbol_cooldown(sym)
                self.audit_logger.log(
                    "TRADE",
                    "TRADE_CLOSED",
                    f"{sym} #{t['id']} kapandı ({real_reason}) @ {exit_px} · PnL: {real_pnl:+.2f} $",
                    severity="WARN" if real_pnl < 0 else "INFO",
                    symbol=sym,
                    signal_uid=t.get("signal_uid"),
                    trade_id=t["id"],
                    source="manual",
                    details={"reason": real_reason, "exit_price": exit_px, "pnl": real_pnl},
                )
        if reason == "PANIC_CLOSE":
            self.audit_logger.log(
                "RISK",
                "PANIC_CLOSE",
                f"Acil kapatma (PANIC_CLOSE): {closed} pozisyon kapatıldı (fiyatsız: {noprice})",
                severity="WARN",
                source="manual",
                details={"closed": closed, "noprice": noprice},
            )
        return {"closed": closed, "noprice": noprice}

    def toggle_autopilot(self, enabled: bool) -> bool:
        self.enabled = enabled
        self.db.set_kv("autopilot_enabled", "true" if enabled else "false")
        self.audit_logger.log(
            "SYSTEM",
            "AUTOPILOT_TOGGLED",
            f"Otopilot {'AÇIK' if enabled else 'KAPALI'} durumuna getirildi",
            source="api",
            details={"enabled": bool(enabled)},
        )
        return self.enabled

    def get_watchlist(self) -> List[str]:
        raw = self.db.get_kv("watchlist_symbols", "")
        if raw:
            try:
                symbols = json.loads(raw)
                if isinstance(symbols, list) and symbols:
                    return symbols
            except Exception:
                pass
        return self.screener.watchlist

    def set_watchlist(self, symbols: List[str]) -> List[str]:
        clean = [s.strip().upper() for s in symbols if s.strip()]
        if not clean:
            clean = list(self.screener.DEFAULT_WATCHLIST)
        self.screener.watchlist = clean
        self.db.set_kv("watchlist_symbols", json.dumps(clean))
        return clean

    def add_to_watchlist(self, symbol: str) -> List[str]:
        sym = symbol.strip().upper()
        current = self.get_watchlist()
        if sym and sym not in current:
            current.append(sym)
            return self.set_watchlist(current)
        return current

    def remove_from_watchlist(self, symbol: str) -> List[str]:
        sym = symbol.strip().upper()
        current = self.get_watchlist()
        if sym in current:
            current.remove(sym)
            return self.set_watchlist(current)
        return current

    def get_realtime_price(self, symbol: str, fallback_price: Optional[float] = None, allow_cache: bool = True) -> float:
        """
        Retrieves the freshest sub-second market price:
        1. LiveEngine's WebSocket tick (if connected and < 15s fresh)
        2. LiveEngine fast_current_price (if primary symbol)
        3. Fast Biquote REST lookup
        4. Screener cached radar
        5. Fallback price (e.g. entry price)
        """
        import time
        from src.ingestion.live_feed import SYMBOL_ALIAS_MAP, fetch_biquote_quote

        sym = symbol.strip().upper()
        # Backtest/enjekte fiyat kaynağı: canlı akış katmanları atlanır
        if self.price_source is not None:
            p = self.price_source(sym)
            return float(p) if p and p > 0 else float(fallback_price or 0.0)
        api_sym = SYMBOL_ALIAS_MAP.get(sym, sym)

        # 1. WebSocket Tick (sub-second)
        if hasattr(self, "live_engine") and self.live_engine and self.live_engine.ws_client:
            tick = self.live_engine.ws_client.get_latest_tick(sym) or self.live_engine.ws_client.get_latest_tick(api_sym)
            if tick:
                epoch = tick.get("epoch", 0)
                if time.time() - epoch < 15.0:
                    p = tick.get("mid") or tick.get("bid")
                    if p and p > 0:
                        return float(p)

        # 2. LiveEngine fast current price — yalnız fiyatın etiketi istenen sembolse (Faz A: Kokpit sembol
        #    değişimi sırasında başka sembolün fiyatı buraya sızamaz; etiketsiz değer kullanılmaz)
        le = getattr(self, "live_engine", None)
        if le is not None and getattr(le, "fast_current_price", None):
            tag = str(getattr(le, "fast_price_symbol", None) or "").upper()
            if tag and SYMBOL_ALIAS_MAP.get(tag, tag) == api_sym:
                return float(le.fast_current_price)

        # 3. Direct fast snapshot REST
        fast_p = fetch_biquote_quote(sym)
        if fast_p and fast_p > 0:
            return float(fast_p)

        # 4. Screener cached radar (karar amaçlı çağrılarda kapatılır: allow_cache=False)
        if allow_cache:
            radar = self.screener.cached_radar.get(sym) or self.screener.cached_radar.get(api_sym)
            if radar and radar.price > 0:
                return float(radar.price)

        # 5. Fallback
        return float(fallback_price or 0.0)

    def get_live_positions(self) -> List[PaperPosition]:
        """Calculates live floating PnL, target USD, pip distance and elapsed holding time."""
        open_trades = self.db.get_open_trades()
        positions = []
        now_dt = self.clock.now()

        for t in open_trades:
            sym = t["symbol"]
            curr_price = self.get_realtime_price(sym, fallback_price=t["entry_price"])
            direction = t["direction"]
            entry = t["entry_price"]
            sl = t["stop_loss"]
            tp = t["take_profit"]
            lot = t["lot_size"]
            fsm = t.get("fsm_state") or "IN_POSITION"
            signal_uid = t.get("signal_uid") or f"#SIG-{sym[:3]}-SIM"

            # Parse entry time & calculate holding minutes
            try:
                entry_dt = datetime.fromisoformat(t["entry_time"])
                holding_minutes = max(0, int((now_dt - entry_dt).total_seconds() / 60))
            except Exception:
                holding_minutes = 0

            pnl, tp_val, sl_risk, dist_tp_pips, dist_sl_pips, _ = calculate_trade_metrics(
                sym, direction, entry, curr_price, sl, tp, lot
            )

            pnl_pct = round((pnl / (self.initial_balance or 50000.0)) * 100.0, 2)
            is_gold_or_nas = "XAU" in sym or "NAS" in sym or "TEC" in sym

            positions.append(PaperPosition(
                id=t["id"],
                signal_uid=signal_uid,
                symbol=sym,
                direction=direction,
                entry_price=round(entry, 2 if is_gold_or_nas else 5),
                current_price=round(curr_price, 2 if is_gold_or_nas else 5),
                sl=round(sl, 2 if is_gold_or_nas else 5),
                tp1=round(tp, 2 if is_gold_or_nas else 5),
                tp2=round(tp + (tp - entry) if direction in ['BUY', 'BULLISH'] else tp - (entry - tp), 2 if is_gold_or_nas else 5),
                lot_size=lot,
                pnl=pnl,
                pnl_pct=pnl_pct,
                target_pnl_usd=tp_val,
                max_risk_usd=sl_risk,
                distance_to_tp_pips=dist_tp_pips,
                distance_to_sl_pips=dist_sl_pips,
                status=t.get("status", "OPEN"),
                fsm_state=fsm,
                entry_time=t["entry_time"],
                holding_minutes=holding_minutes
            ))

        return positions

    def _daily_totals(self, now_dt: datetime) -> Dict[str, Any]:
        """Gün başından bu yana kapanan işlemlerin kâr/zarar toplamları."""
        day_start = compute_day_start(now_dt, self.circuit_cfg.day_boundary)
        trades = self.db.get_closed_trades_since(day_start.isoformat())
        loss = profit = 0.0
        loss_n = profit_n = 0
        for t in trades:
            p = t.get("pnl", 0.0) or 0.0
            if p < 0:
                loss += p
                loss_n += 1
            elif p > 0:
                profit += p
                profit_n += 1
        return {
            "day_start": day_start, "loss": round(loss, 2), "profit": round(profit, 2),
            "loss_n": loss_n, "profit_n": profit_n,
        }

    def get_operations_summary(self) -> AutopilotState:
        open_trades = self.db.get_open_trades()
        stats = self.db.get_closed_trade_stats()

        realized_pnl = stats["pnl"]
        wins = stats["wins"]
        losses = stats["losses"]
        total_closed = stats["count"]
        win_rate = round((wins / total_closed * 100.0), 1) if total_closed > 0 else 0.0

        # Unreleased floating PnL
        live_positions = self.get_live_positions()
        unrealized_pnl = sum(p.pnl for p in live_positions)
        current_balance = self.initial_balance + realized_pnl
        equity = current_balance + unrealized_pnl

        risk_amount = round(current_balance * (self.risk_pct / 100.0), 2)
        target_amount = round(risk_amount * self.geometry_cfg.tp_r_multiple, 2)

        # Günlük Devre Kesici Kontrolü (yalnızca bugünün kapanışları + yüzen PnL veya açık SL riski)
        open_worst_pnl = 0.0
        open_stop_risk_usd = 0.0
        for t in open_trades:
            sl_pnl, _, sl_risk, _, _, _ = calculate_trade_metrics(
                t["symbol"], t["direction"], t["entry_price"], t["stop_loss"], t["stop_loss"], t["take_profit"], t["lot_size"]
            )
            open_stop_risk_usd += sl_risk
            cur_p = next((p.pnl for p in live_positions if p.id == t["id"]), sl_pnl)
            open_worst_pnl += min(cur_p, sl_pnl)

        now_dt = self.clock.now()
        daily = self._daily_totals(now_dt)
        daily_net = daily["loss"] + daily["profit"] + unrealized_pnl
        effective_daily_net = (daily["loss"] + daily["profit"] + open_worst_pnl) if self.circuit_cfg.include_open_stop_risk else daily_net
        daily_loss_limit = -(self.initial_balance * (self.daily_drawdown_limit_pct / 100.0))
        limit_exceeded = effective_daily_net <= daily_loss_limit
        override_key = day_label(daily["day_start"], self.circuit_cfg.day_boundary)
        override_active = self.circuit_cfg.override_day == override_key
        circuit_breaker = limit_exceeded and self.circuit_cfg.enabled and not override_active

        last_scan_iso = self.screener.last_scan_time.isoformat() if self.screener.last_scan_time else None

        return AutopilotState(
            enabled=self.enabled,
            initial_balance=round(self.initial_balance, 2),
            current_balance=round(current_balance, 2),
            realized_pnl=round(realized_pnl, 2),
            unrealized_pnl=round(unrealized_pnl, 2),
            equity=round(equity, 2),
            open_positions_count=len(open_trades),
            total_trades_count=total_closed,
            winning_trades_count=wins,
            losing_trades_count=losses,
            win_rate_pct=win_rate,
            risk_pct_per_trade=self.risk_pct,
            risk_per_trade_usd=risk_amount,
            target_profit_usd=target_amount,
            daily_drawdown_limit_pct=self.daily_drawdown_limit_pct,
            daily_circuit_breaker_active=circuit_breaker,
            reentry_cooldown_min=self.reentry_cooldown_min,
            last_scan_time=last_scan_iso,
            daily_loss_usd=daily["loss"],
            daily_profit_usd=daily["profit"],
            daily_net_pnl=round(daily_net, 2),
            daily_loss_count=daily["loss_n"],
            daily_profit_count=daily["profit_n"],
            daily_loss_limit_usd=round(daily_loss_limit, 2),
            day_start=daily["day_start"].isoformat(),
            circuit_breaker_enabled=self.circuit_cfg.enabled,
            circuit_limit_exceeded=limit_exceeded,
            circuit_override_active=override_active,
            generate_signals_when_locked=self.circuit_cfg.generate_signals_when_locked,
            open_stop_risk_usd=round(open_stop_risk_usd, 2),
        )

    def close_single_position(self, trade_id: int) -> Dict[str, Any]:
        """Manually closes a single paper position at current live market price."""
        open_trades = self.db.get_open_trades()
        target = next((t for t in open_trades if t["id"] == trade_id), None)
        if not target:
            return {"status": "error", "message": f"Trade #{trade_id} not found"}

        sym = target["symbol"]
        curr_price = self.get_realtime_price(sym, fallback_price=target["entry_price"])
        direction = target["direction"]
        entry = target["entry_price"]
        sl = target["stop_loss"]
        tp = target["take_profit"]
        lot = target["lot_size"]

        pnl, _, _, _, _, _ = calculate_trade_metrics(sym, direction, entry, curr_price, sl, tp, lot)
        closed_ok = self.db.close_trade(trade_id, exit_price=curr_price, pnl=round(pnl, 2), exit_reason="MANUAL_CLOSE")
        self.set_symbol_cooldown(sym)
        if closed_ok:
            self.audit_logger.log(
                "TRADE",
                "TRADE_CLOSED",
                f"{sym} #{trade_id} elle kapatıldı @ {curr_price} · PnL: {round(pnl, 2):+.2f} $",
                severity="WARN" if pnl < 0 else "INFO",
                symbol=sym,
                signal_uid=target.get("signal_uid"),
                trade_id=trade_id,
                source="manual",
                details={"reason": "MANUAL_CLOSE", "exit_price": curr_price, "pnl": round(pnl, 2)},
            )
        return {"status": "ok", "trade_id": trade_id, "pnl": round(pnl, 2), "exit_price": curr_price}

    def update_daily_ledger(self, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
        """Bugünün daily_pnl satırını günceller; biten günleri kesinleştirir, eksik günleri doldurur."""
        from src.execution.daily_ledger import DailyLedger
        return DailyLedger(self).update(now)

    def _entry_gate(self, cand: ScreenerCandidate) -> Tuple[bool, float, str]:
        """Canlı mid fiyatı alır; OHLC verisi bayat/kaymışsa adayı reddeder. (ok, canlı_fiyat, neden)"""
        live = self.get_realtime_price(cand.ticker, fallback_price=None, allow_cache=False)
        self._cycle_ctx.setdefault("prices", {})[cand.ticker] = live
        if not live or live <= 0:
            return False, 0.0, "NO_LIVE_PRICE"
        now = self.clock.now()
        if cand.bar_time:
            try:
                bar_dt = datetime.fromisoformat(cand.bar_time)
                hour_start = now.replace(minute=0, second=0, microsecond=0)
                stale_ref = (
                    hour_start - timedelta(hours=1)
                    if (getattr(self, "exp_cfg", None) and self.exp_cfg.closed_only)
                    else hour_start
                )
                if bar_dt < stale_ref and (now - hour_start) > BAR_GRACE:
                    cand.feed_stale = True
                    return False, live, "FEED_STALE"
            except ValueError:
                pass
        if cand.atr14 and cand.atr14 > 0:
            cand.drift_atr = round(abs(cand.price - live) / cand.atr14, 3)
            if cand.drift_atr > MAX_FEED_DRIFT_ATR:
                return False, live, "FEED_DRIFT"
        return True, float(live), ""

    def _is_locked_now(self) -> bool:
        """Devre kesici durumunu o anki günlük kapanışlar + yüzen PnL ile yeniden hesaplar."""
        return self.get_operations_summary().daily_circuit_breaker_active

    # ---------- Tek karar zinciri (INVARIANT 8): otopilot ve elle uygulama aynı kapıları kullanır ----------
    def entry_shield_block(self, symbol: str, now: datetime) -> Optional[Tuple[str, Optional[str]]]:
        """Yeni işlem kalkanları: bekleme süresi, haber, piyasa takvimi, deney zaman/sıklık filtreleri."""
        cfg_err = getattr(self, "exp_cfg_error", None) or getattr(self, "geometry_error", None)
        if cfg_err:
            return "CONFIG_INVALID", cfg_err
        if self.is_in_cooldown(symbol, now):
            return "COOLDOWN", None
        news = self.news_service.blocks_new_trade(symbol, now=now)
        if news:
            return news, None
        cal = self.calendar_block(symbol, now)
        if cal:
            return cal.code, (cal.detail or None)
        cfg = getattr(self, "exp_cfg", None)
        if cfg:
            now_utc = now.astimezone(timezone.utc)
            if cfg.block_friday_intraday and now_utc.weekday() == 4:
                return "FRIDAY_BLOCK", "Cuma gün içi"
            if cfg.block_hours_utc and now_utc.hour in cfg.block_hours_utc:
                return "SESSION_HOUR", f"{now_utc.hour:02d}:00 UTC"
            if cfg.max_trades_per_symbol_day is not None:
                day_start = compute_day_start(now_utc, self.circuit_cfg.day_boundary)
                if self.db.count_symbol_trades_opened_since(symbol, day_start.isoformat()) >= cfg.max_trades_per_symbol_day:
                    return "DAILY_SYM_CAP", f"Günlük {cfg.max_trades_per_symbol_day} işlem limiti"
        return None

    def risk_lock_block(self, symbol: str, open_symbols: set, open_count: int, locked: bool,
                        manual: bool = False) -> Optional[str]:
        """Risk kilitleri (sıra sabittir). manual=True: otopilot anahtarı aranmaz, kalan kilitler aynıdır."""
        if not manual and not self.enabled:
            return "AUTOPILOT_OFF"
        if symbol.upper() in {s.upper() for s in open_symbols}:
            return "SYMBOL_OPEN"
        if locked:
            return "CIRCUIT"
        if open_count >= chain.MAX_OPEN_POSITIONS:
            return "MAX_POSITIONS"
        return None

    def open_paper_trade(self, symbol: str, direction: str, price: float, sl: float, tp: float,
                         signal_uid: str, signal_id: int, lot_override: Optional[float] = None,
                         source: str = "autopilot") -> int:
        """Zincirin tek emir noktası: otopilot ve elle uygulama paper işlemi buradan açar."""
        if lot_override is not None:
            lot = lot_override
        elif getattr(self, "exp_cfg", None) and self.exp_cfg.lot_mode == "risk_pct":
            equity = self.initial_balance + self.db.get_closed_trade_stats()["pnl"]
            lot = chain.risk_based_lot(symbol, direction, price, sl, equity, self.risk_pct)
        else:
            lot = chain.lot_size(symbol)
        trade_id = self.db.record_trade(symbol=symbol, direction=direction, entry_price=price, stop_loss=sl,
                                        take_profit=tp, lot_size=lot, fsm_state="IN_POSITION",
                                        signal_uid=signal_uid)
        self.db.update_signal_status(signal_id, "EXECUTED")
        self.audit_logger.log(
            "TRADE",
            "TRADE_OPENED",
            f"{symbol} {direction} {lot} lot açıldı @ {price} (SL {sl} / TP {tp})",
            symbol=symbol,
            signal_uid=signal_uid,
            trade_id=trade_id,
            source=source,
            details={"direction": direction, "entry": price, "sl": sl, "tp": tp, "lot": lot},
        )
        return trade_id

    async def run_cycle(self, manual: bool = False) -> Dict[str, Any]:
        """Tek seferde yalnızca bir döngü çalışır; çakışan çağrı beklemeden 'busy' döner."""
        if not hasattr(self, "_cycle_lock"):
            self._cycle_lock = asyncio.Lock()
        if self._cycle_lock.locked():
            if manual:
                self.audit_logger.log(
                    "SCAN",
                    "MANUAL_SCAN",
                    "Şimdi Tara atlandı: arka plan döngüsü şu an çalışıyor (busy)",
                    severity="WARN",
                    source="manual",
                    details={"status": "busy"},
                )
            return {"status": "busy", "timestamp": self.clock.now().isoformat()}
        async with self._cycle_lock:
            result = await self._run_cycle_impl()
            self._write_journal(result)
            self._record_pipeline(result)
            self._scan_tracker.record_cycle(
                self.audit_logger,
                (self._cycle_ctx or {}).get("candidates", []),
                result,
                self.clock.now(),
                manual=manual,
            )
            return result

    def _write_journal(self, result: Dict[str, Any]) -> None:
        """Döngü girdilerini ve kararını karar günlüğüne yazar. Hata döngüyü asla durdurmaz."""
        try:
            ctx = self._cycle_ctx or {}
            bars_by_sym = getattr(self.screener, "last_bars", {}) or {}
            bars = {}
            for sym, blist in bars_by_sym.items():
                rows = [{"t": b.timestamp.isoformat(), "o": b.open, "h": b.high, "l": b.low, "c": b.close,
                         "v": b.volume} for b in blist]
                if rows:
                    bars[sym] = self.journal.bars_entry(sym, rows[:-1], rows[-1])
            open_trades = self.db.get_open_trades()
            record = {
                "ts": ctx.get("now", self.clock.now()).isoformat(),
                "candidates": [c.model_dump() for c in ctx.get("candidates", [])],
                "prices": ctx.get("prices", {}),
                "bars": bars,
                "state": {
                    "open": [{"id": t["id"], "symbol": t["symbol"], "direction": t["direction"],
                              "entry": t["entry_price"], "sl": t["stop_loss"], "tp": t["take_profit"]}
                             for t in open_trades],
                    "cooldowns": {k: v.isoformat() for k, v in self.symbol_cooldowns.items()},
                    "zones": len(getattr(self, "traded_zones", {}) or {}),
                    "locked": result.get("status") == "circuit_breaker_active",
                    "enabled": self.enabled,
                    "trade_geometry_config": self.geometry_cfg.model_dump(),
                    "risk_pct": self.risk_pct,
                    "exp_cfg": self.exp_cfg.model_dump() if getattr(self, "exp_cfg", None) else None,
                },
                "result": result,
            }
            self.journal.write(record)
        except Exception as e:
            print(f"Karar günlüğü yazılamadı: {e}")

    def _pipeline_day(self) -> Tuple[datetime, str]:
        boundary = self.circuit_cfg.day_boundary
        start = compute_day_start(self.clock.now(), boundary)
        return start, day_label(start, boundary)

    def _record_pipeline(self, result: Dict[str, Any]) -> None:
        """Günlük huni sayacı; hata döngüyü asla durdurmaz."""
        try:
            _, key = self._pipeline_day()
            self.pipeline_stats.add(result.get("trace") or [], self.clock.now(), key)
        except Exception as e:
            print(f"Zincir sayacı güncellenemedi: {e}")

    def pipeline_snapshot(self) -> Dict[str, Any]:
        """Strateji sayfası için bugünün hunisi ve sembol başına son karar (ilk çağrıda günlükten yüklenir)."""
        from src.backtest.paths import journal_dir
        start, key = self._pipeline_day()
        st = self.pipeline_stats
        if not st.loaded or st.day_key != key:
            st.load_from_journal(start, key, journal_dir())
        return {"day": key, "boundary": self.circuit_cfg.day_boundary, "funnel": st.funnel(), "symbols": st.symbols()}

    def chain_params(self) -> Dict[str, Any]:
        """Zincirin şu an geçerli sayısal kuralları (sayfa yalnızca bunu gösterir; kendi sayısı yoktur)."""
        from src.execution.screener_engine import SCORE_WEIGHTS, SWEEP_WEIGHTS, DIRECTION_MIN_SCORE
        from src.smc import sweep_reversal as sr
        exp = getattr(self, "exp_cfg", None)
        sp = sr.Params(r_min_atr=exp.r_min_atr, r_max_atr=exp.r_max_atr) if exp else sr.Params()
        ng = getattr(self, "news_guard", None)
        news_before = int(ng.blackout_before.total_seconds() // 60) if ng and hasattr(ng, "blackout_before") else 45
        news_after = int(ng.blackout_after.total_seconds() // 60) if ng and hasattr(ng, "blackout_after") else 15
        cal = getattr(self, "calendar_cfg", None)
        roll_mode = cal.rollover_mode if cal else "utc_fixed"
        return {
            "timeframe": "H1",
            "strategy_core": exp.strategy_core if exp else "legacy",
            "entry_mode": exp.entry_mode if exp else "legacy",
            "sl_mode": exp.sl_mode if exp else "fixed",
            "lot_mode": exp.lot_mode if exp else "fixed",
            "r_min_atr": exp.r_min_atr if exp else 1.0,
            "r_max_atr": exp.r_max_atr if exp else 4.5,
            "closed_only": exp.closed_only if exp else False,
            "score_weights": SCORE_WEIGHTS,
            "sweep_weights": dict(SWEEP_WEIGHTS),
            "sweep_params": {
                "swing_k": sp.swing_k,
                "sweep_lookback_bars": sp.sweep_lookback_bars,
                "choch_window_bars": sp.choch_window_bars,
                "max_setup_age_h1": sp.max_setup_age_h1,
                "fvg_min_gap_atr": sp.fvg_min_gap_atr,
                "sl_buffer_atr": sp.sl_buffer_atr,
                "atr_period": sp.atr_period,
                "min_bars": sp.min_bars,
            },
            "shields": {
                "feed_drift_atr": MAX_FEED_DRIFT_ATR,
                "bar_grace_min": int(BAR_GRACE.total_seconds() // 60),
                "news_before_min": news_before,
                "news_after_min": news_after,
                "rollover_mode": roll_mode,
                "rollover_label": market_calendar.ROLLOVER_LABEL.get(roll_mode, roll_mode),
                "calendar_enabled": bool(cal.enabled) if cal else False,
                "block_holidays": bool(cal.block_holidays) if cal else False,
                "block_closed_sessions": bool(cal.block_closed_sessions) if cal else False,
                "block_weekly_open": bool(cal.block_weekly_open) if cal else False,
                "day_boundary": self.circuit_cfg.day_boundary,
            },
            "watchlist": list(self.get_watchlist()),
            "direction_min_score": DIRECTION_MIN_SCORE,
            "min_signal_score": chain.MIN_SIGNAL_SCORE,
            "fixed_sl": {"FX": chain.fixed_sl_distance("EURUSD"), "JPY": chain.fixed_sl_distance("USDJPY"),
                         "XAU": chain.fixed_sl_distance("XAUUSD"), "NAS": chain.fixed_sl_distance("NAS100")},
            "tp_r": self.geometry_cfg.tp_r_multiple,
            "sl_distance_mult": self.geometry_cfg.sl_distance_mult,
            "max_open_positions": chain.MAX_OPEN_POSITIONS,
            "cooldown_min": self.reentry_cooldown_min,
            "risk_pct": self.risk_pct,
            "daily_dd_limit_pct": self.daily_drawdown_limit_pct,
            "signal_ttl_min": self.signal_cfg.default_ttl_min,
            "signal_ttl_by_symbol": dict(self.signal_cfg.ttl_min_by_symbol),
            "autopilot_enabled": self.enabled,
        }

    async def _run_cycle_impl(self) -> Dict[str, Any]:
        """
        Executes one full autopilot cycle:
        1. Scan configured watchlist symbols
        2. Manage open trades: IN_POSITION -> TP1_HIT (tam kapanış) / SL (Always runs!)
        3. If Autopilot enabled (and Circuit Breaker inactive), open new paper trade
        """
        summary = self.get_operations_summary()

        if hasattr(self.screener, "exp_cfg"):
            self.screener.exp_cfg = getattr(self, "exp_cfg", None)
        self.screener.watchlist = self.get_watchlist()
        candidates = await self.screener.scan_all()
        now_dt = self.clock.now()
        self._cycle_ctx = {"now": now_dt, "candidates": list(candidates), "prices": {}}

        # 1. Manage Open Trades (FSM transitions & SL/TP exits) ALWAYS runs!
        closed_trades = self._manage_open_trades()

        # 2. Aktif sinyallerin yaşam döngüsü süpürmesi ALWAYS runs (devre kesiciden bağımsız)
        expired_signals = self._sweep_active_signals(candidates, now_dt)

        locked = summary.daily_circuit_breaker_active
        if self._last_locked_state is None:
            self._last_locked_state = locked
        elif self._last_locked_state != locked:
            self._last_locked_state = locked
            self.audit_logger.log(
                "RISK",
                "CIRCUIT_LOCKED" if locked else "CIRCUIT_CLEARED",
                "Günlük zarar devre kesici kilitlendi — yeni işlem açılışı durduruldu"
                if locked else "Günlük zarar devre kesici kilidi açıldı",
                severity="WARN" if locked else "INFO",
                source="autopilot",
                details={"daily_net_pnl": summary.daily_net_pnl, "limit_usd": summary.daily_loss_limit_usd},
            )
        if locked and not summary.generate_signals_when_locked:
            print("Autopilot new execution suspended: Daily Circuit Breaker is ACTIVE!")
            return {
                "status": "circuit_breaker_active",
                "message": "Günlük zarar limiti aşıldı, yeni işlem kilitlendi. Açık işlemler yönetilmeye devam ediyor.",
                "candidates_scanned": len(candidates),
                "trades_closed": len(closed_trades),
                "signals_expired": len(expired_signals),
                "trace": [chain.trace_row(c, "CIRCUIT_LOCKED" if chain.qualifies(c) else chain.base_code(c))
                          for c in candidates],
                "timestamp": now_dt.isoformat()
            }

        signals_created = []
        trades_opened = []
        trades_blocked = []
        trace: List[Dict[str, Any]] = []

        open_trades = self.db.get_open_trades()
        open_symbols = {t["symbol"] for t in open_trades}
        open_count = len(open_trades)

        for cand in candidates:
            ok = chain.qualifies(cand)
            # 1. Kalkanlar (bekleme, haber, takvim) — eski sıra korunur: puandan önce bakılır
            shield = self.entry_shield_block(cand.ticker, now_dt)
            if shield:
                code, detail = shield
                if ok and code != "COOLDOWN":
                    trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": code,
                                           **({"detail": detail} if detail else {})})
                trace.append(chain.trace_row(cand, code if ok else chain.base_code(cand), detail if ok else None))
                continue
            # 2. Kurulum puanı ve yön
            if not ok:
                trace.append(chain.trace_row(cand, chain.base_code(cand)))
                continue
            direction = cand.setup
            # 3. Bölge başına tek işlem (A7 + E11 örtüşme + opsiyonel fallback anahtarı)
            zkey = self.zone_key(cand, fallback=bool(getattr(self, "exp_cfg", None) and self.exp_cfg.fallback_zone_key))
            if self._is_zone_used(cand, zkey):
                trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": "ZONE_USED"})
                trace.append(chain.trace_row(cand, "ZONE_USED"))
                continue
            # 4. Giriş kapısı (A2): giriş ve SL/TP canlı mid fiyattan; bayat/kaymış OHLC ile sinyal üretilmez
            gate_ok, live_price, gate_reason = self._entry_gate(cand)
            if not gate_ok:
                trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": gate_reason})
                trace.append(chain.trace_row(cand, gate_reason))
                continue
            price = live_price
            # 5. Sinyal
            sign = 1 if direction == "BUY" else -1
            struct_sl = getattr(cand, "structural_sl", None)
            if getattr(self, "exp_cfg", None) and self.exp_cfg.sl_mode == "structural" and struct_sl is not None:
                sl = round(float(struct_sl), 5)
                sl_dist = (price - sl) if direction == "BUY" else (sl - price)
                if sl_dist <= 0 or (
                    cand.atr14 > 0
                    and (sl_dist < self.exp_cfg.r_min_atr * cand.atr14 or sl_dist > self.exp_cfg.r_max_atr * cand.atr14)
                ):
                    trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": "R_BAND"})
                    trace.append(chain.trace_row(cand, "R_BAND"))
                    continue
            elif getattr(self, "exp_cfg", None) and self.exp_cfg.sl_mode == "atr":
                sl_dist = chain.atr_sl_distance(cand.ticker, cand.atr14, self.exp_cfg.sl_atr_mult)
                sl = round(price - sign * sl_dist, 5)
            else:
                sl_dist = chain.fixed_sl_distance(cand.ticker)
                sl = round(price - sign * sl_dist, 5)
            sl = round(price - sign * sl_dist * self.geometry_cfg.sl_distance_mult, 5)
            sl_dist = sign * (price - sl)
            if sl_dist <= 0 or (
                self.exp_cfg.sl_mode == "structural" and cand.atr14 > 0
                and not self.exp_cfg.r_min_atr * cand.atr14 <= sl_dist <= self.exp_cfg.r_max_atr * cand.atr14
            ):
                trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": "R_BAND"})
                trace.append(chain.trace_row(cand, "R_BAND"))
                continue
            tp1 = round(price + sign * sl_dist * self.geometry_cfg.tp_r_multiple, 5)
            tp2 = round(price + sign * sl_dist * max(chain.TP2_R_MULTIPLE, self.geometry_cfg.tp_r_multiple), 5)
            signal_uid = self.uid_fn(cand.ticker)
            expires_at = (
                compute_expires_at(now_dt, cand.ticker, self.signal_cfg).isoformat()
                if self.signal_cfg.enabled else None
            )
            sig_id = self.db.record_signal(
                symbol=cand.ticker, direction=direction, entry_price=price, stop_loss=sl,
                take_profit_1=tp1, take_profit_2=tp2, score=cand.score, reason=cand.reason,
                timeframe=cand.timeframe, ml_prob=round(cand.score / 100.0, 2),
                signal_uid=signal_uid, expires_at=expires_at, zone_key=zkey
            )
            # record_signal geçerli ACTIVE sinyali yeniden döndürebilir: işlem o sinyalin uid'ine bağlanır
            sig_row = self.db.get_signal(sig_id) or {}
            signal_uid = sig_row.get("signal_uid") or signal_uid
            if sig_row.get("created_at") == now_dt.isoformat() or sig_row.get("signal_uid") == signal_uid:
                # Yalnız gerçekten yeni oluşturulan sinyali logla (mükerrer ACTIVE dönüşlerde şişmesin)
                if not any(s.get("signal_uid") == signal_uid for s in signals_created):
                    existing_created = sig_row.get("created_at")
                    if existing_created and existing_created >= now_dt.isoformat():
                        self.audit_logger.log(
                            "SIGNAL",
                            "SIGNAL_CREATED",
                            f"{cand.ticker} {direction} sinyali üretildi (skor {cand.score}/100) @ {price}",
                            symbol=cand.ticker,
                            signal_uid=signal_uid,
                            source="autopilot",
                            details={"direction": direction, "score": cand.score, "entry": price, "sl": sl, "tp1": tp1, "reason": cand.reason},
                        )
            signals_created.append({"signal_uid": signal_uid, "symbol": cand.ticker, "direction": direction})
            # 6. Risk kilitleri — tarama ~20 sn sürer: işlem açmadan hemen önce kilidi taze veriyle yeniden kontrol et
            code = self.risk_lock_block(cand.ticker, open_symbols, open_count, locked)
            if code is None and self._is_locked_now():
                locked = True
                code = "CIRCUIT"
            if code == "CIRCUIT":
                trades_blocked.append({"signal_uid": signal_uid, "symbol": cand.ticker, "reason": "CIRCUIT"})
            elif code is None:
                # 7. Emir
                trade_id = self.open_paper_trade(cand.ticker, direction, price, sl, tp1, signal_uid, sig_id)
                trades_opened.append({"trade_id": trade_id, "signal_uid": signal_uid, "symbol": cand.ticker})
                open_symbols.add(cand.ticker)
                open_count += 1
                if zkey:
                    self._mark_zone_traded(zkey)
                code = "OPENED"
            trace.append(chain.trace_row(cand, code))

        return {
            "status": "circuit_breaker_active" if locked else "success",
            "candidates_scanned": len(candidates),
            "signals_created": len(signals_created),
            "trades_opened": len(trades_opened),
            "trades_blocked": len(trades_blocked),
            "blocked": [{"symbol": b["symbol"], "reason": b.get("reason", ""), **({"detail": b["detail"]} if b.get("detail") else {})}
                        for b in trades_blocked],
            "trades_closed": len(closed_trades),
            "signals_expired": len(expired_signals),
            "trace": trace,
            "timestamp": now_dt.isoformat()
        }

    def evaluate_signal_now(self, sig: Dict[str, Any], now_dt: Optional[datetime] = None,
                            live_price: Optional[float] = None, setup_lost: bool = False):
        """Bir sinyal kaydını canlı fiyatla değerlendirir. live_price verilmezse canlı tick çekilir (önbelleksiz)."""
        now_dt = now_dt or self.clock.now()
        if live_price is None:
            p = self.get_realtime_price(sig["symbol"], fallback_price=None, allow_cache=False)
            live_price = p if p and p > 0 else None
        if sig.get("expires_at"):
            expires_at = datetime.fromisoformat(sig["expires_at"])
        else:
            created = datetime.fromisoformat(sig["created_at"])
            expires_at = compute_expires_at(created, sig["symbol"], self.signal_cfg)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        verdict = evaluate_signal(
            direction=sig["direction"], entry=sig["entry_price"], sl=sig["stop_loss"],
            tp1=sig["take_profit_1"], expires_at=expires_at, now=now_dt,
            live_price=live_price, cfg=self.signal_cfg, setup_lost=setup_lost,
        )
        return verdict, live_price

    def _sweep_active_signals(self, candidates: List[ScreenerCandidate], now_dt: datetime) -> List[Dict[str, Any]]:
        """Aktif sinyalleri süre, canlı fiyat kayması, SL/TP teması ve kurulum kaybına göre düşürür."""
        cfg = self.signal_cfg
        if not cfg.enabled:
            return []
        by_ticker = {c.ticker.upper(): c for c in candidates}
        expired: List[Dict[str, Any]] = []

        for sig in self.db.get_signals(status="ACTIVE", limit=500):
            sym = sig["symbol"].upper()

            setup_lost = False
            if cfg.invalidate_on_setup_loss:
                cand = by_ticker.get(sym)
                if cand is not None and cand.price > 0:  # veri yoksa (price=0) karar verme
                    holds = cand.setup == sig["direction"] and cand.score >= cfg.setup_loss_min_score
                    if holds:
                        if sig.get("setup_miss_count"):
                            self.db.reset_setup_miss(sig["id"])
                    else:
                        misses = self.db.bump_setup_miss(sig["id"])
                        setup_lost = misses >= cfg.setup_loss_grace_scans

            verdict, _ = self.evaluate_signal_now(sig, now_dt=now_dt, setup_lost=setup_lost)
            if not verdict.valid:
                self.db.expire_signal(sig["id"], verdict.reason)
                expired.append({"id": sig["id"], "symbol": sym, "reason": verdict.reason})
                self.audit_logger.log(
                    "SIGNAL",
                    "SIGNAL_EXPIRED",
                    f"{sym} sinyali düştü ({verdict.reason})",
                    severity="WARN",
                    symbol=sym,
                    signal_uid=sig.get("signal_uid"),
                    source="autopilot",
                    details={"signal_id": sig["id"], "reason": verdict.reason, "drift_r": verdict.drift_r},
                )
        return expired

    def _try_close_trade_at_price(self, t: Dict[str, Any], curr_price: float) -> Optional[Dict[str, Any]]:
        if not curr_price or curr_price <= 0:
            return None
        sym = t["symbol"]
        entry = t["entry_price"]
        direction = t["direction"]
        sl = t["stop_loss"]
        tp = t["take_profit"]
        lot = t["lot_size"]
        fsm = t.get("fsm_state") or "IN_POSITION"

        decision = evaluate_exit(direction, sl, tp, curr_price, fsm)
        if decision is None:
            return None
        reason, exit_price = decision

        pnl, _, _, _, _, _ = calculate_trade_metrics(sym, direction, entry, exit_price, sl, tp, lot)
        if self.db.close_trade(t["id"], exit_price=exit_price, pnl=round(pnl, 2), exit_reason=reason):
            closed_pnl = round(pnl, 2)
            self.set_symbol_cooldown(sym)
            self.audit_logger.log(
                "TRADE",
                "TRADE_CLOSED",
                f"{sym} #{t['id']} kapandı ({reason}) @ {exit_price} · PnL: {closed_pnl:+.2f} $",
                severity="WARN" if closed_pnl < 0 else "INFO",
                symbol=sym,
                signal_uid=t.get("signal_uid"),
                trade_id=t["id"],
                source="position_mgr",
                details={"reason": reason, "exit_price": exit_price, "pnl": closed_pnl},
            )
            return {"id": t["id"], "symbol": sym, "reason": reason, "pnl": closed_pnl}
        return None

    def manage_symbol_on_tick(self, symbol: str, price: float) -> List[Dict[str, Any]]:
        """Tick geldiği milisaniyede yalnızca ilgili sembolün açık işlemlerini TP/SL için denetler."""
        if not price or price <= 0:
            return []
        open_trades = self.db.get_open_trades()
        if not open_trades:
            return []
        sym_u = symbol.strip().upper()
        tick_norm = SYMBOL_ALIAS_MAP.get(sym_u, sym_u)
        matching = [
            t for t in open_trades
            if SYMBOL_ALIAS_MAP.get(t["symbol"].strip().upper(), t["symbol"].strip().upper()) == tick_norm
        ]
        if not matching:
            return []
        closed: List[Dict[str, Any]] = []
        with self._exit_lock:
            for t in matching:
                res = self._try_close_trade_at_price(t, float(price))
                if res is not None:
                    closed.append(res)
        return closed

    def _manage_open_trades(self) -> List[Dict[str, Any]]:
        """SL / TP1 yönetimi: TP1'de tam kapanış (TP1_HIT), SL'de SL_HIT/BE_EXIT.

        Devre kesiciden bağımsız çalışır (invariant #2). Fiyat: taze WS tick (get_realtime_price).
        """
        open_trades = self.db.get_open_trades()
        if not open_trades:
            return []
        closed = []
        with self._exit_lock:
            for t in open_trades:
                sym = t["symbol"]
                entry = t["entry_price"]
                curr_price = self.get_realtime_price(sym, fallback_price=entry, allow_cache=False)
                res = self._try_close_trade_at_price(t, curr_price)
                if res is not None:
                    closed.append(res)
        return closed

    def manage_positions(self) -> List[Dict[str, Any]]:
        """Public sarmalayıcı: 2 sn'lik tick döngüsünden çağrılır."""
        return self._manage_open_trades()
