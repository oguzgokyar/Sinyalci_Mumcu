import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from src.api.routes import router, live_engine
from src.api.websocket_hub import WebSocketHub


ws_hub = WebSocketHub()


async def background_market_ticker():
    """Continuously fetches live market data and broadcasts updates every 4 seconds."""
    # Initial load
    try:
        await live_engine.update_all_timeframes()
    except Exception as e:
        print(f"Error on initial market fetch: {e}")

    while True:
        try:
            await asyncio.sleep(4)
            await live_engine.update_all_timeframes()
            state = live_engine.get_market_state()
            await ws_hub.broadcast("market_tick", {
                "symbol": state["symbol"],
                "current_price": state["current_price"],
                "regime": state["regime"],
                "setup_score": state["setup_score"],
                "setup_prob": state["setup_prob"],
                "updated_at": state["updated_at"]
            })
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"Error in background market ticker: {e}")
            await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start live ticker
    task = asyncio.create_task(background_market_ticker())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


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
