"""Task 4 & 6 TDD: Salt-okunur Backtest Haber/Seans Context Servisi ve API testleri."""
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient


def _make_sample_bt_env(tmp_path, monkeypatch):
    bt_db = tmp_path / "bt.duckdb"
    mkt_dir = tmp_path / "market"
    cal_dir = tmp_path / "cal_history"
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(bt_db))
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(mkt_dir))
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(cal_dir))

    from src.backtest.registry import Registry
    from src.backtest.spec import RunSpec

    reg = Registry()
    cfg_json = json.dumps({
        "strategy_core": "sweep_reversal",
        "entry_mode": "confirm",
        "sl_mode": "structural",
        "lot_mode": "risk_pct",
        "r_min_atr": 1.0,
        "r_max_atr": 4.5,
        "closed_only": True,
    })
    spec = RunSpec(
        name="E19",
        arm="A",
        symbols=["EURUSD", "NAS100"],
        start="2024-03-01",
        end="2024-03-20",
        kv={"chain_experiment_config": cfg_json},
    )
    trades = [
        # 1. Haber penceresinde giriş (-5dk) ve kâr (+2R)
        {
            "id": 1, "signal_uid": "BT-1", "symbol": "EURUSD", "direction": "BUY",
            "status": "CLOSED", "entry_price": 1.09000, "stop_loss": 1.08800,
            "take_profit": 1.09400, "exit_price": 1.09400, "exit_reason": "TP1_HIT",
            "pnl": 990.0, "r_gross": 2.0, "r_net": 1.98, "r_flip_sim": -1.0,
            "lot_size": 0.50,
            "entry_time": "2024-03-08T13:25:00+00:00",
            "exit_time": "2024-03-08T16:00:00+00:00",
        },
        # 2. Başabaş (r_net == 0.0), haber dışı
        {
            "id": 2, "signal_uid": "BT-2", "symbol": "EURUSD", "direction": "SELL",
            "status": "CLOSED", "entry_price": 1.09200, "stop_loss": 1.09400,
            "take_profit": 1.08800, "exit_price": 1.09200, "exit_reason": "BE_EXIT",
            "pnl": 0.0, "r_gross": 0.0, "r_net": 0.0, "r_flip_sim": 0.0,
            "lot_size": 0.45,
            "entry_time": "2024-03-05T10:00:00+00:00",
            "exit_time": "2024-03-05T12:00:00+00:00",
        },
        # 3. Saatler önce açılmış, haber anında SL olan zarar işlemi
        {
            "id": 3, "signal_uid": "BT-3", "symbol": "NAS100", "direction": "BUY",
            "status": "CLOSED", "entry_price": 18100.0, "stop_loss": 18000.0,
            "take_profit": 18300.0, "exit_price": 18000.0, "exit_reason": "SL_HIT",
            "pnl": -505.0, "r_gross": -1.0, "r_net": -1.01, "r_flip_sim": 1.99,
            "lot_size": 0.12,
            "entry_time": "2024-03-08T08:00:00+00:00",
            "exit_time": "2024-03-08T13:32:00+00:00",
        },
        # 4. Dönem sonu OPEN işlem (win_rate hesabına girmemeli)
        {
            "id": 4, "signal_uid": "BT-4", "symbol": "EURUSD", "direction": "BUY",
            "status": "OPEN", "entry_price": 1.09100, "stop_loss": 1.08900,
            "take_profit": 1.09500, "exit_price": None, "exit_reason": None,
            "pnl": None, "r_gross": None, "r_net": None, "r_flip_sim": None,
            "lot_size": 0.48,
            "entry_time": "2024-03-19T18:00:00+00:00",
            "exit_time": None,
        },
    ]
    run_id = reg.save_run(
        spec,
        {"net": {"n": 3, "win_rate": 33.33, "expectancy_r": 0.323, "total_r": 0.97}},
        trades,
        [],
        "testsha",
        "testdhash",
        extra={"kv": {"chain_experiment_config": cfg_json}},
    )
    return reg, run_id, bt_db, cal_dir


def _seed_calendar(cal_dir: Path, *, version: str = "v1", start_day: str = "2024-03-01", end_day: str = "2024-03-15"):
    from src.backtest.event_context.providers import TradingViewCalendarProvider
    from src.backtest.event_context.store import run_import

    def fake_fetch(s_dt, e_dt, countries):
        rows = []
        nfp_dt = datetime(2024, 3, 8, 13, 30, tzinfo=timezone.utc)
        if s_dt <= nfp_dt < e_dt:
            rows.extend([
                {
                    "id": "nfp-1", "title": "Non Farm Payrolls", "country": "US",
                    "currency": "USD", "importance": 1, "date": "2024-03-08T13:30:00.000Z",
                },
                {
                    "id": "unemp-2", "title": "Unemployment Rate", "country": "US",
                    "currency": "USD", "importance": 1, "date": "2024-03-08T13:30:00.000Z",
                },
            ])
        return rows

    prov = TradingViewCalendarProvider(fetch_fn=fake_fetch)
    s_dt = datetime.fromisoformat(start_day).replace(tzinfo=timezone.utc)
    e_dt = datetime.fromisoformat(end_day).replace(tzinfo=timezone.utc)
    run_import(
        provider=prov,
        start_dt=s_dt,
        end_dt=e_dt,
        symbols=["EURUSD", "NAS100"],
        dataset_version=version,
        chunk_days=7,
        base_dir=cal_dir,
    )


def test_context_disabled_performs_no_io(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.execution import backtest_context_service as ctx_svc
    from src.execution import backtest_view_service as bt_svc

    bt_svc.clear_caches()
    called = []
    monkeypatch.setattr(ctx_svc, "build_trade_market_context", lambda *a, **k: called.append(1) or {})

    # M1 yokken hızlıca dönecek (Sıfır fallback); include_context=False (varsayılan) context servisini ÇAĞIRMAZ
    detail = bt_svc.build_backtest_trade_detail(reg, run_id, 1, tf="H1")
    assert detail is not None
    assert "market_context" not in detail
    assert called == []


def test_startup_does_not_load_history(tmp_path, monkeypatch):
    _, _, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.api.main import create_app
    from src.backtest.event_context import store

    opened = []
    orig_open = store.open_readonly_sqlite
    monkeypatch.setattr(store, "open_readonly_sqlite", lambda *a, **k: opened.append(1) or orig_open(*a, **k))

    app = create_app()
    assert app is not None
    assert opened == []


def test_query_uses_currency_time_index(tmp_path, monkeypatch):
    _, _, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.backtest.event_context.store import open_readonly_sqlite

    conn = open_readonly_sqlite(base_dir=cal_dir)
    assert conn is not None
    try:
        plan = conn.execute(
            "EXPLAIN QUERY PLAN SELECT event_id FROM events "
            "WHERE currency IN ('USD','EUR') AND scheduled_ts IS NOT NULL "
            "AND scheduled_ts >= 1709800000 AND scheduled_ts <= 1709950000"
        ).fetchall()
        plan_text = " ".join(str(r[3]) for r in plan)
        assert "idx_events_currency_time" in plan_text
    finally:
        conn.close()


def test_context_query_bounded_and_paginated(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.api.main import create_app

    client = TestClient(create_app())
    # Çok geniş (ör. 180 günlük) keyfi pencere isteği sınırlanmalı veya 400 dönmeli
    s_far = int(datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp())
    e_far = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
    r_bad = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/trades/1/context?start={s_far}&end={e_far}")
    assert r_bad.status_code == 400

    # Geçerli sınırlı aralık 200 döner
    s_ok = int(datetime(2024, 3, 7, tzinfo=timezone.utc).timestamp())
    e_ok = int(datetime(2024, 3, 9, tzinfo=timezone.utc).timestamp())
    r_ok = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/trades/1/context?start={s_ok}&end={e_ok}")
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert len(body["events"]) == 2


def test_summary_requires_explicit_request(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.api.main import create_app

    client = TestClient(create_app())
    # Liste veya summary GET kendiliğinden toplu analiz BAŞLATMAZ
    r_trades = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/trades")
    assert r_trades.status_code == 200

    r_sum = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/context-summary")
    assert r_sum.status_code == 200
    assert r_sum.json()["analyzed"] is False


def test_only_one_bulk_job(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.execution import backtest_context_service as ctx_svc
    from src.api.main import create_app

    # Aktif lock dosyası varken ikinci toplu analiz 409 dönmeli
    lock_file = ctx_svc.bulk_job_lock_path()
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    lock_file.write_text(json.dumps({"run_id": run_id, "pid": 999999, "alive_test": True}), encoding="utf-8")
    monkeypatch.setattr(ctx_svc, "_is_bulk_job_active", lambda *_a, **_k: True)

    client = TestClient(create_app())
    r = client.post(f"/api/v1/signals-view/bt/runs/{run_id}/context-summary/analyze")
    assert r.status_code == 409


def test_summary_worker_exits(tmp_path, monkeypatch):
    _, run_id, bt_db, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    env = {
        "PYTHONPATH": ".",
        "SINYALCI_BT_DUCKDB": str(bt_db),
        "SINYALCI_CALENDAR_HISTORY_DIR": str(cal_dir),
        "PATH": "/usr/bin:/bin",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "src.execution.backtest_context_service", "--run-id", str(run_id)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["analyzed"] is True
    assert out["total_trades"] == 4


def test_missing_dataset_keeps_candles_and_geometry(tmp_path, monkeypatch):
    reg, run_id, _, _ = _make_sample_bt_env(tmp_path, monkeypatch)
    from src.api.main import create_app

    client = TestClient(create_app())
    r = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/trades/1?tf=H1&include_context=true")
    assert r.status_code == 200
    body = r.json()
    assert body["levels"]["entry"] == 1.09
    assert body["market_context"]["coverage"]["status"] == "UNKNOWN"
    assert body["market_context"]["trade_exposure"]["entry_news_state"] == "UNKNOWN"


def test_dataset_update_invalidates_summary_and_returns_new_version(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir, version="v1")

    from src.api.main import create_app

    client = TestClient(create_app())
    r1 = client.post(f"/api/v1/signals-view/bt/runs/{run_id}/context-summary/analyze?sync=true")
    assert r1.status_code == 200
    assert r1.json()["dataset_version"] == "v1"

    # Yeni dataset sürümü yayınlanınca eski summary dönmez, yeniden analiz ister
    _seed_calendar(cal_dir, version="v2")
    r_sum = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/context-summary")
    assert r_sum.status_code == 200
    assert r_sum.json()["analyzed"] is False
    assert r_sum.json()["active_dataset_version"] == "v2"


def test_filter_applied_before_pagination(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.api.main import create_app

    client = TestClient(create_app())
    assert client.post(f"/api/v1/signals-view/bt/runs/{run_id}/context-summary/analyze?sync=true").status_code == 200

    # entry_news filtresi limit=1 ile istendiğinde toplam filtreli sayı 1 (trade #1), sonra sayfalanmalı
    r = client.get(f"/api/v1/signals-view/bt/runs/{run_id}/trades?context_filter=entry_news&limit=1&offset=0")
    assert r.status_code == 200
    body = r.json()
    assert body["filtered_total"] == 1
    assert len(body["trades"]) == 1
    assert body["trades"][0]["trade_id"] == 1
    assert body["trades"][0]["lot_size"] == 0.50


def test_summary_does_not_recompute_m1_geometry(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.execution import backtest_context_service as ctx_svc
    from src.execution import backtest_view_service as bt_svc

    monkeypatch.setattr(bt_svc, "_load_mid_strict", lambda *a, **k: (_ for _ in ()).throw(AssertionError("M1 yüklenmemeli!")))
    res = ctx_svc.run_bulk_context_analysis(reg, run_id)
    assert res["analyzed"] is True
    assert res["total_trades"] == 4


def test_no_writes_to_live_db_or_backtest_duckdb(tmp_path, monkeypatch):
    reg, run_id, bt_db, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    _seed_calendar(cal_dir)

    from src.execution import backtest_context_service as ctx_svc

    before_mtime = bt_db.stat().st_mtime_ns
    before_trades = reg.get_run(run_id, with_trades=True)["trades"]

    ctx_svc.run_bulk_context_analysis(reg, run_id)
    after_trades = reg.get_run(run_id, with_trades=True)["trades"]
    assert after_trades == before_trades
    assert bt_db.stat().st_mtime_ns == before_mtime


def test_context_summary_uses_all_trades(tmp_path, monkeypatch):
    reg, run_id, _, cal_dir = _make_sample_bt_env(tmp_path, monkeypatch)
    # 2024-03-19 OPEN işlemi kapsama dışı kalsın → UNKNOWN
    _seed_calendar(cal_dir, start_day="2024-03-01", end_day="2024-03-15")

    from src.api.main import create_app

    client = TestClient(create_app())
    r = client.post(f"/api/v1/signals-view/bt/runs/{run_id}/context-summary/analyze?sync=true")
    assert r.status_code == 200
    body = r.json()
    assert body["total_trades"] == 4

    by_entry = {row["bucket"]: row for row in body["axes"]["entry"]}
    assert by_entry["IN_NEWS"]["n"] == 1
    assert by_entry["IN_NEWS"]["win_n"] == 1
    assert by_entry["OUTSIDE_NEWS"]["n"] == 2  # Trade #2 (BE) + Trade #3 (SL)
    assert by_entry["OUTSIDE_NEWS"]["breakeven_n"] == 1
    assert by_entry["OUTSIDE_NEWS"]["loss_n"] == 1
    assert by_entry["OUTSIDE_NEWS"]["win_rate"] == 0.0  # OPEN dahil değil, BE kazanç sayılmaz
    assert by_entry["UNKNOWN"]["n"] == 1  # Trade #4 (19 Mart kapsama dışı)
    assert by_entry["UNKNOWN"]["open_n"] == 1


def test_signals_history_feed_includes_lot_size(tmp_path, monkeypatch):
    from src.execution import signals_view_service as svc
    from src.storage.db_manager import DatabaseManager

    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    sig_id = db.record_signal(
        symbol="EURUSD", timeframe="H1", direction="BUY",
        entry_price=1.09, stop_loss=1.088, take_profit_1=1.094, take_profit_2=1.098,
        score=85, reason="Sweep+CHoCH", signal_uid="SIG-LOT-1",
    )
    db.update_signal_status(sig_id, "EXECUTED")
    tid = db.record_trade(
        symbol="EURUSD", direction="BUY", entry_price=1.09, stop_loss=1.088,
        take_profit=1.094, lot_size=0.77, fsm_state="IN_POSITION", signal_uid="SIG-LOT-1",
    )
    db.close_trade(tid, exit_price=1.094, pnl=308.0, exit_reason="TP1_HIT")

    class _DummyScreener:
        cached_radar = {}

    class _DummyAp:
        screener = _DummyScreener()
        exp_cfg = None
        def get_live_positions(self): return []
        def get_watchlist(self): return ["EURUSD"]
        def get_realtime_price(self, s, **k): return 1.094

    feed = svc.build_signals_feed(db, _DummyAp(), filter_mode="all")
    hist = feed["history_signals"]
    assert len(hist) == 1
    assert hist[0]["trade"]["lot_size"] == 0.77
