from fastapi import APIRouter, Query, Body, Request
from typing import Dict, Any, Optional
from datetime import datetime
from src.common.config import load_app_config, assert_not_live_db_under_pytest
from src.common.types import TimeFrame
from src.storage.db_manager import DatabaseManager
from src.ingestion.live_feed import LiveMarketEngine
from src.common.settings_schema import (
    TradeGeometryConfig, WalletConfigUpdate,
    AppSettings,
    SignalLifecycleConfig,
    CircuitBreakerConfig,
    MarketCalendarGuardConfig,
    ChartDisplayConfig,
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
screener_engine = ScreenerEngine(ws_client=live_engine.ws_client)
autopilot_engine = AutopilotEngine(db=db, screener=screener_engine, news_service=news_service)
live_engine.calendar_source = autopilot_engine   # kokpit kalkan kartı = otopilotun takvim kararı (tek kaynak)
autopilot_engine.live_engine = live_engine
live_engine.chart_candle_limit = autopilot_engine.chart_cfg.candle_count


@router.get("/health")
def get_health(request: Request):
    # Herkese açık uç: girişsiz istekte yalnız canlılık (iç durum sızdırılmaz)
    from src.security.auth import auth_enabled
    if auth_enabled() and not (request.scope.get("state") or {}).get("user"):
        from src.security.gate import resolve_user
        if not resolve_user(request.scope):
            return {"status": "ok"}
    return {
        "status": "ok",
        "app": "Sinyalci_Mumcu",
        "env": config.env,
        "is_paused": not autopilot_engine.enabled,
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
        candidates = await screener_engine.scan_all(force_refresh=scan_now)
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


@router.get("/operations/trade-geometry")
def get_trade_geometry():
    return {"config": autopilot_engine.geometry_cfg.model_dump(),
            "risk_pct": autopilot_engine.risk_pct, "error": autopilot_engine.geometry_error}


@router.put("/operations/trade-geometry")
async def put_trade_geometry(cfg: TradeGeometryConfig):
    # Same event-loop lock as automatic and manual execution: no mixed-config signal.
    import asyncio
    if not hasattr(autopilot_engine, "_cycle_lock"):
        autopilot_engine._cycle_lock = asyncio.Lock()
    async with autopilot_engine._cycle_lock:
        autopilot_engine.save_trade_geometry_config(cfg)
    return get_trade_geometry()


@router.post("/operations/wallet/config")
def update_wallet_config(body: WalletConfigUpdate):
    """Updates the existing single-source wallet risk configuration."""
    req = body.model_dump(exclude_unset=True)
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
    autopilot_engine.audit_logger.log(
        "SYSTEM", "CALENDAR_UPDATED",
        f"Piyasa takvimi kalkanı güncellendi (aktif: {saved.enabled})",
        source="api", details=saved.model_dump(),
    )
    return {"status": "ok", "message": "Piyasa takvimi kalkanı kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}


@router.put("/operations/circuit-breaker")
def update_circuit_breaker(body: Dict[str, Any] = Body(...)):
    """Gönderilen alanları mevcut devre kesici ayarıyla birleştirir, kaydeder ve canlı motora uygular."""
    from fastapi import HTTPException
    from pydantic import ValidationError
    try:
        cfg = CircuitBreakerConfig.model_validate({**autopilot_engine.circuit_cfg.model_dump(), **body})
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    saved = autopilot_engine.save_circuit_breaker_config(cfg)
    autopilot_engine.audit_logger.log(
        "SYSTEM", "CIRCUIT_CONFIG_UPDATED",
        f"Devre kesici ayarları güncellendi (aktif: {saved.enabled}, gün: {saved.day_boundary})",
        source="api", details=saved.model_dump(),
    )
    return {"status": "ok", "message": "Devre kesici ayarları kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}


@router.post("/operations/circuit-breaker/override-today")
def override_circuit_breaker_today(req: Dict[str, bool] = Body(default={"active": True})):
    """Bugünkü kilidi elle açar (active=true) veya geri alır (active=false). Ertesi gün kendiliğinden biter."""
    saved = autopilot_engine.override_circuit_breaker_today(bool(req.get("active", True)))
    autopilot_engine.audit_logger.log(
        "RISK", "CIRCUIT_OVERRIDE",
        "Bugünkü devre kesici kilidi elle açıldı" if saved.override_day else "Bugünkü kilit açma geri alındı",
        severity="WARN", source="manual", details=saved.model_dump(),
    )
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
    result = await autopilot_engine.run_cycle(manual=True)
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
    autopilot_engine.audit_logger.log(
        "SYSTEM", "SIGNAL_LIFECYCLE_UPDATED",
        f"Sinyal yaşam döngüsü güncellendi (aktif: {saved.enabled}, varsayılan TTL: {saved.default_ttl_min} dk)",
        source="api", details=saved.model_dump(),
    )
    return {"status": "ok", "message": "Sinyal yaşam döngüsü ayarları kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}


@router.post("/signals/{signal_id}/execute")
async def execute_signal(signal_id: int, force: bool = Query(False)):
    import asyncio
    if not hasattr(autopilot_engine, "_cycle_lock"):
        autopilot_engine._cycle_lock = asyncio.Lock()
    async with autopilot_engine._cycle_lock:
        return _execute_signal(signal_id, force)


def _execute_signal(signal_id: int, force: bool = False):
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

    # Tek karar zinciri (INVARIANT 8): otopilotla aynı kalkanlar ve risk kilitleri (otopilot anahtarı hariç)
    from src.execution import decision_chain as chain
    sym = target["symbol"].upper()
    shield = autopilot_engine.entry_shield_block(sym, autopilot_engine.clock.now())
    zkey = target.get("zone_key")
    if not shield and autopilot_engine.zone_used_by_key(zkey):
        shield = ("ZONE_USED", None)
    open_trades = autopilot_engine.db.get_open_trades()
    code, detail = shield if shield else (
        autopilot_engine.risk_lock_block(sym, {t["symbol"] for t in open_trades}, len(open_trades),
                                         autopilot_engine._is_locked_now(), manual=True), None)
    if code:
        lbl = chain.label(code)
        autopilot_engine.audit_logger.log(
            "RISK", "MANUAL_EXECUTE_BLOCKED",
            f"{sym} elle sinyal uygulaması engellendi: {lbl}",
            severity="WARN", symbol=sym, signal_uid=target.get("signal_uid"), source="manual",
            details={"code": code, "detail": detail},
        )
        return {"status": "error", "code": code, "label": lbl, "detail": detail,
                "message": f"{lbl}{' (' + detail + ')' if detail else ''}"}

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
                autopilot_engine.audit_logger.log(
                    "SIGNAL", "SIGNAL_EXPIRED",
                    f"{sym} elle uygulamada reddedildi ({label})",
                    severity="WARN", symbol=sym, signal_uid=target.get("signal_uid"), source="manual",
                    details={"reason": verdict.reason, "drift_r": verdict.drift_r, "live_price": live},
                )
                return {"status": "error", "code": "SIGNAL_INVALID", "reason": verdict.reason,
                        "label": label, "drift_r": verdict.drift_r, "live_price": live}

    sig_uid = target.get("signal_uid") or f"#SIG-{target['symbol'][:3]}-EXEC"
    trade_id = autopilot_engine.open_paper_trade(target["symbol"], target["direction"], live,
                                                 target["stop_loss"], target["take_profit_1"], sig_uid, signal_id,
                                                 source="manual")
    if zkey:
        autopilot_engine._mark_zone_traded(zkey)
    autopilot_engine.audit_logger.log(
        "SIGNAL", "SIGNAL_EXECUTED",
        f"{target['symbol']} sinyali elle işleme dönüştürüldü (Trade #{trade_id} @ {live})",
        symbol=target["symbol"], signal_uid=sig_uid, trade_id=trade_id, source="manual",
        details={"entry_price": live, "force": force},
    )
    return {"status": "ok", "trade_id": trade_id, "signal_id": signal_id, "signal_uid": sig_uid,
            "entry_price": live}


@router.post("/signals/{signal_id}/dismiss")
def dismiss_signal(signal_id: int):
    """Dismisses / cancels an active signal."""
    target = db.get_signal(signal_id)
    db.update_signal_status(signal_id, "CANCELLED")
    autopilot_engine.audit_logger.log(
        "SIGNAL", "SIGNAL_CANCELLED",
        f"Sinyal #{signal_id} pas geçildi",
        symbol=target.get("symbol") if target else None,
        signal_uid=target.get("signal_uid") if target else None,
        source="manual",
        details={"signal_id": signal_id},
    )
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
    live_engine.ws_client.add_symbols(updated)
    autopilot_engine.audit_logger.log(
        "SYSTEM", "WATCHLIST_UPDATED",
        f"İzleme listesi güncellendi: {', '.join(updated)}",
        source="api", details={"symbols": updated},
    )
    return {"status": "ok", "symbols": updated}


@router.post("/strategy/watchlist/add")
def add_symbol_to_watchlist(req: Dict[str, str] = Body(...)):
    """Adds a new single symbol to watchlist."""
    symbol = req.get("symbol", "").strip().upper()
    if not symbol:
        return {"status": "error", "message": "Symbol cannot be empty"}
    updated = autopilot_engine.add_to_watchlist(symbol)
    live_engine.ws_client.add_symbols([symbol])
    autopilot_engine.audit_logger.log(
        "SYSTEM", "WATCHLIST_UPDATED",
        f"İzleme listesine eklendi: {symbol}",
        symbol=symbol, source="api", details={"symbols": updated, "added": symbol},
    )
    return {"status": "ok", "symbols": updated, "added": symbol}


@router.post("/strategy/watchlist/remove")
def remove_symbol_from_watchlist(req: Dict[str, str] = Body(...)):
    """Removes a symbol from watchlist."""
    symbol = req.get("symbol", "").strip().upper()
    updated = autopilot_engine.remove_from_watchlist(symbol)
    autopilot_engine.audit_logger.log(
        "SYSTEM", "WATCHLIST_UPDATED",
        f"İzleme listesinden kaldırıldı: {symbol}",
        symbol=symbol, source="api", details={"symbols": updated, "removed": symbol},
    )
    return {"status": "ok", "symbols": updated, "removed": symbol}


@router.get("/market/chart-config")
def get_chart_display_config():
    """Canlı kokpit grafiğinde gösterilen mum sayısı ayarı."""
    return autopilot_engine.chart_cfg.model_dump()


@router.put("/market/chart-config")
async def update_chart_display_config(body: Dict[str, Any] = Body(...)):
    """Kokpit mum sayısını kaydeder ve canlı motor mum önbelleğini anında yeniler."""
    from fastapi import HTTPException
    from pydantic import ValidationError
    try:
        cfg = ChartDisplayConfig.model_validate({**autopilot_engine.chart_cfg.model_dump(), **body})
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    saved = autopilot_engine.save_chart_display_config(cfg)
    await live_engine.update_all_timeframes()
    autopilot_engine.audit_logger.log(
        "SYSTEM", "CHART_CONFIG_UPDATED",
        f"Kokpit grafik mum sayısı {saved.candle_count} olarak güncellendi",
        source="api", details=saved.model_dump(),
    )
    return {"status": "ok", "message": f"Grafik mum sayısı {saved.candle_count} olarak kaydedildi.",
            "config": saved.model_dump()}


@router.get("/market/state")
async def get_market_state(symbol: Optional[str] = Query(None), timeframe: str = Query("H1")):
    try:
        tf = TimeFrame(timeframe.upper())
    except ValueError:
        tf = TimeFrame.H1

    if symbol and symbol.upper().strip() != live_engine.primary_symbol:
        sym = live_engine.set_primary_symbol(symbol, benchmark="DXY")
        await live_engine.ws_client.ensure_subscribed([sym])
        await live_engine.update_all_timeframes()

    return live_engine.get_market_state(tf)


@router.post("/market/symbol")
async def change_symbol(symbol: str = Query("EURUSD")):
    benchmark = "DXY"  # DXY is standard inverse benchmark with 100% live Biquote data
    sym = live_engine.set_primary_symbol(symbol, benchmark=benchmark)
    await live_engine.ws_client.ensure_subscribed([sym])
    await live_engine.update_all_timeframes()
    return {"status": "ok", "symbol": sym, "benchmark": benchmark}


@router.post("/control/pause")
def pause_bot():
    autopilot_engine.toggle_autopilot(False)
    return {"status": "ok", "is_paused": True,
            "message": "Otopilot durduruldu: yeni işlem açılmaz; açık işlemlerin SL/TP yönetimi ve tarama sürer."}


@router.post("/control/resume")
def resume_bot():
    autopilot_engine.toggle_autopilot(True)
    return {"status": "ok", "is_paused": False, "message": "Otopilot yeniden açıldı."}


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
    autopilot_engine.audit_logger.log(
        "SYSTEM", "SETTINGS_UPDATED",
        f"Uygulama ayarları güncellendi (haber karartma {saved.shields.news_blackout_before_min}/{saved.shields.news_blackout_after_min} dk)",
        source="api",
        details={"blackout_before": saved.shields.news_blackout_before_min, "blackout_after": saved.shields.news_blackout_after_min},
    )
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

@router.get("/strategy/pipeline")
def get_strategy_pipeline():
    """Strateji sayfası: tek karar zincirinin adımları, canlı sembol durumu, günlük huni, son kararlar, değişiklikler."""
    from src.execution import decision_chain as chain
    params = autopilot_engine.chain_params()
    snap = autopilot_engine.pipeline_snapshot()
    trades = autopilot_engine.db.get_open_trades() + autopilot_engine.db.get_closed_trades(limit=200)
    return {
        "stages": chain.stages_with_rules(params),
        "params": params,
        "symbols": snap["symbols"],
        "funnel": {**snap["funnel"], "boundary": snap["boundary"]},
        "recent": chain.recent_decisions(autopilot_engine.db.get_signals(limit=20), trades, REASON_LABELS_TR),
        "changes": chain.load_changelog(),
        "autopilot_enabled": autopilot_engine.enabled,
    }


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
                        "term": "Sweep + CHoCH (Likidite Süpürme & Yapı Kırılımı)",
                        "definition": "Fiyat eski bir swing tepe/dibinin likiditesini fitille süpürdükten sonra karşı yönde gövde kapanışıyla yapı kırılımı (CHoCH) ve bacak FVG oluşturduğunda aktif kurulum üretilir.",
                        "rule": "Kapanmış H1 mumlarıyla değerlendirilir; bacak FVG ≥ 0,3 ATR ve stop mesafesi 1,0–4,5 ATR bandında olmalıdır."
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
                "category": "Karar Zinciri ve Rejim Bilgisi",
                "items": [
                    {
                        "term": "Hidden Markov Model (HMM)",
                        "definition": "Piyasanın gözlemlenemeyen 3 rejimini (Trend, Yatay, Şok) kokpitte bilgi amaçlı sınıflandırır.",
                        "rule": "Salt bilgi kartıdır; tek karar zincirindeki emir açılış/kapanış kararlarına katılmaz."
                    },
                    {
                        "term": "Tek Karar Zinciri (INVARIANT 8)",
                        "definition": "Otopilot, elle uygulama ve Backtest Lab aynı karar fonksiyonunu ve aynı kalkan/risk kilitlerini kullanır.",
                        "rule": "Ayrıntılı canlı kurallar ve günlük huni Strateji sekmesinde doğrudan kod sabitlerinden gösterilir."
                    }
                ]
            },
            {
                "id": "risk_discipline",
                "category": "Sermaye Yönetimi & Çıkış Kuralı",
                "items": [
                    {
                        "term": "Günlük Zarar Devre Kesicisi",
                        "definition": "Günlük realize + yüzen kayıp sınırı (%3) aşıldığında yalnızca yeni işlem açılışı kilitlenir.",
                        "rule": "Açık işlemlerin SL/TP yönetimi ve piyasa taraması her 2 saniyede çalışmayı sürdürür."
                    },
                    {
                        "term": "1:2.0R TP1'de Tam Kapanış",
                        "definition": "Hedef risk mesafesinin 2 katıdır (2.0R). Fiyat TP1'e ulaştığında pozisyon %100 kapanır.",
                        "rule": "SL/TP kontrolü 2 saniyede bir canlı mid fiyatla değerlendirilir; aynı mumda SL önceliklidir."
                    },
                    {
                        "term": "Yapısal SL & %1 Dinamik Risk Lotu",
                        "definition": "Stop Loss sabit puan yerine sweep fitili + 0,25 ATR arkasına yerleştirilir; lot büyüklüğü ise bu SL mesafesine göre işlem başı riski sabit %1'de tutacak şekilde hesaplanır.",
                        "rule": "SL mesafesi 1,0–4,5 ATR bandı dışındaysa kurulum reddedilir (R_BAND)."
                    }
                ]
            },
            build_signal_lifecycle_knowledge(autopilot_engine.signal_cfg, autopilot_engine.geometry_cfg.tp_r_multiple),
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


# ==========================================
# 6. İŞLEM / SİNYAL / TARAMA DENETİM LOGLARI
# ==========================================

@router.get("/logs")
def get_audit_logs(
    category: Optional[str] = Query(None),
    symbol: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    signal_uid: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    since: Optional[str] = Query(None),
    until: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return autopilot_engine.db.query_audit_events(
        category=category, symbol=symbol, event_type=event_type, severity=severity,
        signal_uid=signal_uid, q=q, since=since, until=until, limit=limit, offset=offset,
    )


@router.get("/logs/timeline/{signal_uid}")
def get_audit_signal_timeline(signal_uid: str):
    return {"signal_uid": signal_uid, "items": autopilot_engine.db.get_signal_timeline(signal_uid)}


@router.get("/logs/export")
def export_audit_logs(
    format: str = Query("csv"),
    category: Optional[str] = Query(None),
    symbol: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=500),
):
    import csv
    import io
    import json as _json
    from fastapi.responses import Response

    data = autopilot_engine.db.query_audit_events(category=category, symbol=symbol, q=q, limit=limit)
    items = data["items"]
    if format.lower() == "json":
        return Response(content=_json.dumps(items, ensure_ascii=False, indent=2), media_type="application/json")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "ts", "category", "event_type", "severity", "symbol", "signal_uid", "trade_id", "source", "summary"])
    for r in items:
        writer.writerow([
            r["id"], r["ts"], r["category"], r["event_type"], r["severity"],
            r.get("symbol") or "", r.get("signal_uid") or "", r.get("trade_id") or "",
            r.get("source") or "", r["summary"],
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sinyalci_logs.csv"'},
    )
