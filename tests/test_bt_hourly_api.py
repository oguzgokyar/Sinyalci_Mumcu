"""GET /api/v1/bt/runs/{rid}/hourly ve /experiments/{code}/hourly (saatlik analiz uçları)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_EXPERIMENTS_DIR", str(tmp_path / "exp"))
    monkeypatch.setenv("SINYALCI_BT_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    import src.api.bt_routes as br
    from src.backtest.hourly_view import clear_hourly_cache

    clear_hourly_cache()
    monkeypatch.setattr(br, "_spawn", lambda args, job_id: None)
    from src.api.main import create_app

    return TestClient(create_app())


def _tr(sym, entry, r):
    return {"symbol": sym, "direction": "BUY", "status": "CLOSED", "entry_time": entry, "exit_time": entry,
            "r_net": r, "r_gross": r + 0.05, "pnl": r * 100}


TRADES = [_tr("XAUUSD", "2024-01-02T07:00:00+00:00", -1.0), _tr("XAUUSD", "2025-01-03T07:30:00+00:00", -1.0),
          _tr("GBPUSD", "2024-01-04T12:00:00+00:00", 2.0), _tr("EURUSD", "2025-02-04T22:00:00+00:00", 2.0),
          {**_tr("XAUUSD", "2025-03-01T07:00:00+00:00", 2.0), "status": "OPEN", "r_net": None}]


def _seed(name="BASE", arm="A", trades=None):
    from src.backtest.registry import Registry
    from src.backtest.spec import RunSpec

    spec = RunSpec(name=name, arm=arm, symbols=["XAUUSD", "GBPUSD", "EURUSD"], start="2024-01-01", end="2025-06-01")
    tr = TRADES if trades is None else trades
    return Registry().save_run(spec, {"net": {"n": len(tr)}}, tr, [], git_commit="abc", data_hash="def")


def test_run_hourly_200_and_shape(client):
    rid = _seed()
    r = client.get(f"/api/v1/bt/runs/{rid}/hourly")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["kind"] == "run" and d["run_id"] == rid and d["tz"] == "utc"
    assert d["selection"]["label"] == "Tümü"
    rep = d["arms"]["A"]
    assert rep["n_total"] == 4
    assert rep["hours"]["07"]["n"] == 2 and rep["hours"]["07"]["expectancy_r"] == pytest.approx(-1.0)
    assert set(rep["sessions"]) == {"Asya 00–06", "Londra 06–11", "Londra-NY 11–16", "Geç 16–24"}
    assert rep["scan"]["cells_tested"] == 144
    assert "delta" not in d


def test_hourly_symbol_filter_matches_result_view_counts(client):
    rid = _seed()
    h = client.get(f"/api/v1/bt/runs/{rid}/hourly", params=[("symbol", "XAUUSD"), ("symbol", "GBPUSD")]).json()
    rv = client.get(f"/api/v1/bt/runs/{rid}/result-view", params=[("symbol", "XAUUSD"), ("symbol", "GBPUSD")]).json()
    assert h["arms"]["A"]["n_total"] == rv["arms"]["A"]["summary"]["net"]["n"] == 3
    assert h["selection"]["selected_symbols"] == ["XAUUSD", "GBPUSD"]


def test_hourly_tz_tsi_shifts_by_3(client):
    rid = _seed()
    d = client.get(f"/api/v1/bt/runs/{rid}/hourly", params={"tz": "tsi"}).json()
    hours = d["arms"]["A"]["hours"]
    assert d["tz"] == "tsi" and hours["10"]["n"] == 2 and hours["07"]["n"] == 0
    assert hours["01"]["n"] == 1  # 22 UTC → 01 TSİ
    assert d["arms"]["A"]["n_total"] == 4


def test_hourly_bad_params_422(client):
    rid = _seed()
    assert client.get(f"/api/v1/bt/runs/{rid}/hourly", params={"tz": "est"}).status_code == 422
    assert client.get(f"/api/v1/bt/runs/{rid}/hourly", params={"symbol": "USDCHF"}).status_code == 422


def test_hourly_unknown_run_404(client):
    assert client.get("/api/v1/bt/runs/99999/hourly").status_code == 404
    assert client.get("/api/v1/bt/experiments/NOPE/hourly").status_code == 404


def test_experiment_hourly_has_ab_delta(client):
    from src.backtest.registry import Registry

    ra = _seed("E22", "A")
    rb = _seed("E22", "B", trades=[t for t in TRADES if not t["entry_time"][11:13] == "07"])
    Registry().upsert_experiment("E22", "Saat", "kabul önerisi", "belirsiz",
                                 {"kind": "performance", "oos_result": {"run_a": ra, "run_b": rb}})
    d = client.get("/api/v1/bt/experiments/E22/hourly").json()
    assert d["kind"] == "experiment" and d["run_a"] == ra and d["run_b"] == rb
    assert d["arms"]["A"]["hours"]["07"]["n"] == 2 and d["arms"]["B"]["hours"]["07"]["n"] == 0
    assert d["delta"]["07"]["n_a"] == 2 and d["delta"]["07"]["delta"] is None
    assert d["delta"]["12"]["delta"] == pytest.approx(0.0)


def test_experiment_hourly_without_result_409(client):
    from src.backtest.registry import Registry

    Registry().upsert_experiment("E22", "Saat", "taslak", None, {"kind": "performance"})
    assert client.get("/api/v1/bt/experiments/E22/hourly").status_code == 409


def test_hourly_cached_second_call(client, monkeypatch):
    rid = _seed()
    import src.backtest.hourly_view as hv

    calls = []
    real = hv.hourly.build_report
    monkeypatch.setattr(hv.hourly, "build_report", lambda *a, **k: calls.append(1) or real(*a, **k))
    client.get(f"/api/v1/bt/runs/{rid}/hourly")
    client.get(f"/api/v1/bt/runs/{rid}/hourly")
    assert len(calls) == 1


def test_hourly_requires_btlab_permission(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_EXPERIMENTS_DIR", str(tmp_path / "exp"))
    monkeypatch.setenv("SINYALCI_BT_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "on")
    monkeypatch.setenv("SINYALCI_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("SINYALCI_SESSION_SECRET", "t" * 64)
    import src.security.gate as gate_mod
    import src.security.users as users_mod

    monkeypatch.setattr(users_mod, "_STORE", None)
    gate_mod._rate.clear()
    store = users_mod.get_store()
    store.create_user("no_bt", "Sifre1234567", role="expert", pages=["cockpit"])
    store.create_user("with_bt", "Sifre1234567", role="expert", pages=["btlab"])
    rid = _seed()
    from src.api.main import create_app

    app = create_app()
    assert TestClient(app).get(f"/api/v1/bt/runs/{rid}/hourly").status_code == 401
    no_bt = TestClient(app)
    no_bt.post("/api/v1/auth/login", json={"username": "no_bt", "password": "Sifre1234567"})
    assert no_bt.get(f"/api/v1/bt/runs/{rid}/hourly").status_code == 403
    ok = TestClient(app)
    ok.post("/api/v1/auth/login", json={"username": "with_bt", "password": "Sifre1234567"})
    assert ok.get(f"/api/v1/bt/runs/{rid}/hourly").status_code == 200
