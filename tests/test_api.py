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
    g = data["guards"]                            # canlı kaynaklardan: Ayarlar (haber) + piyasa takvimi kalkanı
    from src.api.routes import news_service
    assert g["news_blackout_before_min"] == news_service.guard.blackout_before.total_seconds() / 60
    assert g["news_blackout_after_min"] == news_service.guard.blackout_after.total_seconds() / 60
    assert g["rollover"] == "20:50–21:15 UTC" and "market_calendar" in g
    assert "friday_close_hour_utc" not in g and "wednesday_gold_long_cutoff_hour_utc" not in g


def test_control_pause_and_panic_close(client):
    res_pause = client.post("/api/v1/control/pause")
    assert res_pause.status_code == 200
    assert res_pause.json()["is_paused"] is True
    import src.api.routes as routes
    assert routes.autopilot_engine.enabled is False
    assert client.get("/api/v1/health").json()["is_paused"] is True

    res_resume = client.post("/api/v1/control/resume")
    assert res_resume.status_code == 200
    assert res_resume.json()["is_paused"] is False
    assert routes.autopilot_engine.enabled is True

    res_panic = client.post("/api/v1/control/panic_close")
    assert res_panic.status_code == 200
    assert res_panic.json()["action"] == "PANIC_CLOSE_TRIGGERED"


def test_serve_index_html(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "SİNYALCİ MUMCU" in res.text
    assert "Canlı Kokpit" in res.text
    assert ">Strateji</button>" in res.text
    assert ">Ayarlar</button>" in res.text
    assert "Uygulama & API Ayarları" not in res.text
    assert "SMC Bilgi Bankası" in res.text


def test_knowledge_reflects_live_chain(client):
    d = client.get("/api/v1/knowledge").json()
    text = str(d)
    assert "CatBoost" not in text
    assert "CISD" not in text
    assert "TP1'de Tam Kapanış" in text
    assert "Sweep + CHoCH" in text
    assert "Yapısal SL" in text

