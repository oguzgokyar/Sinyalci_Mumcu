import pytest
from fastapi.testclient import TestClient
from src.api.main import create_app


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


def test_get_and_update_settings(client):
    # 1. GET Settings
    r = client.get("/api/v1/settings")
    assert r.status_code == 200
    data = r.json()
    assert "broker" in data
    assert "feeds" in data
    assert "llm" in data
    assert "risk" in data

    # 2. PUT Settings
    payload = data.copy()
    payload["risk"]["max_risk_per_trade"] = 0.015  # Update to 1.5%
    r_put = client.put("/api/v1/settings", json=payload)
    assert r_put.status_code == 200
    put_data = r_put.json()
    assert put_data["status"] == "ok"
    assert put_data["settings"]["risk"]["max_risk_per_trade"] == 0.015


def test_settings_connection_tests(client):
    targets = ["biquote", "llm", "telegram", "mt5"]
    for t in targets:
        r = client.post("/api/v1/settings/test", json={"target": t})
        assert r.status_code == 200
        res = r.json()
        assert res["target"] in [t, "broker", "feed"]
        assert "status" in res
        assert "latency_ms" in res


def test_get_strategy_steps(client):
    r = client.get("/api/v1/strategy/steps")
    assert r.status_code == 200
    data = r.json()
    assert data["total_steps"] == 11
    assert len(data["steps"]) == 11
    assert data["steps"][0]["state"] == "SCAN_BIAS"
    assert data["steps"][10]["state"] == "POST_TRADE"


def test_run_backtest_endpoint(client):
    req = {
        "symbol": "EURUSD",
        "initial_balance": 10000.0,
        "risk_pct_per_trade": 0.01,
        "tp1_rr_ratio": 2.0,
        "tp1_partial_pct": 0.50,
        "min_score_threshold": 8
    }
    r = client.post("/api/v1/backtest/run", json=req)
    assert r.status_code == 200
    res = r.json()
    assert res["symbol"] == "EURUSD"
    assert res["initial_balance"] == 10000.0
    assert "equity_curve" in res
    assert len(res["equity_curve"]) > 0
    assert "win_rate_pct" in res
    assert "profit_factor" in res


def test_get_knowledge_base(client):
    r = client.get("/api/v1/knowledge")
    assert r.status_code == 200
    data = r.json()
    assert "sections" in data
    assert len(data["sections"]) >= 3
    section_ids = [s["id"] for s in data["sections"]]
    assert "smc_core" in section_ids
    assert "ai_quant" in section_ids
    assert "risk_discipline" in section_ids
