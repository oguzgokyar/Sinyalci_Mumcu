"""Sinyaller sayfası backend modülleri ve API uç noktaları için TDD testleri."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import polars as pl
import pytest
from fastapi.testclient import TestClient

import src.api.routes as routes
import src.ingestion.live_feed as live_feed
from src.api.main import create_app
from src.common.types import OHLCVBar, TimeFrame
from src.execution.autopilot_engine import AutopilotEngine
from src.smc import sweep_reversal as sr
from src.storage.db_manager import DatabaseManager


def _make_sweep_bars(symbol: str = "EURUSD", base_ts: Optional[datetime] = None):
    """Kapanmış H1 mumlarında geçerli bir BULL Sweep+CHoCH+FVG kurulumu üretir."""
    t0 = base_ts or datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(36):
        ts = t0 + timedelta(hours=i)
        o = h = l = c = 1.1000
        if i < 18:
            o, h, l, c = 1.1010, 1.1020, 1.1000, 1.1010
        elif i == 18:
            o, h, l, c = 1.1010, 1.1020, 1.0990, 1.1000
        elif i == 19:
            o, h, l, c = 1.1000, 1.1015, 1.0985, 1.0995  # Swing L candidate @ 1.0985
        elif i in (20, 21):
            o, h, l, c = 1.0995, 1.1025, 1.0990, 1.1020
        elif i == 25:
            o, h, l, c = 1.1015, 1.1040, 1.1010, 1.1020  # Swing H @ 1.1040 (CHoCH hedefi)
        elif 26 <= i < 32:
            o, h, l, c = 1.1015, 1.1025, 1.1000, 1.1005
        elif i == 32:
            # Sweep of 1.0985: fitil 1.0970, kapanış 1.0992 (> 1.0985)
            o, h, l, c = 1.1000, 1.1005, 1.0970, 1.0992
        elif i == 33:
            # FVG mum 1 (high=1.1005)
            o, h, l, c = 1.0992, 1.1005, 1.0990, 1.1002
        elif i == 34:
            # FVG mum 2 (güçlü yükseliş gövdesi)
            o, h, l, c = 1.1002, 1.1038, 1.1000, 1.1035
        elif i == 35:
            # FVG mum 3 & CHoCH kapanışı (> 1.1040), low=1.1025 > bar[33].high=1.1005
            o, h, l, c = 1.1035, 1.1055, 1.1025, 1.1050
        bars.append(
            OHLCVBar(
                symbol=symbol,
                timeframe=TimeFrame.H1,
                timestamp=ts,
                open=o,
                high=h,
                low=l,
                close=c,
                volume=100.0,
                is_open=False,
            )
        )
    prefix = [
        OHLCVBar(
            symbol=symbol,
            timeframe=TimeFrame.H1,
            timestamp=t0 - timedelta(hours=8 - j),
            open=1.1010,
            high=1.1020,
            low=1.1000,
            close=1.1010,
            volume=100.0,
            is_open=False,
        )
        for j in range(8)
    ]
    return prefix + bars


def test_sweep_anatomy_reconstructs_exact_coordinates_without_modifying_core():
    from src.smc import sweep_anatomy as sa
    bars = _make_sweep_bars("EURUSD")
    p = sr.Params(r_min_atr=1.0, r_max_atr=6.0)
    setup = sr.find_setup(bars, p)
    assert setup is not None

    geom = sa.extract_sweep_geometry(bars, params=p, entry_mode="confirm", live_price=1.1050, symbol="EURUSD")
    assert geom is not None
    assert geom["strategy_core"] == "sweep_reversal"
    assert geom["direction"] == "BUY"
    assert geom["swept_level"] == pytest.approx(1.0985)
    assert geom["sweep_extreme"] == pytest.approx(1.0970)
    assert geom["choch_level"] == pytest.approx(1.1040)
    assert geom["fvg_bottom"] == pytest.approx(1.1005)
    assert geom["fvg_top"] == pytest.approx(1.1025)
    assert geom["swept_swing_time"] is not None
    assert geom["choch_ref_time"] is not None
    assert geom["choch_time"] is not None
    assert geom["fvg_start_time"] is not None
    assert geom["fvg_end_time"] is not None
    assert geom["structural_sl"] == pytest.approx(round(setup.sl, 5))


def test_diagnostics_detects_mfe_mae_retest_and_liquidity_barrier():
    from src.smc import sweep_anatomy as sa
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    bars_after = [
        OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=1),
                 open=1.1050, high=1.1085, low=1.1020, close=1.1070, volume=100.0),
        OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=2),
                 open=1.1070, high=1.1072, low=1.1025, close=1.1028, volume=100.0),
    ]
    diag = sa.evaluate_signal_diagnostics(
        bars_after,
        direction="BUY",
        entry_price=1.1050,
        sl=1.1030,
        tp1=1.1090,
        atr14=0.0018,
        geometry={"fvg_bottom": 1.1005, "fvg_top": 1.1025},
        barrier={"kind": "BSL", "price": 1.1076},
        signal_status="EXECUTED",
        trade_status="CLOSED",
        pnl=-500.0,
    )
    assert diag["mfe_r"] == pytest.approx(1.75)
    assert diag["mae_r"] == pytest.approx(1.5)
    assert diag["fvg_retested"] is True
    assert diag["barrier_r"] == pytest.approx(1.3)
    codes = {t["code"] for t in diag["tags"]}
    assert "LIQUIDITY_BARRIER" in codes
    assert "MFE_REVERSAL" in codes


def test_live_radar_inspects_bsl_ssl_and_pending_sweep():
    from src.smc import sweep_anatomy as sa
    bars = _make_sweep_bars("EURUSD")
    pre_choch = bars[:-2]
    res = sa.inspect_live_radar_structure(pre_choch, live_price=1.1000, symbol="EURUSD")
    assert res["has_data"] is True
    assert res["nearest_bsl"] is not None
    assert res["pending_sweep"] is not None
    assert res["pending_sweep"]["direction"] == "BUY"
    assert res["pending_sweep"]["needed_choch_level"] == pytest.approx(1.1040)


@pytest.fixture
def sig_api(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path / "market"))
    prices = {"EURUSD": 1.1052, "NAS100": 27500.0, "XAUUSD": 3650.0, "GBPUSD": 1.2700, "USDJPY": 150.0}
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    monkeypatch.setattr(live_feed, "fetch_biquote_bars", lambda *a, **k: [])
    monkeypatch.setattr("src.execution.signals_view_service.fetch_biquote_bars", lambda *a, **k: [])

    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    engine = AutopilotEngine(db=db, screener=routes.screener_engine)
    engine.live_engine = None
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: None)
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)
    monkeypatch.setattr(routes, "live_engine", None)
    return TestClient(create_app()), db, engine, tmp_path / "market"


def test_signals_feed_filters_meaningful_vs_all_and_merges_open_orders(sig_api):
    client, db, engine, _ = sig_api
    # 1. Legacy EXPIRED (varsayılan anlamlı geçmişte görünmemeli)
    s_leg_exp = db.record_signal(
        symbol="XAUUSD", direction="BUY", entry_price=3650.0, stop_loss=3644.0,
        take_profit_1=3662.0, take_profit_2=3674.0, score=80,
        reason="Fiyat 50 SMA üstünde (Boğa Trendi); H1 Boğa Order Block (3640-3648) test edildi",
        signal_uid="#SIG-XAU-2611-EXP1",
    )
    db.expire_signal(s_leg_exp, "PRICE_DRIFT")

    # 2. Legacy EXECUTED (varsayılan anlamlı geçmişte görünmeli)
    db.record_signal(
        symbol="GBPUSD", direction="SELL", entry_price=1.2700, stop_loss=1.2720,
        take_profit_1=1.2660, take_profit_2=1.2620, score=85,
        reason="Fiyat 50 SMA altında (Ayı Trendi); H1 Ayı Order Block (1.2710-1.2730) test edildi",
        signal_uid="#SIG-GBP-2611-LEX1",
    )
    s_leg_exec = db.get_signals(limit=5)[0]["id"]
    db.update_signal_status(s_leg_exec, "EXECUTED")

    # 3. SMC Sweep+CHoCH CANCELLED (varsayılan anlamlı geçmişte görünmeli)
    s_smc_can = db.record_signal(
        symbol="EURUSD", direction="BUY", entry_price=1.1050, stop_loss=1.1030,
        take_profit_1=1.1090, take_profit_2=1.1130, score=85,
        reason="Sweep+CHoCH BUY (confirm)", signal_uid="#SIG-EUR-2612-CAN1",
    )
    db.update_signal_status(s_smc_can, "CANCELLED")

    # 4. Açık emir (USTEC -> NAS100 alias eşleşmesi)
    s_open = db.record_signal(
        symbol="NAS100", direction="BUY", entry_price=27400.0, stop_loss=27200.0,
        take_profit_1=27800.0, take_profit_2=28200.0, score=85,
        reason="Sweep+CHoCH BUY (confirm)", signal_uid="#SIG-NAS-2612-OPN1",
        zone_key="NAS100|BUY|2026-12-03T10:00:00+00:00|27350|27300",
    )
    db.record_trade(
        symbol="USTEC", direction="BUY", entry_price=27400.0, stop_loss=27200.0,
        take_profit=27800.0, lot_size=0.5, signal_uid="#SIG-NAS-2612-OPN1",
    )
    db.update_signal_status(s_open, "EXECUTED")

    feed_m = client.get("/api/v1/signals-view/feed?filter_mode=meaningful").json()
    assert feed_m["counts"]["open_orders"] == 1
    assert feed_m["open_orders"][0]["symbol"] == "NAS100"
    assert feed_m["counts"]["meaningful_history"] == 2
    assert feed_m["counts"]["all_history"] == 3
    uids = {x["signal_uid"] for x in feed_m["history_signals"]}
    assert uids == {"#SIG-GBP-2611-LEX1", "#SIG-EUR-2612-CAN1"}

    feed_smc = client.get("/api/v1/signals-view/feed?filter_mode=smc").json()
    assert {x["signal_uid"] for x in feed_smc["history_signals"]} == {"#SIG-EUR-2612-CAN1"}

    feed_all = client.get("/api/v1/signals-view/feed?filter_mode=all").json()
    assert len(feed_all["history_signals"]) == 3


def test_signal_chart_detail_uses_biquote_without_cross_feed(sig_api):
    client, db, engine, mdir = sig_api
    bars = _make_sweep_bars("EURUSD", base_ts=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc))
    p_dir = mdir / "biquote" / "EURUSD" / "1h"
    p_dir.mkdir(parents=True, exist_ok=True)
    pl.DataFrame({
        "ts": [b.timestamp for b in bars],
        "open": [b.open for b in bars],
        "high": [b.high for b in bars],
        "low": [b.low for b in bars],
        "close": [b.close for b in bars],
        "volume": [b.volume for b in bars],
    }).write_parquet(p_dir / "2026-12.parquet")

    sig_dt = bars[-1].timestamp + timedelta(hours=1, seconds=15)
    db.record_signal(
        symbol="EURUSD", direction="BUY", entry_price=1.1050, stop_loss=1.1025,
        take_profit_1=1.1100, take_profit_2=1.1150, score=85,
        reason="Sweep+CHoCH BUY (confirm)", signal_uid="#SIG-EUR-2612-TEST",
        zone_key="EURUSD|BUY|2026-12-02T08:00:00+00:00|1.1025|1.1005",
    )
    sid = db.get_signals(limit=1)[0]["id"]
    import sqlite3
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE signals SET created_at = ? WHERE id = ?", (sig_dt.isoformat(), sid))
        conn.commit()

    detail = client.get(f"/api/v1/signals-view/signal/{sid}?tf=H1").json()
    assert detail["has_candles"] is True
    assert detail["candle_source"] == "biquote"
    assert len(detail["candles"]) >= 40
    assert detail["structure"]["strategy_core"] == "sweep_reversal"
    assert detail["structure"]["swept_level"] == pytest.approx(1.0985)
    assert detail["structure"]["choch_level"] == pytest.approx(1.1040)

    # Arşiv olmayan eski sinyal için hata fırlatmaz, dürüstçe has_candles=False döner
    sid_old = db.record_signal(
        symbol="XAUUSD", direction="BUY", entry_price=3650.0, stop_loss=3644.0,
        take_profit_1=3662.0, take_profit_2=3674.0, score=80,
        reason="Fiyat 50 SMA üstünde (Boğa Trendi); H1 Boğa Order Block (3640.0-3648.0) test edildi",
        signal_uid="#SIG-XAU-OLD",
    )
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE signals SET created_at = '2026-11-24T14:00:00+00:00' WHERE id = ?", (sid_old,))
        conn.commit()
    old_detail = client.get(f"/api/v1/signals-view/signal/{sid_old}?tf=H1").json()
    assert old_detail["has_candles"] is False
    assert old_detail["candle_notice"]
    assert old_detail["structure"]["strategy_core"] == "legacy"


def test_live_chart_endpoint_prefers_memory_cache_and_zero_extra_fetch(sig_api, monkeypatch):
    client, db, engine, _ = sig_api
    bars = _make_sweep_bars("EURUSD", base_ts=datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=50))
    engine.screener.last_bars["EURUSD"] = bars

    def _boom(*a, **k):
        raise AssertionError("Bellekte mum varken Biquote REST çağrılmamalı!")

    monkeypatch.setattr("src.execution.signals_view_service.fetch_biquote_bars", _boom)
    res = client.get("/api/v1/signals-view/live/EURUSD?tf=H1")
    assert res.status_code == 200
    d = res.json()
    assert d["has_candles"] is True
    assert d["kind"] == "live_radar"
    assert d["radar"]["has_data"] is True
