import asyncio
import json
from typing import List, Dict, Any, Optional, Set
from fastapi import WebSocket


class WebSocketHub:
    """
    Broadcasts real-time events to connected frontend clients:
    - New closed candles
    - Detected FVG / Order Blocks
    - POI taps and CISD triggers
    - FSM state transitions and PnL updates

    Bağlantı başına izinli olay kümesi tutulur (None = tümü, admin). Uzman yalnız izinli
    sayfalarının olaylarını alır; kontrol gönderim başına tek küme sorgusudur.
    """

    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self._allowed: Dict[int, Optional[Set[str]]] = {}

    async def connect(self, websocket: WebSocket, allowed_events: Optional[Set[str]] = None):
        await websocket.accept()
        self.active_connections.append(websocket)
        self._allowed[id(websocket)] = allowed_events

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        self._allowed.pop(id(websocket), None)

    async def broadcast(self, event_type: str, data: Dict[str, Any]):
        if not self.active_connections:
            return
        message = json.dumps({"event": event_type, "data": data})
        stale_connections = []
        for connection in list(self.active_connections):
            allowed = self._allowed.get(id(connection))
            if allowed is not None and event_type not in allowed:
                continue
            try:
                await connection.send_text(message)
            except Exception:
                stale_connections.append(connection)

        for stale in stale_connections:
            self.disconnect(stale)
