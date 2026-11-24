from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from src.api.routes import router
from src.api.websocket_hub import WebSocketHub


def create_app() -> FastAPI:
    app = FastAPI(
        title="Sinyalci_Mumcu API",
        version="1.0.0",
        description="12-72h Forex & Commodities Algorithmic Trading Platform"
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    ws_hub = WebSocketHub()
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
                # Keep alive and receive client messages/pings
                data = await websocket.receive_text()
        except WebSocketDisconnect:
            ws_hub.disconnect(websocket)

    return app


app = create_app()
