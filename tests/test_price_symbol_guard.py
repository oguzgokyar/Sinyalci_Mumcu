# tests/test_price_symbol_guard.py — Faz A: ortak Kokpit sembolü değişirken yanlış sembolün fiyatı/barı sızmaz
"""
Yarış: update_fast_quote / update_all_timeframes REST'i beklerken (await to_thread) biri Kokpit'te
sembol değiştirirse, eski sembolün fiyatı yeni sembolün fast_current_price'ına ve mumlarına yazılıyordu;
get_realtime_price 2. katmanı bunu karar amaçlı çağrılarda da döndürüyordu (yanlış SL_HIT).
"""
import asyncio
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import src.ingestion.live_feed as lf
from src.common.types import OHLCVBar, TimeFrame
from src.execution.autopilot_engine import AutopilotEngine, evaluate_exit

PRICES = {"XAUUSD": 2650.0, "EURUSD": 1.0550}


def _bar(sym, tf, close):
    return OHLCVBar(symbol=sym, timeframe=tf, timestamp=datetime(2026, 12, 4, 20, tzinfo=timezone.utc),
                    open=close, high=close, low=close, close=close)


def _switch(le, sym):
    """routes.py /market/state ve /market/symbol ile aynı adımlar."""
    le.primary_symbol = sym
    le.fast_current_price = None
    le.cached_bars.clear()


def _gated_quote(monkeypatch, gate: threading.Event):
    def slow_quote(sym, retries=1):
        gate.wait(5)
        return PRICES[sym]
    monkeypatch.setattr(lf, "fetch_biquote_quote", slow_quote)


def _fake_autopilot(le):
    return SimpleNamespace(price_source=None, live_engine=le, screener=SimpleNamespace(cached_radar={}))


def test_symbol_switch_during_rest_quote_discards_price(monkeypatch):
    gate = threading.Event()
    _gated_quote(monkeypatch, gate)

    async def scenario():
        le = lf.LiveMarketEngine(primary_symbol="XAUUSD")
        task = asyncio.create_task(le.update_fast_quote())
        await asyncio.sleep(0.05)
        _switch(le, "EURUSD")
        gate.set()
        await task
        return le

    le = asyncio.run(scenario())
    assert le.primary_symbol == "EURUSD"
    assert le.fast_current_price is None, "XAUUSD fiyatı EURUSD'ye yazılmamalı"


def test_symbol_switch_during_rest_quote_does_not_touch_new_symbol_bars(monkeypatch):
    gate = threading.Event()
    _gated_quote(monkeypatch, gate)

    async def scenario():
        le = lf.LiveMarketEngine(primary_symbol="XAUUSD")
        task = asyncio.create_task(le.update_fast_quote())
        await asyncio.sleep(0.05)
        _switch(le, "EURUSD")
        le.cached_bars[TimeFrame.H1] = [_bar("EURUSD", TimeFrame.H1, 1.0550)]
        gate.set()
        await task
        return le

    le = asyncio.run(scenario())
    last = le.cached_bars[TimeFrame.H1][-1]
    assert (last.close, last.high, last.low) == (1.0550, 1.0550, 1.0550)


def test_layer2_requires_matching_symbol_tag(monkeypatch):
    monkeypatch.setattr(lf, "fetch_biquote_quote", lambda s, retries=1: None)
    le = lf.LiveMarketEngine(primary_symbol="EURUSD")
    le.fast_current_price = 2650.0          # etiketsiz/başka sembolün değeri
    le.fast_price_symbol = "XAUUSD"
    p = AutopilotEngine.get_realtime_price(_fake_autopilot(le), "EURUSD", fallback_price=None, allow_cache=False)
    assert p == 0.0


def test_layer2_still_used_when_symbol_matches(monkeypatch):
    monkeypatch.setattr(lf, "fetch_biquote_quote", lambda s, retries=1: None)
    le = lf.LiveMarketEngine(primary_symbol="EURUSD")
    le.fast_current_price = 1.0551
    le.fast_price_symbol = "EURUSD"
    p = AutopilotEngine.get_realtime_price(_fake_autopilot(le), "EURUSD", fallback_price=None, allow_cache=False)
    assert p == 1.0551


def test_layer2_alias_match(monkeypatch):
    monkeypatch.setattr(lf, "fetch_biquote_quote", lambda s, retries=1: None)
    le = lf.LiveMarketEngine(primary_symbol="NAS100")
    le.fast_current_price = 21000.0
    le.fast_price_symbol = "USTEC"
    p = AutopilotEngine.get_realtime_price(_fake_autopilot(le), "NAS100", fallback_price=None, allow_cache=False)
    assert p == 21000.0


def test_race_no_false_sl_hit(monkeypatch):
    """Uçtan uca: yarış sonrası açık EURUSD SELL yanlış fiyatla SL'den kapanmamalı."""
    gate = threading.Event()
    _gated_quote(monkeypatch, gate)

    async def scenario():
        le = lf.LiveMarketEngine(primary_symbol="XAUUSD")
        task = asyncio.create_task(le.update_fast_quote())
        await asyncio.sleep(0.05)
        _switch(le, "EURUSD")
        gate.set()
        await task
        return le

    le = asyncio.run(scenario())
    monkeypatch.setattr(lf, "fetch_biquote_quote", lambda s, retries=1: PRICES[s])
    p = AutopilotEngine.get_realtime_price(_fake_autopilot(le), "EURUSD", fallback_price=None, allow_cache=False)
    assert p == 1.0550
    assert evaluate_exit("SELL", 1.0600, 1.0450, p, "IN_POSITION") is None


def test_ws_tick_tags_symbol_and_switch_clears_tag():
    le = lf.LiveMarketEngine(primary_symbol="EURUSD")
    le.on_ws_tick({"symbol": "EURUSD", "mid": 1.0552, "bid": 1.0551, "spread_pips": 0.5})
    assert le.fast_current_price == 1.0552 and le.fast_price_symbol == "EURUSD"
    le.set_primary_symbol("XAUUSD")
    assert le.primary_symbol == "XAUUSD"
    assert le.fast_current_price is None and le.fast_price_symbol is None
    assert le.cached_bars == {}


def test_symbol_switch_during_bar_refresh_discards_bars(monkeypatch):
    gate = threading.Event()
    calls = []

    def slow_bars(sym, tf, limit=50, closed_only=False, retries=1):
        calls.append(sym)
        if len(calls) == 1:
            gate.wait(5)
        return [_bar(sym, tf, PRICES.get(sym, 1.0))]

    monkeypatch.setattr(lf, "fetch_biquote_bars", slow_bars)
    monkeypatch.setattr(lf, "_prepend_biquote_archive_bars", lambda s, tf, bars, n: bars)

    async def scenario():
        le = lf.LiveMarketEngine(primary_symbol="XAUUSD")
        task = asyncio.create_task(le.update_all_timeframes())
        await asyncio.sleep(0.05)
        _switch(le, "EURUSD")
        gate.set()
        await task
        return le

    le = asyncio.run(scenario())
    syms = {b.symbol for bars in le.cached_bars.values() for b in bars}
    assert "XAUUSD" not in syms, f"karışık barlar: {syms}"
