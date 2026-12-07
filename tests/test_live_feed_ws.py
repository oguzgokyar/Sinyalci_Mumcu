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


# --- Task 2: REST stale/retry ve ScreenerEngine WS önceliği + last_bars koruması ---


def test_fetch_biquote_quote_rejects_stale_flag_and_retries_once(monkeypatch):
    import src.ingestion.live_feed as lf

    calls = {"n": 0}

    def flaky_open(req, timeout=2.5):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.URLError("transient")
        return _Resp(json.dumps({"mid": 27610.5, "stale": False}).encode())

    monkeypatch.setattr(lf.urllib.request, "urlopen", flaky_open)
    assert lf.fetch_biquote_quote("NAS100") == 27610.5
    assert calls["n"] == 2

    monkeypatch.setattr(
        lf.urllib.request,
        "urlopen",
        lambda req, timeout=2.5: _Resp(json.dumps({"mid": 27610.5, "stale": True}).encode()),
    )
    assert lf.fetch_biquote_quote("NAS100") is None


def test_fetch_biquote_bars_retries_once_on_transient_error(monkeypatch):
    import src.ingestion.live_feed as lf

    calls = {"n": 0}
    payload = {
        "bars": [
            {"openTime": "2026-12-03T15:00:00Z", "open": 27500.0, "high": 27600.0, "low": 27480.0, "close": 27595.0, "isOpen": False},
            {"openTime": "2026-12-03T14:00:00Z", "open": 27400.0, "high": 27510.0, "low": 27390.0, "close": 27500.0, "isOpen": False},
        ]
    }

    def flaky_bars(req, timeout=6):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.URLError("timeout")
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(lf.urllib.request, "urlopen", flaky_bars)
    bars = lf.fetch_biquote_bars("NAS100", TimeFrame.H1, limit=2, closed_only=True)
    assert calls["n"] == 2
    assert len(bars) == 2


def test_screener_prefers_fresh_ws_tick_and_preserves_last_bars_on_empty_fetch(monkeypatch):
    from src.execution import screener_engine as se
    from src.ingestion.biquote_ws import BiquoteWebSocketClient

    ws = BiquoteWebSocketClient(symbols=["USTEC"])
    ws._handle_tick({
        "symbol": "USTEC",
        "bid": 27639.5,
        "ask": 27640.5,
        "mid": 27640.0,
        "spread": 1.0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    eng = se.ScreenerEngine(watchlist=["NAS100"], ws_client=ws)
    eng.exp_cfg = ChainExperimentConfig(strategy_core="sweep_reversal", closed_only=True)

    bars = [
        OHLCVBar(
            symbol="NAS100",
            timeframe=TimeFrame.H1,
            timestamp=datetime(2026, 12, 3, i % 24, 0, tzinfo=timezone.utc),
            open=27500.0 + i,
            high=27510.0 + i,
            low=27490.0 + i,
            close=27505.0 + i,
            volume=100.0,
            is_open=False,
        )
        for i in range(20)
    ]
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: list(bars))
    monkeypatch.setattr(se, "fetch_biquote_quote", lambda *a, **k: (_ for _ in ()).throw(AssertionError("REST çağrılmamalı")))

    cand = eng.analyze_symbol("NAS100", TimeFrame.H1)
    assert cand.price == 27640.0
    assert len(eng.last_bars["NAS100"]) == 20

    # Geçici boş bar yanıtında NO_DATA dönmeli ama last_bars silinmemeli
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: [])
    cand_empty = eng.analyze_symbol("NAS100", TimeFrame.H1)
    assert cand_empty.score == 0
    assert "NO_DATA" in cand_empty.reason
    assert len(eng.last_bars["NAS100"]) == 20


# --- Task 3: Çoklu sembol WS yayını ve kokpit NAS100 2-ondalık düzeltmesi ---


def test_multi_symbol_ws_ticks_and_ui_nas100_precision():
    from src.api.main import collect_watchlist_ticks
    from src.ingestion.live_feed import LiveMarketEngine

    engine = LiveMarketEngine(primary_symbol="XAUUSD")
    now_iso = datetime.now(timezone.utc).isoformat()
    engine.ws_client._handle_tick({
        "symbol": "USTEC",
        "bid": 27649.5,
        "ask": 27650.5,
        "mid": 27650.0,
        "spread": 1.0,
        "timestamp": now_iso,
    })
    engine.ws_client._handle_tick({
        "symbol": "XAUUSD",
        "bid": 3734.0,
        "ask": 3734.2,
        "mid": 3734.1,
        "spread": 0.2,
        "timestamp": now_iso,
    })
    ticks = collect_watchlist_ticks(engine, ["XAUUSD", "NAS100"])
    assert len(ticks) == 1
    assert ticks[0]["symbol"] == "NAS100"
    assert ticks[0]["current_price"] == 27650.0

    html = Path("ui/index.html").read_text(encoding="utf-8")
    assert "currentSymbol.includes('XAU') ? 2 : 5" not in html
    assert "(currentSymbol && currentSymbol.includes('XAU')) ? 2 : 5" not in html


# --- Task 4: Kokpit mum sayısı varsayılan 200, Biquote arşiv tamamlama ve Strateji sekmesi ayarı ---


def test_chart_display_config_defaults_200_and_corrupt_kv_fallback(ap):
    engine, db, _, _ = ap
    assert engine.chart_cfg.candle_count == 200

    db.set_kv("chart_display_config", "{bozuk json")
    engine._load_config()
    assert engine.chart_cfg.candle_count == 200


def test_update_all_timeframes_fetches_200_and_prepends_biquote_archive(monkeypatch, tmp_path):
    import src.ingestion.live_feed as lf

    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    arch_dir = tmp_path / "biquote" / "EURUSD" / "5m"
    arch_dir.mkdir(parents=True)

    base = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    rows = [
        {
            "ts": base + timedelta(minutes=5 * i),
            "open": 1.08 + i * 0.0001,
            "high": 1.0805 + i * 0.0001,
            "low": 1.0795 + i * 0.0001,
            "close": 1.0802 + i * 0.0001,
            "volume": 50.0,
        }
        for i in range(120)
    ]
    pl.DataFrame(rows).with_columns(pl.col("ts").dt.cast_time_unit("ms")).write_parquet(arch_dir / "2026-12.parquet")

    live_start = base + timedelta(hours=10)
    seen_limits = []

    def fake_fetch_bars(sym, tf, limit=50, closed_only=False):
        seen_limits.append((sym, tf, limit))
        if tf == TimeFrame.M15:
            return [
                OHLCVBar(
                    symbol=sym, timeframe=tf, timestamp=live_start + timedelta(minutes=15 * j),
                    open=1.09, high=1.091, low=1.089, close=1.0905, volume=100.0, is_open=(j == 192),
                )
                for j in range(193)
            ]
        return [
            OHLCVBar(
                symbol=sym, timeframe=tf, timestamp=live_start + timedelta(hours=j),
                open=1.09, high=1.091, low=1.089, close=1.0905, volume=100.0, is_open=False,
            )
            for j in range(30)
        ]

    monkeypatch.setattr(lf, "fetch_biquote_bars", fake_fetch_bars)
    engine = lf.LiveMarketEngine(primary_symbol="EURUSD")
    assert engine.chart_candle_limit == 200
    asyncio.run(engine.update_all_timeframes())

    eur_limits = [lim for sym, _, lim in seen_limits if sym == "EURUSD"]
    assert eur_limits == [200, 200, 200]
    assert len(engine.cached_bars[TimeFrame.M15]) == 200
    assert engine.cached_bars[TimeFrame.M15][0].timestamp < live_start


def test_chart_config_api_updates_live_engine_and_persists(monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import routes
    from src.api.main import app

    called = []

    async def fake_update():
        called.append(routes.live_engine.chart_candle_limit)

    monkeypatch.setattr(routes.live_engine, "update_all_timeframes", fake_update)
    client = TestClient(app)

    r0 = client.get("/api/v1/market/chart-config")
    assert r0.status_code == 200
    assert r0.json()["candle_count"] == 200

    r_bad = client.put("/api/v1/market/chart-config", json={"candle_count": 10})
    assert r_bad.status_code == 422

    r_ok = client.put("/api/v1/market/chart-config", json={"candle_count": 320})
    assert r_ok.status_code == 200
    assert r_ok.json()["config"]["candle_count"] == 320
    assert routes.live_engine.chart_candle_limit == 320
    assert called == [320]

    routes.autopilot_engine._load_config()
    assert routes.autopilot_engine.chart_cfg.candle_count == 320


def test_system_settings_page_has_chart_candle_count_accordion():
    html = Path("ui/index.html").read_text(encoding="utf-8")
    assert "strat-acc-chart" not in html
    assert re.search(r'id="acc-chart-body"[^>]*class="[^"]*\bhidden\b[^"]*"', html)
    assert 'id="acc-chart-chevron"' in html
    assert 'id="chart-candle-count"' in html
    assert 'id="chart-cfg-badge"' in html
    assert "function loadChartDisplayConfig" in html
    assert "function saveChartDisplayConfig" in html
    assert "'acc-chart'" in html
    sys_html = re.search(r'<section id="settings-page-system".*?</section><!-- /#settings-page-system -->', html, re.DOTALL).group(0)
    assert 'id="chart-candle-count"' in sys_html
    assert html.count("<div") == html.count("</div>")
