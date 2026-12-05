import asyncio
import json
from typing import List, Dict, Any
from fastapi import WebSocket


class WebSocketHub:
    """
    Broadcasts real-time events to connected frontend clients:
    - New closed candles
    - Detected FVG / Order Blocks
    - POI taps and CISD triggers
    - FSM state transitions and PnL updates
    """

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, event_type: str, data: Dict[str, Any]):
        if not self.active_connections:
            return
        message = json.dumps({"event": event_type, "data": data})
        stale_connections = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                stale_connections.append(connection)

        for stale in stale_connections:
            self.disconnect(stale)
