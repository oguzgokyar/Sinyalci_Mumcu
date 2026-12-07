import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from src.api.routes import router, live_engine, autopilot_engine, screener_engine
from src.api.websocket_hub import WebSocketHub
from src.backtest.recorder import record_biquote
from src.ingestion.live_feed import SYMBOL_ALIAS_MAP


ws_hub = WebSocketHub()


class TickStreamCoalescer:
    """250 ms penceresinde fiyat ticklerini birleştirip yalnızca değişenleri WS üzerinden yayınlar."""

    def __init__(self, hub: Any, flush_interval: float = 0.25):
        self.hub = hub
        self.flush_interval = flush_interval
        self.pending: Dict[str, Dict[str, Any]] = {}
        self.last_sent: Dict[str, tuple] = {}
        self._event: Optional[asyncio.Event] = None

    def _get_event(self) -> asyncio.Event:
        if self._event is None:
            self._event = asyncio.Event()
        return self._event

    def enqueue(self, symbol: str, payload: Dict[str, Any]) -> None:
        if not getattr(self.hub, "active_connections", None):
            return
        sym = str(symbol or "").strip().upper()
        if not sym:
            return
        sig = (payload.get("updated_at"), round(float(payload.get("current_price") or 0.0), 6))
        if self.last_sent.get(sym) == sig:
            return
        self.pending[sym] = payload
        try:
            self._get_event().set()
        except RuntimeError:
            pass

    async def flush_loop(self) -> None:
        ev = self._get_event()
        while True:
            await ev.wait()
            await asyncio.sleep(self.flush_interval)
            ev.clear()
            if not self.pending:
                continue
            batch = dict(self.pending)
            self.pending.clear()
            if not getattr(self.hub, "active_connections", None):
                continue
            for sym, payload in batch.items():
                self.last_sent[sym] = (
                    payload.get("updated_at"),
                    round(float(payload.get("current_price") or 0.0), 6),
                )
                await self.hub.broadcast("market_tick", payload)


tick_coalescer = TickStreamCoalescer(ws_hub, flush_interval=0.25)


def make_fast_tick_handler(engine: Any, autopilot: Any, hub: Any, coalescer: TickStreamCoalescer):
    """ReceiveTick anında (<5ms) TP/SL çıkış denetimi + sub-second UI tick birleştirme."""

    def _on_fast_tick(tick: Dict[str, Any]) -> None:
        raw_sym = str(tick.get("symbol") or "").strip().upper()
        px = tick.get("mid") or tick.get("bid")
        if not raw_sym or not px or float(px) <= 0:
            return
        price_f = float(px)

        closed_now = autopilot.manage_symbol_on_tick(raw_sym, price_f)
        if closed_now and getattr(hub, "active_connections", None):
            try:
                loop = asyncio.get_running_loop()

                async def _emit_exit():
                    await hub.broadcast("signals_tick", {
                        "signals_expired": 0, "signals_created": 0,
                        "trades_opened": 0, "trades_closed": len(closed_now),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
                    live_pos = autopilot.get_live_positions()
                    await hub.broadcast("positions_tick", {
                        "count": len(live_pos),
                        "positions": [p.model_dump() for p in live_pos],
                    })

                loop.create_task(_emit_exit())
            except RuntimeError:
                pass

        if not getattr(hub, "active_connections", None):
            return

        tick_norm = SYMBOL_ALIAS_MAP.get(raw_sym, raw_sym)
        prim = str(getattr(engine, "primary_symbol", "") or "").strip().upper()
        candidates = []
        if prim:
            candidates.append(prim)
        for s in (autopilot.get_watchlist() or []):
            su = str(s).strip().upper()
            if su and su not in candidates:
                candidates.append(su)

        for sym in candidates:
            if SYMBOL_ALIAS_MAP.get(sym, sym) != tick_norm:
                continue
            payload: Dict[str, Any] = {
                "symbol": sym,
                "current_price": price_f,
                "spread_pips": tick.get("spread_pips", 0.0),
                "updated_at": tick.get("timestamp"),
            }
            if sym == prim:
                payload["feed"] = {"spread_pips": tick.get("spread_pips", 0.0)}
                reg = getattr(engine, "latest_regime", None)
                if reg is not None:
                    payload["regime"] = getattr(reg, "value", reg)
            coalescer.enqueue(sym, payload)

    return _on_fast_tick


def collect_watchlist_ticks(engine, watchlist, max_age_seconds: float = 15.0):
    """Primary dışındaki izleme listesi sembolleri için taze WS tick özetlerini toplar."""
    ws = getattr(engine, "ws_client", None)
    if not ws:
        return []
    prim = (getattr(engine, "primary_symbol", "") or "").upper()
    out = []
    for raw_sym in watchlist or []:
        sym = str(raw_sym).strip().upper()
        if not sym or sym == prim:
            continue
        tick = ws.get_latest_tick(sym, max_age_seconds=max_age_seconds)
        if not tick:
            continue
        px = tick.get("mid") or tick.get("bid")
        if px and float(px) > 0:
            out.append({
                "symbol": sym,
                "current_price": float(px),
                "spread_pips": tick.get("spread_pips", 0.0),
                "updated_at": tick.get("timestamp"),
            })
    return out


_last_auth_prune = [0.0]


def _flush_auth_store() -> None:
    """Giriş/erişim kayıtlarını toplu yaz; günde bir saklama süresi budaması (dakikalık defter döngüsünden)."""
    import time as _t
    from src.security.auth import auth_enabled
    if not auth_enabled():
        return
    from src.security.users import get_store
    store = get_store()
    store.flush()
    if _t.time() - _last_auth_prune[0] > 86400:
        store.prune()
        _last_auth_prune[0] = _t.time()


async def background_market_ticker():
    """Continuously fetches live market data and runs periodic autopilot cycles."""
    # Initial load
    try:
        await live_engine.update_all_timeframes()
        await autopilot_engine.run_cycle()
    except Exception as e:
        print(f"Error on initial market fetch: {e}")

    tick_count = 0
    prev_pos_count = 0
    while True:
        try:
            # 1. Her 2 saniyede güvenlik ağı (REST yedek + pozisyon SL/TP yedek + periyodik işler)
            await asyncio.sleep(2.0)
            ws_cli = getattr(live_engine, "ws_client", None)
            has_fresh_ws = bool(
                ws_cli
                and ws_cli.is_connected
                and ws_cli.get_latest_tick(live_engine.primary_symbol, max_age_seconds=10.0)
            )
            if not has_fresh_ws:
                await live_engine.update_fast_quote()

            if ws_hub.active_connections and not has_fresh_ws:
                state = live_engine.get_market_state()
                tick_coalescer.enqueue(state["symbol"], {
                    "symbol": state["symbol"],
                    "current_price": state["current_price"],
                    "feed": state.get("feed", {}),
                    "guards": state.get("guards", {}),
                    "regime": state["regime"],
                    "setup_score": state["setup_score"],
                    "setup_prob": state["setup_prob"],
                    "updated_at": state["updated_at"],
                })
                for wt in collect_watchlist_ticks(live_engine, autopilot_engine.get_watchlist()):
                    tick_coalescer.enqueue(wt["symbol"], wt)

            # Açık pozisyonlarda SL/TP1 güvenlik ağı kontrolü (devre kesiciden bağımsız; RAM önbellekli)
            closed_now = await asyncio.to_thread(autopilot_engine.manage_positions)
            if closed_now:
                await ws_hub.broadcast("signals_tick", {
                    "signals_expired": 0, "signals_created": 0,
                    "trades_opened": 0, "trades_closed": len(closed_now),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

            # Açık pozisyon varsa veya az önce kapandıysa pozisyon yayını (boşken her 2 sn basılmaz)
            if ws_hub.active_connections:
                open_rows = autopilot_engine.db.get_open_trades()
                if open_rows or prev_pos_count > 0:
                    live_pos = autopilot_engine.get_live_positions()
                    prev_pos_count = len(live_pos)
                    await ws_hub.broadcast("positions_tick", {
                        "count": len(live_pos),
                        "positions": [p.model_dump() for p in live_pos],
                    })

            # 2. Her 30 saniyede bir tam zaman dilimi barlarını ve SMC yapılarını güncelle (15 tickte bir)
            tick_count += 1

            # Günlük kâr/zarar arşivi: dakikada bir güncelle (gün devrinde önceki gün kesinleşir)
            if tick_count % 30 == 1:
                try:
                    await asyncio.to_thread(autopilot_engine.update_daily_ledger)
                    await asyncio.to_thread(autopilot_engine.db.prune_audit_events)
                    await asyncio.to_thread(_flush_auth_store)
                except Exception as e:
                    print(f"Daily ledger update error: {e}")
            if tick_count % 15 == 0:
                await live_engine.update_all_timeframes()

            # BT0.1: kapanmış Biquote H1/M5 mumlarını backtest paritesi için arşivle (30 dk'da bir)
            if tick_count % 900 == 5:
                try:
                    await asyncio.to_thread(record_biquote, autopilot_engine.get_watchlist())
                except Exception as e:
                    print(f"Biquote kaydedici hatası: {e}")

            # BT7: çalışan backtest işlerinin ilerlemesini Backtest Lab'a yayınla (~6 sn'de bir, yalnızca dosya okuma)
            if tick_count % 3 == 2 and ws_hub.active_connections:
                try:
                    from src.api.bt_routes import running_jobs
                    for job in running_jobs():
                        await ws_hub.broadcast("bt_job_progress", job)
                except Exception as e:
                    print(f"BT iş yayını hatası: {e}")

            # 3. Her 18 saniyede bir otopilot ve screener tarama döngüsünü çalıştır (9 tickte bir)
            if tick_count % 9 == 0:
                cycle = await autopilot_engine.run_cycle()
                if ws_hub.active_connections:
                    await ws_hub.broadcast("radar_tick", {
                        "candidates": [c.model_dump() for c in screener_engine.get_cached_radar()],
                        "last_scan": screener_engine.last_scan_time.isoformat() if screener_engine.last_scan_time else None,
                    })
                # Sinyal yaşam döngüsü: düşen/yeni sinyalleri UI'a anında bildir
                if cycle and (cycle.get("signals_expired") or cycle.get("signals_created") or cycle.get("trades_opened")):
                    await ws_hub.broadcast("signals_tick", {
                        "signals_expired": cycle.get("signals_expired", 0),
                        "signals_created": cycle.get("signals_created", 0),
                        "trades_opened": cycle.get("trades_opened", 0),
                        "timestamp": cycle.get("timestamp"),
                    })

        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"Error in background market ticker: {e}")
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()

    def _emit_audit_ws(row: dict):
        try:
            loop.call_soon_threadsafe(lambda r=row: asyncio.create_task(ws_hub.broadcast("audit_event", r)))
        except RuntimeError:
            pass

    autopilot_engine.audit_logger.on_event = _emit_audit_ws
    live_engine.on_fast_tick = make_fast_tick_handler(live_engine, autopilot_engine, ws_hub, tick_coalescer)
    # Start live WebSocket feed & calendar worker
    live_engine.ws_client.add_symbols(autopilot_engine.get_watchlist())
    await live_engine.start()
    flusher_task = asyncio.create_task(tick_coalescer.flush_loop())
    task = asyncio.create_task(background_market_ticker())
    yield
    autopilot_engine.audit_logger.on_event = None
    live_engine.on_fast_tick = None
    flusher_task.cancel()
    task.cancel()
    for t in (flusher_task, task):
        try:
            await t
        except asyncio.CancelledError:
            pass
    await live_engine.stop()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Sinyalci_Mumcu API",
        version="1.0.0",
        description="12-72h Forex & Commodities Algorithmic Trading Platform",
        lifespan=lifespan
    )

    # Erişim kapısı (varsayılan kapalı; SINYALCI_AUTH_MODE=off ile yalnız acil durumda kapatılır)
    from src.security.gate import AuthGate
    app.add_middleware(AuthGate)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in os.environ.get(
            "SINYALCI_CORS_ORIGINS", "https://fvg.atolyehanem.com").split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.ws_hub = ws_hub

    from src.api.auth_routes import auth_router
    app.include_router(auth_router)
    app.include_router(router)
    from src.api.bt_routes import bt_router
    app.include_router(bt_router)
    from src.api.signals_routes import signals_router
    app.include_router(signals_router)
    from src.api.notes_routes import notes_router
    app.include_router(notes_router)

    ui_dir = Path("ui")
    if ui_dir.exists():
        app.mount("/static", StaticFiles(directory="ui"), name="static")

        @app.get("/")
        @app.head("/")
        async def serve_index():
            return FileResponse("ui/index.html")

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        from src.security.permissions import allowed_events
        user = (websocket.scope.get("state") or {}).get("user")
        allowed = allowed_events(user["role"], user.get("pages") or []) if user else None
        await ws_hub.connect(websocket, allowed_events=allowed)
        try:
            while True:
                data = await websocket.receive_text()
        except WebSocketDisconnect:
            ws_hub.disconnect(websocket)

    return app


app = create_app()
