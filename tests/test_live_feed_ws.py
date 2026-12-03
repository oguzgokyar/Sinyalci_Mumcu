"""Canlı veri akışı, WS sembol kapsamı, bayat tick süzgeci, REST retry ve kokpit mum sayısı testleri."""
import asyncio
import io
import json
import re
import time
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send(self, msg: str):
        self.sent.append(msg)


# --- Task 1: WS sembol kapsamı (USTEC + dinamik abonelik) ve bayat tick / alias düzeltmesi ---


def test_live_market_engine_subscribes_ustec_and_default_symbols():
    from src.ingestion.biquote_ws import DEFAULT_SYMBOLS
    from src.ingestion.live_feed import LiveMarketEngine

    engine = LiveMarketEngine(primary_symbol="NAS100", benchmark_symbol="DXY")
    for sym in DEFAULT_SYMBOLS:
        assert sym in engine.ws_client.symbols
    assert "USTEC" in engine.ws_client.symbols


def test_biquote_ws_ensure_subscribed_adds_and_sends_when_connected():
    from src.ingestion.biquote_ws import BiquoteWebSocketClient

    client = BiquoteWebSocketClient(symbols=["EURUSD"])
    fake_ws = _FakeWS()
    client._ws = fake_ws
    client.is_connected = True

    added = asyncio.run(client.ensure_subscribed(["NAS100", "USDCHF", "EURUSD"]))
    assert added == ["USTEC", "USDCHF"]
    assert "USTEC" in client.symbols
    assert "USDCHF" in client.symbols
    assert len(fake_ws.sent) == 1
    payload = json.loads(fake_ws.sent[0].rstrip("\x1e"))
    assert payload["target"] == "Subscribe"
    assert payload["arguments"] == [["USTEC", "USDCHF"]]


def test_get_market_state_resolves_nas100_alias_and_rejects_stale_ws_tick():
    from src.ingestion.live_feed import LiveMarketEngine

    engine = LiveMarketEngine(primary_symbol="NAS100", benchmark_symbol="DXY")
    now_iso = datetime.now(timezone.utc).isoformat()
    tick = {
        "symbol": "USTEC",
        "bid": 27649.5,
        "ask": 27650.5,
        "mid": 27650.0,
        "spread": 1.0,
        "timestamp": now_iso,
    }
    engine.ws_client._handle_tick(tick)
    state = engine.get_market_state(TimeFrame.H1)
    assert state["current_price"] == 27650.0
    assert state["feed"]["spread_pips"] == 1.0
    assert state["feed"]["source"] == "Biquote SignalR WS"

    # Bayat (>15 sn) tick fast_current_price'ı ezmemeli ve kaynak REST görünmeli
    engine.ws_client.latest_ticks["USTEC"]["epoch"] = time.time() - 60.0
    engine.ws_client.latest_ticks["NAS100"]["epoch"] = time.time() - 60.0
    engine.fast_current_price = 27660.0
    stale_state = engine.get_market_state(TimeFrame.H1)
    assert stale_state["current_price"] == 27660.0
    assert stale_state["feed"]["source"] == "Biquote REST"


def test_routes_watchlist_and_symbol_change_trigger_ws_subscribe(monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import routes
    from src.api.main import app

    monkeypatch.setattr(routes.live_engine, "update_all_timeframes", lambda: asyncio.sleep(0))
    client = TestClient(app)

    res = client.post("/api/v1/strategy/watchlist/add", json={"symbol": "USDCHF"})
    assert res.status_code == 200
    assert "USDCHF" in routes.live_engine.ws_client.symbols

    res_ms = client.get("/api/v1/market/state?symbol=AUDUSD&timeframe=H1")
    assert res_ms.status_code == 200
    assert "AUDUSD" in routes.live_engine.ws_client.symbols
