"""BT7 — Backtest Lab API: durum, katalog, ön kayıt, iş başlatma, koşu sonuçları, kilitli dönem, canlı izleme."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_EXPERIMENTS_DIR", str(tmp_path / "exp"))
    monkeypatch.setenv("SINYALCI_BT_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    import src.api.bt_routes as br
    started = []
    monkeypatch.setattr(br, "_spawn", lambda args, job_id: started.append((args, job_id)))
    from src.api.main import create_app
    c = TestClient(create_app())
    c.started = started
    return c


def test_status_has_coverage_lock_and_checks(client):
    d = client.get("/api/v1/bt/status").json()
    assert d["holdout"]["start"] == "2026-08-01" and d["holdout"]["locked"] is True
    assert "coverage" in d and "fetch" in d and "journal_check" in d
    assert [v["code"] for v in d["validation"]] == [f"V{i}" for i in range(1, 9)]


def test_catalog(client):
    d = client.get("/api/v1/bt/catalog").json()
    assert d["candidates"][0]["code"] == "E01" and d["holdout_start"] == "2026-08-01"


def test_preregister_writes_specs_and_rejects_locked_range(client, tmp_path):
    body = {"code": "E01", "kind": "correctness", "symbols": ["EURUSD"], "start": "2025-01-01", "end": "2025-07-01",
            "cadence_min": 5, "b_overrides": {"include_forming": False}, "hypothesis": "kapanmış mum repaint'i azaltır"}
    r = client.post("/api/v1/bt/experiments", json=body)
    assert r.status_code == 200, r.text
    a = (tmp_path / "exp" / "E01_A.yaml").read_text()
    b = (tmp_path / "exp" / "E01_B.yaml").read_text()
    assert "include_forming: true" in a and "include_forming: false" in b and "kapanmış mum" in b
    assert client.get("/api/v1/bt/experiments").json()[0]["status"] == "taslak"
    bad = dict(body, end="2026-09-01")
    assert client.post("/api/v1/bt/experiments", json=bad).status_code == 400
    assert client.post("/api/v1/bt/experiments", json=dict(body, code="E99")).status_code == 404


def test_preregister_rejects_identical_arms(client):
    body = {"code": "E01", "kind": "correctness", "symbols": ["EURUSD"], "start": "2025-01-01", "end": "2025-07-01",
            "cadence_min": 0, "b_overrides": {"include_forming": False}}
    r = client.post("/api/v1/bt/experiments", json=body)
    assert r.status_code == 400 and "oluşan mum" in r.json()["detail"]
    assert client.post("/api/v1/bt/experiments", json=dict(body, b_overrides={})).status_code == 400


def test_run_starts_job_and_job_status(client, tmp_path):
    client.post("/api/v1/bt/experiments", json={"code": "E01", "kind": "correctness", "symbols": ["EURUSD"],
                                                "start": "2025-01-01", "end": "2025-02-01",
                                                "b_overrides": {"include_forming": False}})
    r = client.post("/api/v1/bt/experiments/E01/run").json()
    assert r["job_id"] and client.started and "compare" in client.started[0][0]
    j = client.get(f"/api/v1/bt/jobs/{r['job_id']}").json()
    assert j["status"] in ("queued", "running")
    assert client.post("/api/v1/bt/experiments/E01/run").status_code == 409  # aynı deney zaten çalışıyor


def test_run_results_trades_equity(client):
    from src.backtest.registry import Registry
    from src.backtest.spec import RunSpec
    tr = [{"symbol": "EURUSD", "direction": "BUY", "status": "CLOSED", "entry_time": "2025-01-02T10:00:00+00:00",
           "exit_time": "2025-01-02T11:00:00+00:00", "r_net": 2.0, "r_gross": 2.1},
          {"symbol": "EURUSD", "direction": "BUY", "status": "CLOSED", "entry_time": "2025-01-03T10:00:00+00:00",
           "exit_time": "2025-01-03T11:00:00+00:00", "r_net": -1.0, "r_gross": -0.95}]
    rid = Registry().save_run(RunSpec(name="BASE", symbols=["EURUSD"], start="2025-01-01", end="2025-02-01"),
                              {"net": {"n": 2}}, tr, [{"reason": "ZONE_USED", "time": "2025-01-02T12:00:00+00:00"}],
                              git_commit="x", data_hash="y")
    assert client.get(f"/api/v1/bt/runs/{rid}").json()["metrics"]["net"]["n"] == 2
    assert len(client.get(f"/api/v1/bt/runs/{rid}/trades").json()) == 2
    assert client.get(f"/api/v1/bt/runs/{rid}/blocked").json()[0]["reason"] == "ZONE_USED"
    eq = client.get(f"/api/v1/bt/runs/{rid}/equity").json()
    assert [p["r"] for p in eq] == [2.0, 1.0]
    assert client.get("/api/v1/bt/runs/999999").status_code == 404


def test_holdout_requires_confirmation_and_is_single_use(client):
    client.post("/api/v1/bt/experiments", json={"code": "E01", "kind": "correctness", "symbols": ["EURUSD"],
                                                "start": "2025-01-01", "end": "2025-02-01",
                                                "b_overrides": {"include_forming": False}})
    assert client.post("/api/v1/bt/experiments/E01/holdout", json={"confirm": "yanlış"}).status_code == 400
    ok = client.post("/api/v1/bt/experiments/E01/holdout", json={"confirm": "E01"})
    assert ok.status_code == 200 and ok.json()["job_id"]
    assert "--holdout" in client.started[-1][0]
    assert client.post("/api/v1/bt/experiments/E01/holdout", json={"confirm": "E01"}).status_code == 409


def test_live_flags_require_confirmation(client):
    flags = client.get("/api/v1/bt/live-flags").json()
    assert isinstance(flags, list)
    assert client.put("/api/v1/bt/live-flags/yok", json={"enabled": True, "confirm": "yok"}).status_code == 404


def test_live_monitor_shape(client):
    d = client.get("/api/v1/bt/live-monitor").json()
    assert {"live", "expected", "status"} <= set(d) and d["status"] in ("uyumlu", "uyarı", "veri yok")


def test_bars_for_replay(client, tmp_path, monkeypatch):
    import polars as pl
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path / "m"))
    from src.backtest.market_data import store
    d = datetime(2025, 3, 3, 10, tzinfo=timezone.utc)
    df = pl.DataFrame({"ts": [d + timedelta(minutes=i) for i in range(180)], "open": [1.1] * 180, "high": [1.1002] * 180,
                       "low": [1.0998] * 180, "close": [1.1001] * 180, "volume": [1.0] * 180}
                      ).with_columns(pl.col("ts").dt.cast_time_unit("ms"))
    p = store.day_path("EURUSD", "BID", d.date())
    p.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(p)
    r = client.get("/api/v1/bt/bars", params={"symbol": "EURUSD", "start": "2025-03-03T10:00:00+00:00",
                                               "end": "2025-03-03T13:00:00+00:00", "tf": 60}).json()
    assert len(r) == 3 and r[0]["time"] == int(d.timestamp()) and r[0]["high"] == pytest.approx(1.1002 + store_spread_half())
    assert client.get("/api/v1/bt/bars", params={"symbol": "EURUSD", "start": "2025-01-01T00:00:00+00:00",
                                                  "end": "2025-03-01T00:00:00+00:00", "tf": 60}).status_code == 400


def store_spread_half():
    from src.backtest.market_data.resample import DEFAULT_SPREAD
    return DEFAULT_SPREAD["EURUSD"] / 2


def test_preregister_uses_catalog_b_preset(client, tmp_path):
    import json
    import yaml
    r = client.post("/api/v1/bt/experiments", json={"code": "E14", "symbols": ["EURUSD"], "start": "2025-01-01",
                                                    "end": "2025-03-01", "cadence_min": 0})
    assert r.status_code == 200, r.text
    b = yaml.safe_load((tmp_path / "exp" / "E14_B.yaml").read_text())
    assert json.loads(b["kv"]["market_calendar_guard"])["block_holidays"] is True
    assert b["include_forming"] is True
    assert client.get("/api/v1/bt/catalog").json()["candidates"][13]["b_kv"]


# ---------------------------------------------------------------- temel koşu (BASE) düğmesi

def test_base_run_starts_single_run_job(client, monkeypatch):
    import src.api.bt_routes as br
    monkeypatch.setattr(br, "_external_bt_processes", lambda: [])
    r = client.post("/api/v1/bt/base-run", json={"mode": "fast"})
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["code"] == "BASE" and job["kind"] == "base" and job["mode"] == "fast"
    args, job_id = client.started[-1]
    assert args[0] == "run" and args[1].endswith("bt/experiments/BASE_FAST.yaml")
    assert args[2:] == ["--report", "--job", job_id]
    r5 = client.post("/api/v1/bt/base-run", json={"mode": "5m"})
    assert r5.status_code == 409 and "çalışıyor" in r5.json()["detail"]     # ilk iş hâlâ kuyrukta


def test_base_run_locked_by_terminal_process_and_bad_mode(client, monkeypatch):
    import src.api.bt_routes as br
    monkeypatch.setattr(br, "_external_bt_processes", lambda: ["scripts/bt.py run bt/experiments/BASE.yaml --report"])
    r = client.post("/api/v1/bt/base-run", json={"mode": "5m"})
    assert r.status_code == 409 and "terminal" in r.json()["detail"]
    monkeypatch.setattr(br, "_external_bt_processes", lambda: [])
    assert client.post("/api/v1/bt/base-run", json={"mode": "1m"}).status_code == 400
    assert client.get("/api/v1/bt/status").json()["external_runs"] == []


def test_external_process_scan_finds_bt_cli(tmp_path, monkeypatch):
    import src.api.bt_routes as br
    proc = tmp_path / "proc"
    (proc / "101").mkdir(parents=True)
    (proc / "101" / "cmdline").write_bytes(b"python\x00-u\x00scripts/bt.py\x00run\x00bt/experiments/BASE.yaml\x00")
    (proc / "102").mkdir()
    (proc / "102" / "cmdline").write_bytes(b"python\x00scripts/bt_fetch.py\x00--start\x002026-11\x00")
    (proc / "103").mkdir()   # Lab'dan başlatılmış iş: iş dosyası var (--job) → dış süreç sayılmaz
    (proc / "103" / "cmdline").write_bytes(b"python\x00scripts/bt.py\x00compare\x00a.yaml\x00b.yaml\x00--job\x00E03-1\x00")
    (proc / "self").mkdir()
    monkeypatch.setattr(br, "PROC_DIR", proc)
    assert br._external_bt_processes() == ["python -u scripts/bt.py run bt/experiments/BASE.yaml"]


# ---------- P0.1: ön kayıt bütünlüğü (28.11: E02/E03/E08/E10 aslında E01-XAU ölçmüştü) ----------

def test_risk_geometry_experiments_frozen_unique_and_validated(client, monkeypatch):
    import src.api.bt_routes as br
    from src.backtest.spec import RunSpec
    monkeypatch.setattr(br, '_git_commit', lambda *args: None)
    body = {'code': 'E08', 'symbols': ['GBPUSD'], 'start': '2025-01-01', 'end': '2025-02-01',
            'b_overrides': {'kv': {'trade_geometry_config': '{"tp_r_multiple":1.75}'}}}
    one = client.post('/api/v1/bt/experiments', json=body)
    assert one.status_code == 200, one.text
    two = client.post('/api/v1/bt/experiments', json=body)
    assert two.status_code == 200 and one.json()['code'] != two.json()['code']
    a, b = [RunSpec.from_yaml(p) for p in one.json()['specs']]
    assert a.frozen_kv and b.frozen_kv
    assert json.loads(a.kv['trade_geometry_config'])['tp_r_multiple'] == 2
    assert json.loads(b.kv['trade_geometry_config'])['tp_r_multiple'] == 1.75
    risk = dict(body, b_overrides={'kv': {'paper_risk_pct': '0.5'}})
    assert client.post('/api/v1/bt/experiments', json=risk).status_code == 200
    for kv in ({'trade_geometry_config': '{"tp_r_multiple":0}'}, {'paper_risk_pct': 'nan'},
               {'reentry_cooldown_min': '45'}, {'trade_geometry_config': '{"tp_r_multiple":2}'}):
        assert client.post('/api/v1/bt/experiments', json=dict(body, b_overrides={'kv': kv})).status_code == 400


def test_prereg_rejects_unimplemented_flag(client):
    body = {"code": "E09", "symbols": ["XAUUSD"], "start": "2025-01-01", "end": "2025-07-01", "cadence_min": 5,
            "b_overrides": {"include_forming": False}}
    r = client.post("/api/v1/bt/experiments", json=body)
    assert r.status_code == 400 and "kodda yok" in r.json()["detail"]


# ---------- E22 saat penceresi: kısmi zincir ayarı canlı zincirin üstüne birleşir, A/B aynı tabana sabitlenir ----------

LIVE_CHAIN = {"strategy_core": "sweep_reversal", "closed_only": True, "sl_mode": "structural", "lot_mode": "risk_pct",
              "r_min_atr": 1.0, "r_max_atr": 4.5, "entry_mode": "confirm", "block_hours_utc": []}


@pytest.fixture
def live_chain(monkeypatch):
    import src.api.bt_routes as br
    monkeypatch.setattr(br, "_git_commit", lambda *args: None)
    monkeypatch.setattr(br, "_live_chain_cfg_json", lambda: json.dumps(LIVE_CHAIN))


def _e22(hours, **kw):
    body = {"code": "E22", "symbols": ["XAUUSD", "GBPUSD", "NAS100"], "start": "2025-01-01", "end": "2025-07-01",
            "cadence_min": 5, "b_overrides": {"kv": {"chain_experiment_config": json.dumps({"block_hours_utc": hours})}}}
    body.update(kw)
    return body


def test_prereg_partial_chain_cfg_merges_onto_live(client, live_chain):
    from src.backtest.spec import RunSpec
    r = client.post("/api/v1/bt/experiments", json=_e22([10, 6, 7, 8, 9, 6]))
    assert r.status_code == 200, r.text
    a, b = [RunSpec.from_yaml(p) for p in r.json()["specs"]]
    ca, cb = json.loads(a.kv["chain_experiment_config"]), json.loads(b.kv["chain_experiment_config"])
    assert cb["strategy_core"] == "sweep_reversal" and cb["r_max_atr"] == 4.5 and cb["entry_mode"] == "confirm"
    assert cb["block_hours_utc"] == [6, 7, 8, 9, 10]          # sıralı, tekil
    assert ca["block_hours_utc"] == []


def test_prereg_pins_same_chain_cfg_in_both_arms(client, live_chain):
    from src.backtest.spec import RunSpec
    r = client.post("/api/v1/bt/experiments", json=_e22([6]))
    a, b = [RunSpec.from_yaml(p) for p in r.json()["specs"]]
    ca, cb = json.loads(a.kv["chain_experiment_config"]), json.loads(b.kv["chain_experiment_config"])
    assert {k for k in ca if ca[k] != cb[k]} == {"block_hours_utc"}
    assert ca["strategy_core"] == "sweep_reversal"            # A canlıyı koşu anında değil ön kayıtta sabitler


def test_prereg_e22_requires_hours(client, live_chain):
    r = client.post("/api/v1/bt/experiments", json=_e22([]))
    assert r.status_code == 400 and "saat" in r.json()["detail"]
    r2 = client.post("/api/v1/bt/experiments", json=_e22([], b_overrides={}))
    assert r2.status_code == 400


@pytest.mark.parametrize("bad", [[24], [-1], ["x"]])
def test_prereg_invalid_hour_rejected(client, live_chain, bad):
    assert client.post("/api/v1/bt/experiments", json=_e22(bad)).status_code == 400


def test_prereg_chain_patch_must_be_object(client, live_chain):
    body = _e22([6])
    body["b_overrides"]["kv"]["chain_experiment_config"] = "[1,2]"
    assert client.post("/api/v1/bt/experiments", json=body).status_code == 400


def test_e22_in_catalog_without_default_b_kv(client):
    cands = {c["code"]: c for c in client.get("/api/v1/bt/catalog").json()["candidates"]}
    assert cands["E22"]["flag"] == "chain_experiment_config" and not cands["E22"].get("b_kv")


def test_chain_schema_normalizes_block_hours():
    from src.common.settings_schema import ChainExperimentConfig
    assert ChainExperimentConfig(block_hours_utc=[9, 6, 6]).block_hours_utc == [6, 9]
    with pytest.raises(Exception):
        ChainExperimentConfig(block_hours_utc=[24])


def test_prereg_b_must_touch_candidate_flag(client):
    body = {"code": "E14", "symbols": ["EURUSD"], "start": "2025-01-01", "end": "2025-07-01", "cadence_min": 5,
            "b_overrides": {"include_forming": False}}
    r = client.post("/api/v1/bt/experiments", json=body)
    assert r.status_code == 400 and "market_calendar_guard" in r.json()["detail"]
    ok = dict(body, b_overrides={})                      # adayın hazır B ayarı (b_kv) kullanılır
    assert client.post("/api/v1/bt/experiments", json=ok).status_code == 200


def test_invalid_experiment_cannot_run(client):
    from src.api.bt_routes import _registry
    client.post("/api/v1/bt/experiments", json={"code": "E01", "symbols": ["EURUSD"], "start": "2025-01-01",
                                                "end": "2025-02-01", "b_overrides": {"include_forming": False}})
    _registry().invalidate_experiment("E01", "test: B kolu yanlış")
    ex = next(e for e in client.get("/api/v1/bt/experiments").json() if e["experiment"] == "E01")
    assert ex["status"] == "geçersiz" and ex["verdict"] is None and ex["result"]["invalid_reason"] == "test: B kolu yanlış"
    assert client.post("/api/v1/bt/experiments/E01/run").status_code == 409
