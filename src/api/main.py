import asyncio
from datetime import datetime, timezone
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from src.api.routes import router, live_engine, autopilot_engine, screener_engine
from src.api.websocket_hub import WebSocketHub
from src.backtest.recorder import record_biquote


ws_hub = WebSocketHub()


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


async def background_market_ticker():
    """Continuously fetches live market data and runs periodic autopilot cycles."""
    # Initial load
    try:
        await live_engine.update_all_timeframes()
        await autopilot_engine.run_cycle()
    except Exception as e:
        print(f"Error on initial market fetch: {e}")

    tick_count = 0
    while True:
        try:
            # 1. Her 2 saniyede anlık fiyat (sub-second fast quote) ve canlı pozisyon yayını
            await asyncio.sleep(2.0)
            fast_price = await live_engine.update_fast_quote()
            state = live_engine.get_market_state()
            
            # Canlı fiyat tick'ini anında WebSocket'e gönder
            await ws_hub.broadcast("market_tick", {
                "symbol": state["symbol"],
                "current_price": state["current_price"],
                "feed": state.get("feed", {}),
                "guards": state.get("guards", {}),
                "regime": state["regime"],
                "setup_score": state["setup_score"],
                "setup_prob": state["setup_prob"],
                "updated_at": state["updated_at"]
            })
            for wt in collect_watchlist_ticks(live_engine, autopilot_engine.get_watchlist()):
                await ws_hub.broadcast("market_tick", wt)

            # Açık pozisyonlarda SL/TP1 her 2 sn'de kontrol edilir (devre kesiciden bağımsız)
            closed_now = await asyncio.to_thread(autopilot_engine.manage_positions)
            if closed_now:
                await ws_hub.broadcast("signals_tick", {
                    "signals_expired": 0, "signals_created": 0,
                    "trades_opened": 0, "trades_closed": len(closed_now),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

            # Canlı açık pozisyonların PnL'ini WebSocket'e gönder
            live_pos = autopilot_engine.get_live_positions()
            await ws_hub.broadcast("positions_tick", {
                "count": len(live_pos),
                "positions": [p.model_dump() for p in live_pos]
            })

            # 2. Her 30 saniyede bir tam zaman dilimi barlarını ve SMC yapılarını güncelle (15 tickte bir)
            tick_count += 1

            # Günlük kâr/zarar arşivi: dakikada bir güncelle (gün devrinde önceki gün kesinleşir)
            if tick_count % 30 == 1:
                try:
                    await asyncio.to_thread(autopilot_engine.update_daily_ledger)
                    await asyncio.to_thread(autopilot_engine.db.prune_audit_events)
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
            if tick_count % 3 == 2:
                try:
                    from src.api.bt_routes import running_jobs
                    for job in running_jobs():
                        await ws_hub.broadcast("bt_job_progress", job)
                except Exception as e:
                    print(f"BT iş yayını hatası: {e}")

            # 3. Her 18 saniyede bir otopilot ve screener tarama döngüsünü çalıştır (9 tickte bir)
            if tick_count % 9 == 0:
                cycle = await autopilot_engine.run_cycle()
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
    # Start live WebSocket feed & calendar worker
    live_engine.ws_client.add_symbols(autopilot_engine.get_watchlist())
    await live_engine.start()
    task = asyncio.create_task(background_market_ticker())
    yield
    autopilot_engine.audit_logger.on_event = None
    task.cancel()
    try:
        await task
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.ws_hub = ws_hub

    app.include_router(router)
    from src.api.bt_routes import bt_router
    app.include_router(bt_router)

    ui_dir = Path("ui")
    if ui_dir.exists():
        app.mount("/static", StaticFiles(directory="ui"), name="static")

        @app.get("/")
        @app.head("/")
        async def serve_index():
            return FileResponse("ui/index.html")

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        await ws_hub.connect(websocket)
        try:
            while True:
                data = await websocket.receive_text()
        except WebSocketDisconnect:
            ws_hub.disconnect(websocket)

    return app


app = create_app()
