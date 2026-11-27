from fastapi import APIRouter, Query, Body
from typing import Dict, Any, Optional
from datetime import datetime
from src.common.config import load_app_config, assert_not_live_db_under_pytest
from src.common.types import TimeFrame
from src.storage.db_manager import DatabaseManager
from src.ingestion.live_feed import LiveMarketEngine
from src.common.settings_schema import (
    AppSettings,
    SignalLifecycleConfig,
    CircuitBreakerConfig,
    MarketCalendarGuardConfig,
    TestConnectionRequest,
    TestConnectionResponse
)
from src.execution.signal_lifecycle import (
    REASON_LABELS_TR,
    ttl_minutes,
    build_knowledge_section as build_signal_lifecycle_knowledge,
)
from src.common.settings_manager import SettingsManager
from src.common.market_calendar import build_knowledge_section as build_market_calendar_knowledge
from src.ml.news_service import NewsService
from src.execution.backtest_engine import BacktestEngine, BacktestConfig, BacktestReport
from src.execution.screener_engine import ScreenerEngine, ScreenerCandidate
from src.execution.autopilot_engine import AutopilotEngine, AutopilotState, PaperPosition


router = APIRouter(prefix="/api/v1")
config = load_app_config()
assert_not_live_db_under_pytest(config.storage.sqlite_path)
db = DatabaseManager(
    sqlite_path=config.storage.sqlite_path,
    duckdb_path=config.storage.duckdb_path
)

# Tek haber kaynağı (A5): kokpit ve otopilot aynı takvim + bekçiyi kullanır
news_service = NewsService()
_shields = SettingsManager.load_settings().shields   # Ayarlar → haber karartma dakikaları (tek bekçi)
news_service.apply_blackout_minutes(_shields.news_blackout_before_min, _shields.news_blackout_after_min)
live_engine = LiveMarketEngine(primary_symbol="EURUSD", benchmark_symbol="DXY", news_service=news_service)
screener_engine = ScreenerEngine()
autopilot_engine = AutopilotEngine(db=db, screener=screener_engine, news_service=news_service)
autopilot_engine.live_engine = live_engine
is_bot_paused = False


@router.get("/health")
def get_health():
    return {
        "status": "ok",
        "app": "Sinyalci_Mumcu",
        "env": config.env,
        "is_paused": is_bot_paused,
        "current_symbol": live_engine.primary_symbol,
        "last_market_update": live_engine.last_update_time.isoformat() if live_engine.last_update_time else None
    }


@router.get("/strategy")
def get_strategy():
    from src.common.market_calendar import ROLLOVER_LABEL
    shields = SettingsManager.load_settings().shields
    cal = autopilot_engine.calendar_cfg
    return {
        "app": config.app_name,
        "risk": config.risk.model_dump(),
        # canlı kaynaklardan (tek gerçek): Ayarlar → haber dakikaları, KV → piyasa takvimi kalkanı
        "guards": {**shields.model_dump(), "rollover": ROLLOVER_LABEL[cal.rollover_mode],
                   "market_calendar": cal.model_dump()},
        "instruments": {
            sym: inst.model_dump()
            for sym, inst in config.instruments.items()
        }
    }


@router.get("/positions")
def get_positions():
    live_positions = autopilot_engine.get_live_positions()
    return {
        "count": len(live_positions),
        "positions": [p.model_dump() for p in live_positions]
    }


@router.post("/positions/{trade_id}/close")
def close_single_position(trade_id: int):
    """Manually closes a single paper position at current market price."""
    res = autopilot_engine.close_single_position(trade_id)
    return res


# ==========================================
# 0. İŞLEMLER MASASI, SCREENER & AUTOPILOT
# ==========================================

@router.get("/screener/radar")
async def get_screener_radar(scan_now: bool = Query(False)):
    """Returns live radar screener for configured watchlist."""
    if scan_now or not screener_engine.cached_radar:
        candidates = await screener_engine.scan_all()
    else:
        candidates = screener_engine.get_cached_radar()
    return {
        "count": len(candidates),
        "candidates": [c.model_dump() for c in candidates],
        "last_scan": screener_engine.last_scan_time.isoformat() if screener_engine.last_scan_time else None
    }


@router.get("/operations/summary")
def get_operations_summary():
    """Returns paper trading account summary, PnL, Win-Rate and autopilot status."""
    return autopilot_engine.get_operations_summary().model_dump()


@router.post("/operations/wallet/reset")
def reset_wallet(req: Dict[str, float] = Body(...)):
    """Resets paper wallet balance to specified amount and closes open trades."""
    balance = req.get("initial_balance", 50000.0)
    autopilot_engine.reset_wallet(balance)
    return {"status": "ok", "balance": balance, "message": "Sanal kasa ve açık işlemler sıfırlandı."}


@router.post("/operations/wallet/config")
def update_wallet_config(req: Dict[str, float] = Body(...)):
    """Updates risk percentage, daily drawdown circuit breaker, and reentry cooldown."""
    if "risk_pct" in req:
        autopilot_engine.risk_pct = float(req["risk_pct"])
        db.set_kv("paper_risk_pct", str(autopilot_engine.risk_pct))
    if "daily_drawdown_limit_pct" in req:
        autopilot_engine.daily_drawdown_limit_pct = float(req["daily_drawdown_limit_pct"])
        db.set_kv("daily_drawdown_limit_pct", str(autopilot_engine.daily_drawdown_limit_pct))
    if "reentry_cooldown_min" in req:
        autopilot_engine.reentry_cooldown_min = max(0.1, float(req["reentry_cooldown_min"]))
        db.set_kv("reentry_cooldown_min", str(autopilot_engine.reentry_cooldown_min))
    return {
        "status": "ok",
        "risk_pct": autopilot_engine.risk_pct,
        "daily_drawdown_limit_pct": autopilot_engine.daily_drawdown_limit_pct,
        "reentry_cooldown_min": autopilot_engine.reentry_cooldown_min
    }


@router.get("/operations/circuit-breaker")
def get_circuit_breaker():
    """Devre kesici ayarları ve canlı günlük durum."""
    s = autopilot_engine.get_operations_summary()
    return {
        "config": autopilot_engine.circuit_cfg.model_dump(),
        "state": {
            "daily_loss_usd": s.daily_loss_usd,
            "daily_profit_usd": s.daily_profit_usd,
            "daily_net_pnl": s.daily_net_pnl,
            "daily_loss_limit_usd": s.daily_loss_limit_usd,
            "daily_drawdown_limit_pct": s.daily_drawdown_limit_pct,
            "day_start": s.day_start,
            "limit_exceeded": s.circuit_limit_exceeded,
            "locked": s.daily_circuit_breaker_active,
            "override_active": s.circuit_override_active,
        },
    }


@router.get("/daily-stats")
def get_daily_stats(day_from: Optional[str] = Query(None, alias="from"), day_to: Optional[str] = Query(None, alias="to")):
    """Kalıcı günlük kâr/zarar arşivi (YYYY-MM-DD aralığı, iki uç dahil)."""
    return {"days": autopilot_engine.db.get_daily_rows(day_from, day_to)}


@router.get("/daily-stats/today")
def get_daily_stats_today():
    """Bugünün canlı günlük satırı (çağrıda güncellenir)."""
    return autopilot_engine.update_daily_ledger()


@router.get("/operations/market-calendar")
def get_market_calendar(start: Optional[str] = None, days: int = 14):
    """Piyasa takvimi kalkanı ayarları, yaklaşan tatiller ve izleme listesindeki sembollerin şu anki takvim durumu."""
    from datetime import date as _date, timezone as _tz
    from src.common import market_calendar as mc
    cfg = autopilot_engine.calendar_cfg
    now = datetime.now(_tz.utc)
    extra = news_service.holidays() if cfg.use_ff_holidays else None
    symbols = autopilot_engine.get_watchlist()
    d0 = _date.fromisoformat(start) if start else now.date()
    now_state = {}
    for s in symbols:
        b = mc.evaluate(s, now, cfg.model_copy(update={"enabled": True}), extra=extra)
        now_state[s] = {"code": b.code, "detail": b.detail} if b else None
    return {"config": cfg.model_dump(), "upcoming": mc.upcoming(symbols, d0, max(1, min(days, 60)), extra=extra),
            "now": now_state, "active": cfg.enabled}


@router.put("/operations/market-calendar")
def update_market_calendar(body: Dict[str, Any] = Body(...)):
    """Gönderilen alanları mevcut ayarla birleştirir (eksik alanlar varsayılana dönmez), kaydeder ve motora uygular."""
    from fastapi import HTTPException
    from pydantic import ValidationError
    try:
        cfg = MarketCalendarGuardConfig.model_validate({**autopilot_engine.calendar_cfg.model_dump(), **body})
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    saved = autopilot_engine.save_market_calendar_config(cfg)
    return {"status": "ok", "message": "Piyasa takvimi kalkanı kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}


@router.put("/operations/circuit-breaker")
def update_circuit_breaker(cfg: CircuitBreakerConfig):
    """Kaydeder (DB KV) ve çalışan otopilot motoruna anında uygular."""
    saved = autopilot_engine.save_circuit_breaker_config(cfg)
    return {"status": "ok", "message": "Devre kesici ayarları kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}


@router.post("/operations/circuit-breaker/override-today")
def override_circuit_breaker_today(req: Dict[str, bool] = Body(default={"active": True})):
    """Bugünkü kilidi elle açar (active=true) veya geri alır (active=false). Ertesi gün kendiliğinden biter."""
    saved = autopilot_engine.override_circuit_breaker_today(bool(req.get("active", True)))
    return {"status": "ok", "config": saved.model_dump()}


@router.post("/autopilot/toggle")
def toggle_autopilot(req: Dict[str, bool] = Body(...)):
    """Enables or disables automatic paper trading mode."""
    enabled = req.get("enabled", True)
    res = autopilot_engine.toggle_autopilot(enabled)
    return {"status": "ok", "enabled": res}


@router.post("/autopilot/scan-now")
async def trigger_autopilot_scan():
    """Triggers an immediate screener and autopilot cycle."""
    result = await autopilot_engine.run_cycle()
    return result


@router.get("/signals")
def get_signals(status: Optional[str] = Query(None)):
    """
    Returns signals list (ACTIVE, EXECUTED, CANCELLED, EXPIRED; CLOSED = ACTIVE dışındaki hepsi).
    ACTIVE sinyaller canlı fiyatla değerlendirilir: remaining_sec, drift_r, live_price, valid.
    """
    if status and status.upper() == "CLOSED":
        sigs = [s for s in db.get_signals(limit=200) if s["status"] != "ACTIVE"][:100]
    else:
        sigs = db.get_signals(status=status, limit=100)

    cfg = autopilot_engine.signal_cfg
    price_cache: Dict[str, Optional[float]] = {}
    for s in sigs:
        reason = s.get("invalidation_reason")
        s["invalidation_label"] = REASON_LABELS_TR.get(reason) if reason else None
        s["ttl_min"] = ttl_minutes(s["symbol"], cfg)
        if s["status"] == "ACTIVE" and cfg.enabled:
            sym = s["symbol"].upper()
            if sym not in price_cache:
                p = autopilot_engine.get_realtime_price(sym, fallback_price=None, allow_cache=False)
                price_cache[sym] = p if p and p > 0 else None
            verdict, live = autopilot_engine.evaluate_signal_now(s, live_price=price_cache[sym])
            s["valid"] = verdict.valid
            s["remaining_sec"] = verdict.remaining_sec
            s["drift_r"] = verdict.drift_r
            s["live_price"] = live
            s["pending_reason"] = verdict.reason
            s["pending_label"] = REASON_LABELS_TR.get(verdict.reason) if verdict.reason else None
    return {
        "count": len(sigs),
        "signals": sigs
    }


@router.get("/signals/lifecycle")
def get_signal_lifecycle_overview():
    """Sinyal yaşam döngüsü: güncel ayarlar, son 7 günün düşme nedenleri ve sembol bazlı etkin ömürler."""
    cfg = autopilot_engine.signal_cfg
    symbols = list(dict.fromkeys([s.upper() for s in autopilot_engine.get_watchlist()] + list(cfg.ttl_min_by_symbol.keys())))
    per_symbol = []
    for sym in symbols:
        ttl = ttl_minutes(sym, cfg)
        per_symbol.append({
            "symbol": sym,
            "ttl_min": ttl,
            "is_override": sym in cfg.ttl_min_by_symbol,
            "effective_max_min": min(ttl, 120) if cfg.cap_at_next_h1_close else ttl,
        })
    return {
        "config": cfg.model_dump(),
        "stats_7d": db.get_signal_lifecycle_stats(days=7),
        "reason_labels": REASON_LABELS_TR,
        "per_symbol": per_symbol,
    }


@router.get("/signals/lifecycle/config")
def get_signal_lifecycle_config():
    return autopilot_engine.signal_cfg.model_dump()


@router.put("/signals/lifecycle/config")
def update_signal_lifecycle_config(cfg: SignalLifecycleConfig):
    """Kaydeder (DB KV) ve çalışan otopilot motoruna anında uygular."""
    saved = autopilot_engine.save_signal_lifecycle_config(cfg)
    return {"status": "ok", "message": "Sinyal yaşam döngüsü ayarları kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}


@router.post("/signals/{signal_id}/execute")
def execute_signal(signal_id: int, force: bool = Query(False)):
    """
    Sinyali canlı fiyattan kağıt işleme dönüştürür.
    - Sinyal ACTIVE değilse reddedilir.
    - Canlı fiyat yoksa reddedilir (bayat fiyatla dolum yazılmaz).
    - Geçersizse: 'reject' politikasında sinyal EXPIRED olur; 'warn' politikasında onay istenir (force=true).
    SL/TP sinyaldeki mutlak (yapısal) seviyelerde korunur.
    """
    target = db.get_signal(signal_id)
    if not target:
        return {"status": "error", "code": "SIGNAL_NOT_FOUND", "message": f"Signal {signal_id} not found"}
    if target["status"] != "ACTIVE":
        return {"status": "error", "code": "SIGNAL_NOT_ACTIVE",
                "message": f"Sinyal {target['status']} durumunda, işleme dönüştürülemez."}

    live = autopilot_engine.get_realtime_price(target["symbol"], fallback_price=None, allow_cache=False)
    if not live or live <= 0:
        return {"status": "error", "code": "NO_LIVE_PRICE",
                "message": "Canlı fiyat alınamadı; bayat fiyatla işlem açılmaz."}

    cfg = autopilot_engine.signal_cfg
    if cfg.enabled:
        verdict, _ = autopilot_engine.evaluate_signal_now(target, live_price=live)
        if not verdict.valid:
            label = REASON_LABELS_TR.get(verdict.reason, verdict.reason)
            if cfg.manual_execute_policy == "warn" and not force:
                return {"status": "confirm_required", "reason": verdict.reason, "label": label,
                        "drift_r": verdict.drift_r, "live_price": live}
            if cfg.manual_execute_policy == "reject":
                db.expire_signal(signal_id, verdict.reason)
                return {"status": "error", "code": "SIGNAL_INVALID", "reason": verdict.reason,
                        "label": label, "drift_r": verdict.drift_r, "live_price": live}

    lot = 0.50 if "XAU" in target["symbol"] else 1.0
    sig_uid = target.get("signal_uid") or f"#SIG-{target['symbol'][:3]}-EXEC"
    trade_id = db.record_trade(
        symbol=target["symbol"],
        direction=target["direction"],
        entry_price=live,
        stop_loss=target["stop_loss"],
        take_profit=target["take_profit_1"],
        lot_size=lot,
        fsm_state="IN_POSITION",
        signal_uid=sig_uid
    )
    db.update_signal_status(signal_id, "EXECUTED")
    return {"status": "ok", "trade_id": trade_id, "signal_id": signal_id, "signal_uid": sig_uid,
            "entry_price": live}


@router.post("/signals/{signal_id}/dismiss")
def dismiss_signal(signal_id: int):
    """Dismisses / cancels an active signal."""
    db.update_signal_status(signal_id, "CANCELLED")
    return {"status": "ok", "signal_id": signal_id, "action": "CANCELLED"}


@router.get("/strategy/watchlist")
def get_strategy_watchlist():
    """Returns the list of tracked symbols."""
    symbols = autopilot_engine.get_watchlist()
    return {"symbols": symbols, "available": ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100", "USDCHF", "AUDUSD"]}


@router.post("/strategy/watchlist")
def set_strategy_watchlist(req: Dict[str, Any] = Body(...)):
    """Updates the active watchlist symbols."""
    symbols = req.get("symbols", [])
    updated = autopilot_engine.set_watchlist(symbols)
    return {"status": "ok", "symbols": updated}


@router.post("/strategy/watchlist/add")
def add_symbol_to_watchlist(req: Dict[str, str] = Body(...)):
    """Adds a new single symbol to watchlist."""
    symbol = req.get("symbol", "").strip().upper()
    if not symbol:
        return {"status": "error", "message": "Symbol cannot be empty"}
    updated = autopilot_engine.add_to_watchlist(symbol)
    return {"status": "ok", "symbols": updated, "added": symbol}


@router.post("/strategy/watchlist/remove")
def remove_symbol_from_watchlist(req: Dict[str, str] = Body(...)):
    """Removes a symbol from watchlist."""
    symbol = req.get("symbol", "").strip().upper()
    updated = autopilot_engine.remove_from_watchlist(symbol)
    return {"status": "ok", "symbols": updated, "removed": symbol}


@router.get("/market/state")
async def get_market_state(symbol: Optional[str] = Query(None), timeframe: str = Query("H1")):
    try:
        tf = TimeFrame(timeframe.upper())
    except ValueError:
        tf = TimeFrame.H1

    if symbol and symbol.upper().strip() != live_engine.primary_symbol:
        sym = symbol.upper().strip()
        live_engine.primary_symbol = sym
        live_engine.fast_current_price = None
        live_engine.cached_bars.clear()
        live_engine.benchmark_symbol = "DXY"
        await live_engine.update_all_timeframes()

    return live_engine.get_market_state(tf)


@router.post("/market/symbol")
async def change_symbol(symbol: str = Query("EURUSD")):
    sym = symbol.upper().strip()
    benchmark = "DXY"  # DXY is standard inverse benchmark with 100% live Biquote data
    live_engine.primary_symbol = sym
    live_engine.fast_current_price = None
    live_engine.cached_bars.clear()
    live_engine.benchmark_symbol = benchmark
    await live_engine.update_all_timeframes()
    return {"status": "ok", "symbol": sym, "benchmark": benchmark}


@router.post("/control/pause")
def pause_bot():
    global is_bot_paused
    is_bot_paused = True
    return {"status": "ok", "is_paused": True, "message": "Bot execution paused"}


@router.post("/control/resume")
def resume_bot():
    global is_bot_paused
    is_bot_paused = False
    return {"status": "ok", "is_paused": False, "message": "Bot execution resumed"}


@router.post("/control/panic_close")
def panic_close():
    # In live mode this calls MT5 close all
    result = autopilot_engine.close_all("PANIC_CLOSE")
    return {
        "status": "ok",
        "action": "PANIC_CLOSE_TRIGGERED",
        "closed_count": result["closed"],
        "noprice_count": result["noprice"]
    }


# ==========================================
# 1. AYARLAR & ENTEGRASYONLAR (Settings)
# ==========================================

@router.get("/settings")
def get_settings():
    """Returns application settings with masked secrets."""
    settings = SettingsManager.load_settings()
    return settings.mask_secrets()


@router.put("/settings")
def update_settings(payload: AppSettings):
    """Saves settings and applies zero-downtime hot-reload."""
    saved = SettingsManager.save_settings(payload)
    news_service.apply_blackout_minutes(saved.shields.news_blackout_before_min, saved.shields.news_blackout_after_min)
    return {
        "status": "ok",
        "message": "Ayarlar başarıyla kaydedildi ve canlı sisteme uygulandı.",
        "settings": saved.mask_secrets()
    }


@router.post("/settings/test", response_model=TestConnectionResponse)
def test_setting_connection(req: TestConnectionRequest):
    """Tests connection to target service (biquote, llm, telegram, broker, etc.)."""
    return SettingsManager.test_connection(req)


# ==========================================
# 2. STRATEJİ & ADIM ADIM İŞ AKIŞI
# ==========================================

@router.get("/strategy/steps")
def get_strategy_steps():
    """Returns the 11-step AI Swing Trading FSM lifecycle pipeline with explanations."""
    return {
        "strategy_name": "Sinyalci Mumcu 12-72h Swing Algo",
        "total_steps": 11,
        "steps": [
            {
                "step": 1,
                "state": "SCAN_BIAS",
                "title": "HTF Trend & Likidite Taraması",
                "timeframe": "H4 / D1",
                "trigger": "Haftalık / Günlük açılış ve seans başlangıcı",
                "logic": "H4 fraktal swing high/low yapısı, 20-SMA ve kurumsal Order Flow yönü belirlenir.",
                "action": "Bullish veya Bearish piyasa eğilimi (Bias) mühürlenir."
            },
            {
                "step": 2,
                "state": "POI_MAPPING",
                "title": "Kurumsal Seviye Haritalama",
                "timeframe": "H1",
                "trigger": "Trend yönünde taze kurumsal ayak izi",
                "logic": "Unmitigated Extreme Order Block (OB) ve Fair Value Gap (FVG %50 CE) havuzu taranır.",
                "action": "İşlem arayışına girilecek hedef fiyat kutuları hafızaya alınır."
            },
            {
                "step": 3,
                "state": "WAIT_POI_TAP",
                "title": "Fiyatın Alana Girişini Bekleme",
                "timeframe": "H1 / M15",
                "trigger": "Anlık fiyatın POI sınırlarına girmesi",
                "logic": "Fiyatın haritalanan OB veya FVG kutusuna ilk temasında fitil veya gövde derinliği izlenir.",
                "action": "Alarm çalar, alt zaman dilimi mikro yapı tetikleyicisi dinlemeye alınır."
            },
            {
                "step": 4,
                "state": "LTF_CONFIRMATION",
                "title": "Delivery Durum Değişimi (CISD)",
                "timeframe": "M15 / M5",
                "trigger": "POI içinde karşıt mum kırılımı",
                "logic": "Change in State of Delivery (CISD) teyidi. Gövdeli hacimli kırılma ve fitil tepkisi aranır.",
                "action": "Giriş fiyatı ve koruyucu Stop Loss seviyesi matematiksel olarak sabitlenir."
            },
            {
                "step": 5,
                "state": "AI_VALIDATION",
                "title": "Yapay Zeka & Rejim Süzgeci",
                "timeframe": "Sistem Katmanı",
                "trigger": "CISD oluştuktan hemen sonra",
                "logic": "Gaussian HMM ile rejim != SHOCK teyidi. CatBoost ile 12 Confluence skoru hesaplanır (>=8/12).",
                "action": "Pazar şartları güvenliyse emir iletim aşamasına geçilir, aksi halde kurulum iptal edilir."
            },
            {
                "step": 6,
                "state": "ORDER_DISPATCH",
                "title": "Dinamik Risk & Lot Hesaplama",
                "timeframe": "İnfaz Katmanı",
                "trigger": "AI onayının verilmesi",
                "logic": "Kasa * Risk (%1.0) / Stop Mesafesi formülüyle dinamik lot belirlenir. DXY korelasyon tavanı kontrol edilir.",
                "action": "Broker terminaline (MT5 / cTrader) limit veya piyasa emri iletilir."
            },
            {
                "step": 7,
                "state": "PENDING_ACTIVE",
                "title": "Emir İnfaz & Kayma Kalkanı",
                "timeframe": "İnfaz Katmanı",
                "trigger": "Emrin broker havuzuna düşmesi",
                "logic": "Spread tavanı ve kabul edilebilir kayma (maks. 1.5 pip) kontrol edilir.",
                "action": "Emir gerçekleşir veya süre aşımında iptal edilir."
            },
            {
                "step": 8,
                "state": "IN_POSITION",
                "title": "Canlı Pozisyon Yönetimi",
                "timeframe": "12-72 Saat",
                "trigger": "Pozisyonun açılması",
                "logic": "Haber Karartması (News Guard) ve Gece Rollover saatleri anlık izlenir.",
                "action": "Fiyatın TP1 (1:2.0R) seviyesine doğru hareketi takip edilir."
            },
            {
                "step": 9,
                "state": "RISK_FREE_SCALE",
                "title": "1:2R Kısmi Kâr & Riski Sıfırlama",
                "timeframe": "Canlı Fiyat",
                "trigger": "Fiyatın 1:2.0R seviyesine dokunması",
                "logic": "Pozisyonun %50'si nakde çevrilir (+1.0R net kâr kasaya eklenir). Stop Loss seviyesi Breakeven+1 pip'e taşınır.",
                "action": "İşlem artık matematiksel olarak 'Kaybetmesi İmkansız' (Risk-Free) hale getirilir."
            },
            {
                "step": 10,
                "state": "RUNNER_TRAIL",
                "title": "Kalan Pozisyonla Trend Sürüşü",
                "timeframe": "H4 / H1",
                "trigger": "TP1 sonrası trend devamı",
                "logic": "Kalan %50 lot ile Extreme Likidite havuzuna (TP2: 1:4.0R) kadar iz süren stop (Trailing SL) işletilir.",
                "action": "Maksimum R getirisi hedeflenir."
            },
            {
                "step": 11,
                "state": "POST_TRADE",
                "title": "İşlem Kaydı & Telemetri Analizi",
                "timeframe": "Veritabanı",
                "trigger": "Pozisyonun tamamen kapanması",
                "logic": "İşlem çıkış fiyatı, gerçekleşen R, tutulma süresi ve PnL SQLite veritabanına ve DuckDB'ye işlenir.",
                "action": "FSM hafızası sıfırlanır ve SCAN_BIAS durumuna dönülerek yeni fırsat taranır."
            }
        ]
    }


# ==========================================
# 3. İNTERAKTİF BACKTEST MOTORU
# ==========================================

@router.post("/backtest/run", response_model=BacktestReport)
def run_backtest(req: BacktestConfig = Body(...)):
    """Runs high-speed walk-forward SMC backtest on historical/cached bars."""
    engine = BacktestEngine(config=req)
    # Use cached H1 bars if available, otherwise synthesize rich scenario bars
    bars = live_engine.cached_bars.get(TimeFrame.H1, [])
    if len(bars) < 30:
        # Generate representative walk-forward data
        from datetime import timezone, timedelta
        bars = []
        base_time = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
        base_p = 1.0850 if "EUR" in req.symbol else (2650.0 if "XAU" in req.symbol else 1.2900)
        pip_unit = 0.0001 if not "XAU" in req.symbol else 0.1
        
        for i in range(150):
            cycle = (i % 12) - 6
            drift = i * (pip_unit * 2)
            p = base_p + drift + (cycle * pip_unit * 4)
            bars.append(from_synthetic_bar(req.symbol, base_time + timedelta(hours=i), p, pip_unit))

    report = engine.run(bars)
    return report


def from_synthetic_bar(symbol: str, ts: datetime, p: float, pip: float):
    from src.common.types import OHLCVBar, TimeFrame
    return OHLCVBar(
        symbol=symbol,
        timeframe=TimeFrame.H1,
        timestamp=ts,
        open=round(p, 5),
        high=round(p + pip * 8, 5),
        low=round(p - pip * 4, 5),
        close=round(p + pip * 5, 5),
        volume=1000.0
    )


# ==========================================
# 4. SMC VE SİNYALCİ AKADEMİSİ (Knowledge)
# ==========================================

@router.get("/knowledge")
def get_knowledge_base():
    """Returns educational encyclopedia explaining all tools, indicators, SMC concepts and risk rules."""
    return {
        "title": "Sinyalci Mumcu SMC & Quant Algo Bilgi Bankası",
        "sections": [
            {
                "id": "smc_core",
                "category": "Akıllı Para Konseptleri (Smart Money Concepts)",
                "items": [
                    {
                        "term": "Order Block (OB)",
                        "definition": "Kurumsal finansal aktörlerin (Merkez Bankaları, Piyasa Yapıcılar) yüksek hacimli emir yığdığı ve fiyatta güçlü bir kopuş (Displacement) başlatan son karşıt renkteki mumdur.",
                        "rule": "Extreme OB (salınımın en dip/tepe noktası) her zaman en yüksek kazanma olasılığına sahiptir. Gövdesinin %50 seviyesi 'Mean Threshold (MT)' olarak adlandırılır."
                    },
                    {
                        "term": "Fair Value Gap (FVG)",
                        "definition": "3 mumluk bir dizilimde, 1. mumun fitil ucu ile 3. mumun fitil ucu arasında fiyatın tek yönlü ve dengesiz hareket etmesi sonucu oluşan fiyat boşluğudur.",
                        "rule": "Fiyat bu dengesizliği gidermek için geri döner (Imbalance fill). Boşluğun tam orta noktası %50 Consequent Encroachment (CE) kurumsal mıknatıs seviyesidir."
                    },
                    {
                        "term": "Liquidity Sweep (BSL / SSL)",
                        "definition": "Buy-Side Liquidity (eski tepelerdeki alıcı stopları) ve Sell-Side Liquidity (eski diplerdeki satıcı stopları).",
                        "rule": "Büyük oyuncular pozisyon açabilmek için perakende yatırımcıların stop emirlerini süpürür. Fiyat eski tepeyi fitille kırıp altına kapanırsa likidite süpürülmüş demektir."
                    },
                    {
                        "term": "CISD (Change in State of Delivery)",
                        "definition": "Fiyat bir POI'ye dokunduktan sonra, son karşıt mum serisinin gövdeyle yukarı veya aşağı kırılmasıyla kurumsal teslimat yönünün anlık değişmesidir.",
                        "rule": "Klasik trend kırılımlarından (CHoCH) çok daha erken ve düşük riskli giriş imkanı sağlar."
                    },
                    {
                        "term": "SMT Divergence (Smart Money Tool)",
                        "definition": "Normalde birbiriyle ters veya doğru korele olan iki enstrümanın (örneğin EURUSD ve DXY) tepelerde veya diplerde uyumsuzluk göstermesidir.",
                        "rule": "DXY yeni bir tepe yaparken EURUSD yeni bir dip yapamıyorsa, EURUSD'de kurumsal gizli alım vardır. Bu sinyal kurulumun başarı olasılığını katlar."
                    }
                ]
            },
            {
                "id": "ai_quant",
                "category": "Yapay Zeka & Matematiksel Filtreler",
                "items": [
                    {
                        "term": "Hidden Markov Model (HMM)",
                        "definition": "Piyasanın gözlemlenemeyen 3 temel rejimini (Trend, Yatay Konsolidasyon ve Volatilite Şoku) olasılıksal geçiş matrisleriyle sınıflandırır.",
                        "rule": "Piyasa 'SHOCK' (haber/kaos) rejimindeyken bot yeni emir girişini durdurur."
                    },
                    {
                        "term": "12 Puanlık Confluence Skorlayıcı (CatBoost)",
                        "definition": "Trend, Likidite, Hacimli Mum (Displacement), FVG, SMT ve Killzone faktörlerini 0-12 arasında puanlar.",
                        "rule": "Skor >= 8 ve kazanma ihtimali >= %68 olmayan hiçbir işleme broker emri gönderilmez."
                    }
                ]
            },
            {
                "id": "risk_discipline",
                "category": "Sermaye Yönetimi & Matematiksel Beklenti",
                "items": [
                    {
                        "term": "%1.0 Sabit Risk Kuralı",
                        "definition": "Her işlemde stop olunduğunda kaybedilecek maksimum miktar hesap bakiyesinin %1.0'ı ile sınırlandırılır.",
                        "rule": "Art arda 5 kayıp yaşansa dahi sermayenin %95'i korunur. Asla rastgele lot girilmez."
                    },
                    {
                        "term": "1:2.0R TP1 ve Breakeven Disiplini",
                        "definition": "İlk hedef risk edilen tutarın 2 katıdır. Bu noktada pozisyonun %50'si nakde çevrilir (+1.0R kâr) ve Stop Loss giriş fiyatına çekilir.",
                        "rule": "Bu kural uygulandığında, işlem daha sonra tersine dönüp stop olsa dahi portföy o işlemden asla zarar edemez (Pozitif Matematiksel Beklenti)."
                    },
                    {
                        "term": "Gece Rollover & Çarşamba 3x Swap Kalkanı",
                        "definition": "Her gece 20:45-22:15 UTC arası broker spreadleri 5-10 katına çıkar. Çarşamba geceleri ise hafta sonu swapı peşin kesilir.",
                        "rule": "Swap kalkanı bu saatlerde emir vermez ve Çarşamba 17:00'den sonra Altın Long işlemlerini bloke ederek gizli maliyetleri sıfırlar."
                    }
                ]
            },
            build_signal_lifecycle_knowledge(autopilot_engine.signal_cfg),
            build_market_calendar_knowledge(autopilot_engine.calendar_cfg)
        ]
    }


# ==========================================
# 5. DİNAMİK VERİ AKIŞI, TAKVİM & SMT MATRİSİ
# ==========================================

@router.get("/feed/status")
def get_feed_status():
    """Returns detailed health and latency status of live WebSocket & quote feeds."""
    ws_status = live_engine.ws_client.get_status()
    latest_primary_tick = live_engine.ws_client.get_latest_tick(live_engine.primary_symbol)
    
    return {
        "primary_symbol": live_engine.primary_symbol,
        "is_ws_connected": ws_status["is_connected"],
        "total_ticks": ws_status["total_ticks"],
        "last_tick_time": ws_status["last_tick_time"],
        "latest_tick": latest_primary_tick,
        "spreads_pips": live_engine.symbol_spreads,
        "calendar_worker": live_engine.calendar_worker.get_status(),
        "active_feed_source": "Biquote SignalR WS" if ws_status["is_connected"] else "Biquote REST"
    }


@router.get("/news/status")
def get_news_status():
    """Tek haber kaynağının durumu: kaynak, son senkron, kapsam, bayatlık, sıradaki önemli olay, kara pencereler."""
    svc = live_engine.news_service
    data = svc.status(autopilot_engine.get_watchlist())
    data["shared_with_autopilot"] = autopilot_engine.news_service is svc
    return data


@router.get("/news/calendar")
async def get_news_calendar(symbol: Optional[str] = Query(None), sync_now: bool = Query(False)):
    """Returns macroeconomic calendar events and active blackout status."""
    if sync_now:
        await live_engine.news_service.sync(force=True)

    check_sym = symbol or live_engine.primary_symbol
    upcoming = live_engine.news_guard.get_upcoming_events(symbol=check_sym, hours_ahead=24)
    is_blackout = live_engine.news_guard.is_in_blackout(check_sym)

    return {
        "symbol": check_sym,
        "is_in_blackout": is_blackout,
        "upcoming_events_count": len(upcoming),
        "events": upcoming,
        "total_tracked_events": len(live_engine.news_guard.events),
        "last_sync": live_engine.calendar_worker.last_sync_time.isoformat() if live_engine.calendar_worker.last_sync_time else None
    }


@router.get("/smt/matrix")
def get_smt_matrix():
    """Returns intermarket SMT divergence evaluations for active core pairs."""
    return {
        "primary": live_engine.primary_symbol,
        "benchmark": live_engine.benchmark_symbol,
        "latest_smt": live_engine.latest_smt or {"has_divergence": False, "reason": "No divergence detected"},
        "pairs_monitored": [
            {"primary": "EURUSD", "benchmark": "DXY", "type": "INVERSE"},
            {"primary": "GBPUSD", "benchmark": "DXY", "type": "INVERSE"},
            {"primary": "XAUUSD", "benchmark": "XAGUSD", "type": "DIRECT"},
            {"primary": "XAUUSD", "benchmark": "US10Y", "type": "INVERSE"}
        ]
    }
