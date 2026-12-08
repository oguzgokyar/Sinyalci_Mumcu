"""API tests for GET /api/v1/bt/runs/{rid}/result-view and /experiments/{code}/result-view."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_EXPERIMENTS_DIR", str(tmp_path / "exp"))
    monkeypatch.setenv("SINYALCI_BT_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    import src.api.bt_routes as br
    from src.backtest.result_view import clear_result_view_cache

    clear_result_view_cache()
    started = []
    monkeypatch.setattr(br, "_spawn", lambda args, job_id: started.append((args, job_id)))
    from src.api.main import create_app

    c = TestClient(create_app())
    setattr(c, "started", started)
    return c


def _seed_run(name="BASE", arm="A", symbols=None, trades=None, blocked=None, cost_mult=1.0):
    from src.backtest.registry import Registry
    from src.backtest.spec import RunSpec

    symbols = symbols or ["XAUUSD", "EURUSD", "GBPUSD"]
    trades = trades if trades is not None else [
        {
            "symbol": "XAUUSD",
            "direction": "BUY",
            "status": "CLOSED",
            "entry_time": "2025-01-02T10:00:00+00:00",
            "exit_time": "2025-01-02T12:00:00+00:00",
            "r_net": 2.0,
            "r_gross": 2.1,
            "pnl": 200.0,
        },
        {
            "symbol": "EURUSD",
            "direction": "SELL",
            "status": "CLOSED",
            "entry_time": "2025-01-03T10:00:00+00:00",
            "exit_time": "2025-01-03T12:00:00+00:00",
            "r_net": -1.0,
            "r_gross": -0.95,
            "pnl": -100.0,
        },
        {
            "symbol": "GBPUSD",
            "direction": "BUY",
            "status": "CLOSED",
            "entry_time": "2025-01-04T10:00:00+00:00",
            "exit_time": "2025-01-04T12:00:00+00:00",
            "r_net": 10.0,
            "r_gross": 10.1,
            "pnl": 1000.0,
        },
    ]
    blocked = blocked if blocked is not None else [
        {"reason": "ZONE_USED", "time": "2025-01-02T13:00:00+00:00", "symbol": "XAUUSD"},
    ]
    spec = RunSpec(name=name, arm=arm, symbols=symbols, start="2025-01-01", end="2025-02-01", cost_mult=cost_mult)
    return Registry().save_run(
        spec,
        {"net": {"n": len(trades)}, "accounting": {"ok": True, "sum_trade_pnl": sum(t["pnl"] for t in trades)}},
        trades,
        blocked,
        git_commit="abc",
        data_hash="def",
    )


def test_run_result_view_endpoint_200_404_422_and_canonical_all(client):
    rid = _seed_run()

    r_all = client.get(f"/api/v1/bt/runs/{rid}/result-view")
    assert r_all.status_code == 200, r_all.text
    d_all = r_all.json()
    assert d_all["kind"] == "run"
    assert d_all["selection"]["mode"] == "all"
    assert d_all["arms"]["A"]["summary"]["accounting"]["ok"] is True

    r_filt = client.get(
        f"/api/v1/bt/runs/{rid}/result-view",
        params=[("symbol", "XAUUSD"), ("symbol", "EURUSD"), ("symbol", "XAUUSD")],
    )
    assert r_filt.status_code == 200, r_filt.text
    d_filt = r_filt.json()
    assert d_filt["selection"]["mode"] == "filtered"
    assert d_filt["selection"]["selected_symbols"] == ["XAUUSD", "EURUSD"]
    assert d_filt["arms"]["A"]["summary"]["net"]["n"] == 2
    assert d_filt["arms"]["A"]["summary"]["net"]["total_r"] == 1.0
    assert d_filt["arms"]["A"]["summary"]["accounting"] is None
    assert d_filt["arms"]["A"]["summary"]["selected_pnl_usd"] == 100.0

    # Explicit full universe -> canonical "all"
    r_full = client.get(
        f"/api/v1/bt/runs/{rid}/result-view",
        params=[("symbol", "GBPUSD"), ("symbol", "EURUSD"), ("symbol", "XAUUSD")],
    )
    assert r_full.status_code == 200
    assert r_full.json()["selection"]["mode"] == "all"

    # Unknown symbol -> 422
    assert client.get(f"/api/v1/bt/runs/{rid}/result-view", params={"symbol": "BTCUSD"}).status_code == 422
    # Empty explicit symbol -> 422
    assert client.get(f"/api/v1/bt/runs/{rid}/result-view", params={"symbol": ""}).status_code == 422
    # Missing run -> 404
    assert client.get("/api/v1/bt/runs/999999/result-view").status_code == 404
    assert client.started == []


def test_experiment_result_view_endpoint_200_404_409_422_and_read_only(client):
    from src.backtest.registry import Registry

    assert client.get("/api/v1/bt/experiments/E99/result-view").status_code == 404

    reg = Registry()
    reg.upsert_experiment("E01", "Draft Exp", "taslak", None, {"kind": "performance"})
    assert client.get("/api/v1/bt/experiments/E01/result-view").status_code == 409

    rid_a = _seed_run(name="E01", arm="A")
    rid_b = _seed_run(
        name="E01",
        arm="B",
        trades=[
            {
                "symbol": "XAUUSD",
                "direction": "BUY",
                "status": "CLOSED",
                "entry_time": "2025-01-02T10:00:00+00:00",
                "exit_time": "2025-01-02T12:00:00+00:00",
                "r_net": 3.0,
                "r_gross": 3.1,
                "pnl": 300.0,
            }
        ],
    )
    reg.upsert_experiment(
        "E01",
        "Done Exp",
        "kabul önerisi",
        "kabul",
        {
            "kind": "performance",
            "holdout_used": False,
            "oos_result": {
                "run_a": rid_a,
                "run_b": rid_b,
                "trials": 1,
                "trials_total": 1,
                "kind": "performance",
                "delta": {"delta": 0.5, "ci_lo": 0.1, "ci_hi": 0.9, "days": 2, "n_a": 3, "n_b": 1},
                "walkforward": [],
                "wf_positive_frac": 1.0,
                "max_dd_a": 1.0,
                "max_dd_b": 0.0,
                "verdict": {"verdict": "kabul", "reasons": ["GA sıfırın üstünde"]},
            },
        },
    )

    r_ok = client.get("/api/v1/bt/experiments/e01/result-view", params=[("symbol", "XAUUSD")])
    assert r_ok.status_code == 200, r_ok.text
    data = r_ok.json()
    assert data["kind"] == "experiment"
    assert data["arms"]["A"]["run_id"] == rid_a
    assert data["arms"]["B"]["run_id"] == rid_b
    assert data["comparison"]["status"] == "ok"
    assert data["comparison"]["is_exploratory"] is True
    assert data["formal_verdict"]["verdict"] == "kabul"

    # Unknown symbol -> 422
    assert client.get("/api/v1/bt/experiments/E01/result-view", params={"symbol": "DOGEUSD"}).status_code == 422
    # Stored verdict untouched
    exp = next(e for e in reg.experiments() if e["experiment"] == "E01")
    assert exp["verdict"] == "kabul"
    assert client.started == []


def test_result_view_endpoints_enforce_btlab_permissions(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_EXPERIMENTS_DIR", str(tmp_path / "exp"))
    monkeypatch.setenv("SINYALCI_BT_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "on")
    monkeypatch.setenv("SINYALCI_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("SINYALCI_SESSION_SECRET", "t" * 64)

    import src.security.gate as gate_mod
    import src.security.users as users_mod
    from src.backtest.registry import Registry
    from src.backtest.result_view import clear_result_view_cache

    clear_result_view_cache()
    monkeypatch.setattr(users_mod, "_STORE", None)
    gate_mod._rate.clear()
    store = users_mod.get_store()
    store.create_user("no_bt", "Sifre1234567", role="expert", pages=["cockpit"])
    store.create_user("with_bt", "Sifre1234567", role="expert", pages=["btlab"])

    rid_a = _seed_run(name="E01", arm="A")
    rid_b = _seed_run(name="E01", arm="B")
    Registry().upsert_experiment(
        "E01",
        "Perm Exp",
        "kabul önerisi",
        "kabul",
        {"kind": "performance", "oos_result": {"run_a": rid_a, "run_b": rid_b, "verdict": {"verdict": "kabul", "reasons": []}}},
    )

    from src.api.main import create_app

    app = create_app()
    anon = TestClient(app)
    assert anon.get(f"/api/v1/bt/runs/{rid_a}/result-view").status_code == 401
    assert anon.get("/api/v1/bt/experiments/E01/result-view").status_code == 401

    no_bt = TestClient(app)
    assert no_bt.post("/api/v1/auth/login", json={"username": "no_bt", "password": "Sifre1234567"}).status_code == 200
    assert no_bt.get(f"/api/v1/bt/runs/{rid_a}/result-view").status_code == 403
    assert no_bt.get("/api/v1/bt/experiments/E01/result-view").status_code == 403

    with_bt = TestClient(app)
    assert with_bt.post("/api/v1/auth/login", json={"username": "with_bt", "password": "Sifre1234567"}).status_code == 200
    assert with_bt.get(f"/api/v1/bt/runs/{rid_a}/result-view").status_code == 200
    assert with_bt.get("/api/v1/bt/experiments/E01/result-view").status_code == 200
