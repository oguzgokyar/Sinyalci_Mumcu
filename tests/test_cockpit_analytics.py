import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers_ap import open_trade
from src.common.types import OHLCVBar, TimeFrame

UTC = timezone.utc


def _closed(db, pnl, exit_dt, symbol="XAUUSD", entry=2650.0, sl=2640.0, tp=2670.0, lot=0.5, reason=None, entry_dt=None):
    tid = open_trade(db, symbol=symbol, entry=entry, sl=sl, tp=tp, lot=lot)
    reason = reason or ("TP1_HIT" if pnl > 0 else "SL_HIT")
    db.close_trade(tid, exit_price=tp if pnl > 0 else sl, pnl=pnl, exit_reason=reason)
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute(
            "UPDATE trades SET exit_time=?, entry_time=? WHERE id=?",
            (exit_dt.isoformat(), (entry_dt or exit_dt - timedelta(hours=4)).isoformat(), tid),
        )
        conn.commit()
    return tid


def test_db_opened_trades_and_signals_between(ap):
    _, db, _, _ = ap
    t0 = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
    tid = open_trade(db, symbol="EURUSD")
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE trades SET entry_time=? WHERE id=?", (t0.isoformat(), tid))
        conn.commit()
    sig_id = db.record_signal("EURUSD", "BUY", 1.10, 1.095, 1.11, 1.12, 85, "Sweep+CHoCH", signal_uid="#SIG-EUR-T1")
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE signals SET created_at=? WHERE id=?", (t0.isoformat(), sig_id))
        conn.commit()

    start_iso = datetime(2026, 11, 30, 0, 0, tzinfo=UTC).isoformat()
    end_iso = datetime(2026, 12, 1, 0, 0, tzinfo=UTC).isoformat()
    assert len(db.get_trades_opened_between(start_iso, end_iso)) == 1
    assert len(db.get_signals_between(start_iso, end_iso)) == 1


def _make_bars(symbol="XAUUSD", count=60):
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(hours=count + 1)
    bars = []
    px = 2650.0
    for i in range(count):
        ts = start + timedelta(hours=i)
        delta = 2.5 if (i % 8) < 4 else -2.2
        op = px
        cl = op + delta
        hi = max(op, cl) + 1.5
        lo = min(op, cl) - 1.5
        bars.append(OHLCVBar(symbol=symbol, timeframe=TimeFrame.H1, timestamp=ts, open=op, high=hi, low=lo, close=cl, volume=100.0))
        px = cl
    return bars


def test_build_cockpit_analytics_aggregates_autopsy_and_diagnosis(ap):
    from src.execution.cockpit_analytics import build_cockpit_analytics

    engine, db, screener, prices = ap
    engine.circuit_cfg = engine.circuit_cfg.model_copy(update={"day_boundary": "tsi"})
    bars = _make_bars("XAUUSD", 60)
    screener.last_bars = {"XAUUSD": bars}
    prices["XAUUSD"] = bars[-1].close

    d = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
    _closed(db, 1000.0, d, symbol="XAUUSD", entry=2650.0, sl=2640.0, tp=2670.0, lot=0.5, reason="TP1_HIT", entry_dt=d - timedelta(hours=5))
    _closed(db, -500.0, d + timedelta(hours=1), symbol="XAUUSD", entry=2660.0, sl=2650.0, tp=2680.0, lot=0.5, reason="SL_HIT", entry_dt=d - timedelta(hours=1))
    sig_id = db.record_signal("XAUUSD", "BUY", 2650.0, 2640.0, 2670.0, 2690.0, 85, "Sweep+CHoCH", signal_uid="#SIG-XAU-1")
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE signals SET created_at=? WHERE id=?", (d.isoformat(), sig_id))
        conn.commit()
    db.expire_signal(sig_id, "PRICE_DRIFT")

    res_hist = build_cockpit_analytics(engine, day="2026-11-30", symbol="XAUUSD")
    assert res_hist["day_autopsy"]["overall"]["realized_net"] == pytest.approx(500.0)
    assert res_hist["day_autopsy"]["symbol_summary"]["trades_closed"] == 2
    assert res_hist["day_autopsy"]["trades"][0]["r_multiple"] == pytest.approx(2.0)
    assert res_hist["day_autopsy"]["trades"][0]["hold_hours"] == pytest.approx(5.0)
    assert res_hist["expectancy_profile"]["baseline_run35"]["trades_count"] == 424

    res_today = build_cockpit_analytics(engine, symbol="XAUUSD")
    assert res_today["signal_diagnosis"]["has_data"] is True
    assert len(res_today["signal_diagnosis"]["steps"]) == 4
    assert res_today["signal_diagnosis"]["nearest_bsl"] is not None or res_today["signal_diagnosis"]["nearest_ssl"] is not None
    assert res_today["market_character"]["has_data"] is True
    assert 0.0 <= res_today["market_character"]["efficiency_24h"] <= 1.0
    assert 0.0 <= res_today["market_character"]["range_pos_pct"] <= 100.0


def test_cockpit_analytics_api_bounds_alias_and_validation(ap, monkeypatch):
    import src.api.routes as routes
    from src.api.main import create_app

    engine, db, _, _ = ap
    engine.circuit_cfg = engine.circuit_cfg.model_copy(update={"day_boundary": "tsi"})
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)

    d = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    _closed(db, 150.0, d, symbol="NAS100", entry=21000.0, sl=20950.0, tp=21100.0, lot=1.0)

    client = TestClient(create_app())
    r = client.get("/api/v1/cockpit/analytics", params={"day": "2026-11-29", "symbol": "USTEC"})
    assert r.status_code == 200
    assert r.json()["symbol"] == "NAS100"
    assert r.json()["day_autopsy"]["symbol_summary"]["realized_net"] == pytest.approx(150.0)
    assert r.json()["can_go_next"] is True

    r_today = client.get("/api/v1/cockpit/analytics", params={"symbol": "EURUSD"})
    assert r_today.status_code == 200
    assert r_today.json()["can_go_next"] is False
    assert r_today.json()["next_day"] is None

    assert client.get("/api/v1/cockpit/analytics", params={"day": "not-a-date"}).status_code == 422


def test_cockpit_subtabs_preserve_metric_cards_and_chart_resize():
    html = Path("ui/index.html").read_text(encoding="utf-8")
    js = Path("ui/cockpit_analytics.js").read_text(encoding="utf-8")

    mc_block = html.split("<!-- Metric Cards -->", 1)[1].split("<!-- Kokpit Alt Sekmeleri -->", 1)[0]
    assert 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3' in mc_block
    for req_id in ("card-symbol", "score-badge", "smt-badge", "calendar-guard"):
        assert f'id="{req_id}"' in mc_block

    for req_id in (
        "cockpit-subtabs",
        "ck-subtab-btn-live",
        "ck-subtab-btn-analytics",
        "cockpit-subtab-live",
        "cockpit-subtab-analytics",
        "ck-an-symbol",
        "ck-an-prev-btn",
        "ck-an-date-picker",
        "ck-an-next-btn",
        "ck-an-today-btn",
        "ck-an-diagnosis-body",
        "ck-an-market-body",
        "ck-an-expectancy-body",
        "ck-an-autopsy-body",
    ):
        assert f'id="{req_id}"' in html, req_id

    assert "Canlı Durum" in html and "Analizler" in html
    assert '<script src="/static/cockpit_analytics.js"></script>' in html
    assert "activeCockpitSubtab === 'live'" in html
    assert "function switchCockpitSubtab" in js
    assert "/api/v1/cockpit/analytics" in js
    assert html.count("<div") == html.count("</div>")



