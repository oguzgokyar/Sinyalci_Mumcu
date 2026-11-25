import pytest
from fastapi.testclient import TestClient
from src.api.main import create_app


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


def test_api_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "Sinyalci_Mumcu"


def test_get_strategy_config(client):
    response = client.get("/api/v1/strategy")
    assert response.status_code == 200
    data = response.json()
    assert "EURUSD" in data["instruments"]
    assert "XAUUSD" in data["instruments"]
    assert data["risk"]["max_risk_per_trade"] == 0.01


def test_control_pause_and_panic_close(client):
    res_pause = client.post("/api/v1/control/pause")
    assert res_pause.status_code == 200
    assert res_pause.json()["is_paused"] is True

    res_resume = client.post("/api/v1/control/resume")
    assert res_resume.status_code == 200
    assert res_resume.json()["is_paused"] is False

    res_panic = client.post("/api/v1/control/panic_close")
    assert res_panic.status_code == 200
    assert res_panic.json()["action"] == "PANIC_CLOSE_TRIGGERED"


def test_serve_index_html(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "SİNYALCİ MUMCU" in res.text
    assert "Canlı Kokpit" in res.text
    assert "Strateji & Backtest" in res.text
    assert "Uygulama & API Ayarları" in res.text
    assert "SMC Bilgi Bankası" in res.text

