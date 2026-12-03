import asyncio
import json
import logging
import urllib.request
from datetime import datetime, timezone
from typing import Dict, List, Optional, Callable, Any
import websockets

logger = logging.getLogger(__name__)

SYMBOL_ALIAS_MAP = {
    "NAS100": "USTEC",
    "US100": "USTEC",
    "NDX": "USTEC"
}

DEFAULT_SYMBOLS = ["EURUSD", "GBPUSD", "XAUUSD", "USTEC", "DXY", "UKOIL", "XAGUSD", "USDJPY"]

SYMBOL_PIP_DIVISOR = {
    "EURUSD": 0.0001,
    "GBPUSD": 0.0001,
    "USDJPY": 0.01,
    "XAUUSD": 0.1,    # $0.10 per pip
    "XAGUSD": 0.01,
    "UKOIL": 0.01,
    "DXY": 0.01,
    "USTEC": 1.0,
    "NAS100": 1.0,
}


def calculate_spread_pips(symbol: str, spread_raw: float) -> float:
    divisor = SYMBOL_PIP_DIVISOR.get(symbol.upper(), 0.0001)
    return round(spread_raw / divisor, 2)


class BiquoteWebSocketClient:
    """
    High-speed SignalR WebSocket client for Biquote.io.
    Provides sub-100ms real-time tick streaming, live bid/ask spreads,
    and automatic reconnection.
    """

    def __init__(
        self,
        symbols: Optional[List[str]] = None,
        on_tick: Optional[Callable[[Dict[str, Any]], Any]] = None,
        negotiate_url: str = "https://biquote.io/hubs/tick/negotiate?negotiateVersion=1",
        ws_base_url: str = "wss://biquote.io/hubs/tick"
    ):
        self.symbols = symbols or list(DEFAULT_SYMBOLS)
        self.on_tick = on_tick
        self.negotiate_url = negotiate_url
        self.ws_base_url = ws_base_url

        self.is_running = False
        self.is_connected = False
        self.last_tick_time: Optional[datetime] = None
        self.reconnect_delay = 3.0
        self.task: Optional[asyncio.Task] = None
        self._ws: Optional[Any] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        # Real-time state cache: symbol -> latest tick info
        self.latest_ticks: Dict[str, Dict[str, Any]] = {}
        self.total_ticks_received = 0

    def add_symbols(self, symbols: List[str]) -> List[str]:
        """Yeni sembolleri abonelik listesine ekler; WS bağlıysa anında Subscribe gönderir."""
        added: List[str] = []
        for raw in symbols or []:
            s = str(raw).strip().upper()
            if not s:
                continue
            target = SYMBOL_ALIAS_MAP.get(s, s)
            if target not in self.symbols:
                self.symbols.append(target)
                added.append(target)
        if added and self.is_connected and self._ws is not None:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._send_subscribe(added))
            except RuntimeError:
                if self._loop and self._loop.is_running():
                    asyncio.run_coroutine_threadsafe(self._send_subscribe(added), self._loop)
        return added

    async def ensure_subscribed(self, symbols: List[str]) -> List[str]:
        """Async bağlamda yeni sembolleri abonelik listesine ekler ve bağlıysa Subscribe gönderir."""
        added: List[str] = []
        for raw in symbols or []:
            s = str(raw).strip().upper()
            if not s:
                continue
            target = SYMBOL_ALIAS_MAP.get(s, s)
            if target not in self.symbols:
                self.symbols.append(target)
                added.append(target)
        if added and self.is_connected and self._ws is not None:
            await self._send_subscribe(added)
        return added

    async def _send_subscribe(self, symbols: List[str]) -> None:
        if not symbols or not self.is_connected or self._ws is None:
            return
        unique_syms = list(dict.fromkeys(symbols))
        payload = {
            "type": 1,
            "target": "Subscribe",
            "arguments": [unique_syms],
        }
        try:
            await self._ws.send(json.dumps(payload) + "\x1e")
        except Exception as e:
            logger.warning(f"Dynamic WS subscribe failed for {unique_syms}: {e}")

    def _negotiate(self) -> str:
        """Performs SignalR handshake negotiation over HTTP POST."""
        req = urllib.request.Request(
            self.negotiate_url,
            data=b"",
            method="POST",
            headers={"User-Agent": "SinyalciMumcu/1.0"}
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode())
        token = data.get("connectionToken") or data.get("connectionId")
        if not token:
            raise RuntimeError(f"Failed to obtain connection token from {self.negotiate_url}")
        return token

    async def start(self):
        """Starts the background WebSocket listening loop."""
        if self.is_running:
            return
        self.is_running = True
        self.task = asyncio.create_task(self._run_loop())
        logger.info(f"BiquoteWebSocketClient started for symbols: {self.symbols}")

    async def stop(self):
        """Stops the WebSocket client cleanly."""
        self.is_running = False
        self.is_connected = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None
        logger.info("BiquoteWebSocketClient stopped.")

    async def _ping_loop(self, ws):
        """Sends SignalR ping every 15s to keep connection alive."""
        while self.is_connected and self.is_running:
            try:
                await asyncio.sleep(15)
                if self.is_connected:
                    await ws.send(json.dumps({"type": 6}) + "\x1e")
            except Exception:
                break

    async def _run_loop(self):
        while self.is_running:
            ping_task = None
            try:
                token = await asyncio.to_thread(self._negotiate)
                ws_url = f"{self.ws_base_url}?id={token}"

                async with websockets.connect(
                    ws_url,
                    ping_interval=20,
                    ping_timeout=15,
                    close_timeout=5,
                    user_agent_header="SinyalciMumcu/1.0"
                ) as ws:
                    self._ws = ws
                    self._loop = asyncio.get_running_loop()
                    self.is_connected = True
                    logger.info("Connected to Biquote.io SignalR WebSocket")
                    ping_task = asyncio.create_task(self._ping_loop(ws))

                    # 1. SignalR Protocol Handshake: JSON 0x1e delimiter
                    await ws.send(json.dumps({"protocol": "json", "version": 1}) + "\x1e")
                    init_res = await ws.recv()
                    logger.debug(f"SignalR handshake ack: {init_res}")

                    # 2. Subscribe to desired symbols (including aliases)
                    sub_set = set(self.symbols)
                    for s in list(sub_set):
                        if s in SYMBOL_ALIAS_MAP:
                            sub_set.add(SYMBOL_ALIAS_MAP[s])
                    subscribe_payload = {
                        "type": 1,
                        "target": "Subscribe",
                        "arguments": [list(sub_set)]
                    }
                    await ws.send(json.dumps(subscribe_payload) + "\x1e")
                    logger.info(f"Subscribed to {len(sub_set)} symbols on Biquote WS: {list(sub_set)}")

                    # 3. Stream reader loop
                    while self.is_running:
                        raw_msg = await ws.recv()
                        text_msg = raw_msg if isinstance(raw_msg, str) else raw_msg.decode("utf-8", errors="ignore")
                        for part in text_msg.split("\x1e"):
                            if not part.strip():
                                continue
                            try:
                                msg = json.loads(part)
                                if msg.get("target") == "ReceiveTick":
                                    args = msg.get("arguments", [])
                                    if args:
                                        self._handle_tick(args[0])
                            except json.JSONDecodeError:
                                pass

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.is_connected = False
                logger.warning(f"Biquote WebSocket disconnected: {e}. Reconnecting in {self.reconnect_delay}s...")
                await asyncio.sleep(self.reconnect_delay)
            finally:
                self._ws = None
                self.is_connected = False
                if ping_task:
                    ping_task.cancel()

    def _handle_tick(self, raw_tick: Dict[str, Any]):
        symbol = raw_tick.get("symbol", "").upper()
        if not symbol:
            return

        bid = float(raw_tick.get("bid", 0.0))
        ask = float(raw_tick.get("ask", 0.0))
        mid = float(raw_tick.get("mid", (bid + ask) / 2.0 if (bid and ask) else bid))
        spread_raw = float(raw_tick.get("spread", (ask - bid) if (bid and ask) else 0.0))
        spread_pips = calculate_spread_pips(symbol, spread_raw)

        ts_str = raw_tick.get("timestamp") or raw_tick.get("time")
        if ts_str:
            try:
                # Format: 2026-11-24T18:49:15Z
                clean_ts = ts_str.replace("Z", "+00:00")
                if " " in clean_ts:
                    clean_ts = clean_ts.replace(" ", "T") + "+00:00"
                dt = datetime.fromisoformat(clean_ts)
            except Exception:
                dt = datetime.now(timezone.utc)
        else:
            dt = datetime.now(timezone.utc)

        parsed_tick = {
            "symbol": symbol,
            "bid": bid,
            "ask": ask,
            "mid": mid,
            "spread_raw": spread_raw,
            "spread_pips": spread_pips,
            "high": float(raw_tick.get("high", mid)),
            "low": float(raw_tick.get("low", mid)),
            "direction": raw_tick.get("direction", "FLAT"),
            "source": raw_tick.get("source", "Biquote"),
            "timestamp": dt.isoformat(),
            "epoch": dt.timestamp()
        }

        self.latest_ticks[symbol] = parsed_tick
        # Also store under reverse alias
        for alias_k, alias_v in SYMBOL_ALIAS_MAP.items():
            if symbol == alias_v:
                self.latest_ticks[alias_k] = {**parsed_tick, "symbol": alias_k}
            elif symbol == alias_k:
                self.latest_ticks[alias_v] = {**parsed_tick, "symbol": alias_v}

        self.last_tick_time = dt
        self.total_ticks_received += 1

        if self.on_tick:
            try:
                if asyncio.iscoroutinefunction(self.on_tick):
                    asyncio.create_task(self.on_tick(parsed_tick))
                else:
                    self.on_tick(parsed_tick)
            except Exception as e:
                logger.error(f"Error executing on_tick callback: {e}")

    def get_latest_tick(self, symbol: str, max_age_seconds: Optional[float] = None) -> Optional[Dict[str, Any]]:
        import time
        sym = symbol.upper()
        tick = self.latest_ticks.get(sym)
        if not tick:
            alias = SYMBOL_ALIAS_MAP.get(sym)
            if alias:
                tick = self.latest_ticks.get(alias)
        if tick and max_age_seconds is not None and max_age_seconds > 0:
            epoch = tick.get("epoch", 0)
            if time.time() - epoch > max_age_seconds:
                return None  # Tick is stale
        return tick

    def get_status(self) -> Dict[str, Any]:
        return {
            "is_running": self.is_running,
            "is_connected": self.is_connected,
            "total_ticks": self.total_ticks_received,
            "last_tick_time": self.last_tick_time.isoformat() if self.last_tick_time else None,
            "tracked_symbols": self.symbols,
            "cached_symbols_count": len(self.latest_ticks)
        }
