"""Sinyaller > Backtest (Sweep+CHoCH) görünümü ve doğruluk denetimi TDD testleri."""
import json
from datetime import datetime, timedelta, timezone

import polars as pl
import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.backtest.market import HistoricalMarket
from src.backtest.market_data import store
from src.backtest.registry import Registry
from src.backtest.runner import BacktestRunner, RunConfig
from src.backtest.spec import RunSpec


def _make_m1_from_h1_sweep():
    """Sweep+CHoCH+FVG kurulumu ve TP1_HIT üreten deterministik M1 BID veri seti.

    55 saatlik H1 senaryosu tanımlanır ve her saat 60 adet M1 mumuna açılır:
      i=27  -> Swing Low @ 1.0985
      i=33  -> Swing High @ 1.1040 (CHoCH referansı)
      i=40  -> 1.0985 seviyesinin süpürülmesi (Sweep)
      i=41..43 -> FVG bacağı + CHoCH kırılımı (> 1.1040)
      i=44+ -> TP1 (1:2R) hedefine yürüyüş
    """
    t0 = datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc)
    h1_specs = []
    for i in range(55):
        o, h, l, c = 1.1010, 1.1020, 1.1000, 1.1010
        if i == 26:
            o, h, l, c = 1.1010, 1.1020, 1.0990, 1.1000
        elif i == 27:
            o, h, l, c = 1.1000, 1.1015, 1.0985, 1.0995
        elif i in (28, 29):
            o, h, l, c = 1.0995, 1.1025, 1.0990, 1.1020
        elif i == 33:
            o, h, l, c = 1.1015, 1.1040, 1.1010, 1.1020
        elif 34 <= i < 40:
            o, h, l, c = 1.1015, 1.1025, 1.1000, 1.1005
        elif i == 40:
            o, h, l, c = 1.1000, 1.1005, 1.0970, 1.0992
        elif i == 41:
            o, h, l, c = 1.0992, 1.1005, 1.0990, 1.1002
        elif i == 42:
            o, h, l, c = 1.1002, 1.1038, 1.1000, 1.1035
        elif i == 43:
            o, h, l, c = 1.1035, 1.1055, 1.1025, 1.1050
        elif i == 44:
            o, h, l, c = 1.1050, 1.1095, 1.1040, 1.1090
        elif i >= 45:
            o, h, l, c = 1.1090, 1.1240, 1.1080, 1.1230
        h1_specs.append((t0 + timedelta(hours=i), o, h, l, c))

    ts, ro, rh, rl, rc = [], [], [], [], []
    for hr_ts, o, h, l, c in h1_specs:
        for m in range(60):
            if m == 0:
                mo, mh, ml, mc = o, max(o, c), min(o, c), o
            elif m == 15:
                mo, mh, ml, mc = o, max(o, l), l, (o + l) / 2
            elif m == 30:
                mo, mh, ml, mc = (o + h) / 2, h, min(o, h), h
            elif m == 59:
                mo, mh, ml, mc = (h + c) / 2, max(h, c), min(o, c), c
            else:
                mo = mh = ml = mc = (o + c) / 2
            ts.append(hr_ts + timedelta(minutes=m))
            ro.append(mo)
            rh.append(mh)
            rl.append(ml)
            rc.append(mc)

    df_bid = pl.DataFrame({
        "ts": pl.Series(ts).cast(pl.Datetime("ms", "UTC")),
        "open": [x - 0.00004 for x in ro],
        "high": [x - 0.00004 for x in rh],
        "low": [x - 0.00004 for x in rl],
        "close": [x - 0.00004 for x in rc],
        "volume": [10.0] * len(ts),
    })
    return t0, df_bid


@pytest.fixture
def bt_view_env(tmp_path, monkeypatch):
    # DİKKAT: paths.py `SINYALCI_BT_DUCKDB` okur (`SINYALCI_BACKTEST_DB` DEĞİL).
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path / "market"))
    from src.execution import backtest_view_service as bvs
    bvs.clear_caches()

    t0, df_bid = _make_m1_from_h1_sweep()
    store.write_month("EURUSD", "HDBID", 2026, 2, df_bid, mark_done=True)

    reg = Registry()

    # 1) Legacy koşu — B1 gereği listede ASLA görünmemeli
    spec_leg = RunSpec(name="BASE", arm="A", symbols=["EURUSD"],
                       start="2026-02-01", end="2026-02-03", cadence_min=0)
    reg.save_run(
        spec_leg,
        metrics={"net": {"n": 1, "win_rate": 0.0, "expectancy_r": -1.0, "total_r": -1.0}},
        trades=[{
            "id": 1, "signal_uid": "#BT-LEG-1", "symbol": "EURUSD", "direction": "BUY",
            "entry_price": 1.10, "stop_loss": 1.09, "take_profit": 1.12, "lot_size": 1.0,
            "status": "CLOSED", "entry_time": "2026-02-02T10:00:00+00:00",
            "exit_time": "2026-02-02T15:00:00+00:00", "exit_price": 1.09,
            "exit_reason": "SL_HIT", "pnl": -500.0, "r_net": -1.0, "r_gross": -1.0,
        }],
        blocked=[{"time": "2026-02-02T10:00:00+00:00", "symbol": "EURUSD", "reason": "ZONE_USED"}],
        git_commit="abc1234", data_hash="h1",
    )

    kv_sweep = {
        "chain_experiment_config": json.dumps({
            "strategy_core": "sweep_reversal",
            "entry_mode": "confirm",
            "sl_mode": "structural",
            "lot_mode": "risk_pct",
            "closed_only": True,
            "r_min_atr": 1.0,
            "r_max_atr": 6.0,
        }),
    }

    # Runner ile servis AYNI mid serisini okumalı -> load_mid() çıktısını besle (sıfır sapma)
    from src.backtest.loader import load_mid
    mkt = HistoricalMarket({"EURUSD": load_mid("EURUSD", t0, t0 + timedelta(hours=55))})
    run_start = t0 + timedelta(hours=43)
    run_end = t0 + timedelta(hours=54)
    res = BacktestRunner(mkt, RunConfig(
        symbols=["EURUSD"], start=run_start, end=run_end,
        cadence_min=5, kv=kv_sweep, include_forming=False,
    )).run()
    assert len(res.trades) >= 1, "Test kurulumu en az 1 Sweep+CHoCH işlemi açmalıdır"

    # 2) Sweep+CHoCH OOS koşusu
    spec_oos = RunSpec(
        name="E19", arm="A", description="Sweep+CHoCH OOS", symbols=["EURUSD"],
        start=run_start.isoformat(), end=run_end.isoformat(),
        cadence_min=5, include_forming=False, kv=kv_sweep,
    )
    rid_oos = reg.save_run(
        spec_oos,
        metrics={"net": {"n": len(res.trades), "win_rate": 100.0, "expectancy_r": 2.0, "total_r": 2.0},
                 "accounting": res.accounting},
        trades=res.trades, blocked=res.blocked, git_commit="def5678", data_hash="h2",
    )

    # 3) Kilitli dönem koşusu — B2 gereği holdout_locked=True olmalı
    spec_hold = RunSpec(
        name="E19", arm="B", description="Sweep+CHoCH Holdout", symbols=["EURUSD"],
        start="2026-08-01", end="2026-12-04", cadence_min=5,
        include_forming=False, unlock_holdout=True, kv=kv_sweep,
    )
    rid_hold = reg.save_run(
        spec_hold,
        metrics={"net": {"n": len(res.trades), "win_rate": 100.0, "expectancy_r": 2.0, "total_r": 2.0}},
        trades=res.trades, blocked=[], git_commit="def5678", data_hash="h3",
    )

    return TestClient(create_app()), reg, rid_oos, rid_hold


def test_bt_runs_lists_only_sweep_choch_and_marks_holdout_badge(bt_view_env):
    """B1 + B2: sadece Sweep+CHoCH koşuları, kilitli dönem rozetiyle."""
    client, _, rid_oos, rid_hold = bt_view_env
    res = client.get("/api/v1/signals-view/bt/runs")
    assert res.status_code == 200
    ids = {r["id"]: r for r in res.json()["runs"]}
    assert 1 not in ids, "Legacy BASE koşusu listede görünmemeli (B1)"
    assert ids[rid_oos]["holdout_locked"] is False
    assert ids[rid_hold]["holdout_locked"] is True
    assert ids[rid_oos]["cfg"]["entry_mode"] == "confirm"
    assert ids[rid_oos]["cfg"]["r_max_atr"] == 6.0


def test_bt_trades_filter_win_loss_and_excludes_blocked(bt_view_env):
    """B3: engellenen adaylar yok; kâr/zarar/açık filtreleri tutarlı."""
    client, _, rid_oos, _ = bt_view_env
    all_res = client.get(f"/api/v1/signals-view/bt/runs/{rid_oos}/trades?outcome=all").json()
    assert "blocked" not in all_res, "bt_blocked kayıtları döndürülmemeli (B3)"
    c = all_res["counts"]
    assert c["win"] + c["loss"] + c["open"] == c["all"]

    win_res = client.get(f"/api/v1/signals-view/bt/runs/{rid_oos}/trades?outcome=win").json()
    assert all(t["outcome"] == "win" for t in win_res["trades"])
    loss_res = client.get(f"/api/v1/signals-view/bt/runs/{rid_oos}/trades?outcome=loss").json()
    assert all(t["outcome"] == "loss" for t in loss_res["trades"])

    # Legacy koşu reddedilmeli (B1) — kimlik/çekirdek doğrulaması işlem verisi
    # yüklenmeden yapıldığı için koşu bu görünümde hiç yok sayılır (404).
    assert client.get("/api/v1/signals-view/bt/runs/1/trades").status_code == 404


def test_bt_trade_detail_verifies_truth_m1_and_hides_tp2(bt_view_env):
    """TP2 gizli + 5 maddelik doğruluk denetimi gerçek M1 verisiyle geçmeli."""
    client, _, rid_oos, _ = bt_view_env
    trades = client.get(f"/api/v1/signals-view/bt/runs/{rid_oos}/trades").json()["trades"]
    tid = trades[0]["trade_id"]

    d = client.get(f"/api/v1/signals-view/bt/runs/{rid_oos}/trades/{tid}?tf=H1").json()
    assert d["kind"] == "bt_trade"
    assert d["has_tp2"] is False
    assert d["levels"]["tp2"] is None
    assert d["has_candles"] is True
    assert d["candle_source"] == "histdata_dukascopy_m1"
    assert d["structure"]["strategy_core"] == "sweep_reversal"

    a = d["audit"]
    assert a["setup_ok"] is True
    assert a["sl_ok"] is True
    assert a["rr_ok"] is True
    assert a["entry_m1_ok"] is True
    assert a["exit_m1_ok"] is True
    assert a["all_ok"] is True
