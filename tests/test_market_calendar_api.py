"""T4 — Piyasa takvimi kalkanı API'si ve Backtest Lab canlı bayrağı (motora anında uygulanır)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from src.api.main import create_app
    from src.api import routes
    from src.common.settings_schema import MarketCalendarGuardConfig
    routes.autopilot_engine.save_market_calendar_config(MarketCalendarGuardConfig())
    yield TestClient(create_app())
    routes.autopilot_engine.save_market_calendar_config(MarketCalendarGuardConfig())


def test_get_market_calendar_config_and_upcoming(client):
    d = client.get("/api/v1/operations/market-calendar", params={"start": "2026-11-23", "days": 14}).json()
    assert d["config"]["enabled"] is False
    names = {(u["date"], u["name"]) for u in d["upcoming"]}
    assert ("2026-11-26", "Şükran Günü") in names and ("2026-11-27", "Kara Cuma") in names
    thx = next(u for u in d["upcoming"] if u["name"] == "Şükran Günü")
    assert thx["kind"] == "closed" and "XAUUSD" in thx["symbols"]
    assert "now" in d and isinstance(d["now"], dict)


def test_put_market_calendar_applies_to_engine(client):
    from src.api import routes
    r = client.put("/api/v1/operations/market-calendar", json={"enabled": True, "block_year_end": True})
    assert r.status_code == 200 and r.json()["config"]["enabled"] is True
    assert routes.autopilot_engine.calendar_cfg.enabled and routes.autopilot_engine.calendar_cfg.block_year_end
    assert client.put("/api/v1/operations/market-calendar", json={"markets": ["XXX"]}).status_code == 422


def test_lab_live_flag_toggles_engine_immediately(client):
    from src.api import routes
    flags = client.get("/api/v1/bt/live-flags").json()
    f = next(x for x in flags if x["flag"] == "market_calendar_guard")
    assert f["enabled"] is False and "E14" in f["code"]
    assert client.put("/api/v1/bt/live-flags/market_calendar_guard", json={"enabled": True, "confirm": "yanlış"}).status_code == 400
    ok = client.put("/api/v1/bt/live-flags/market_calendar_guard", json={"enabled": True, "confirm": "market_calendar_guard"})
    assert ok.status_code == 200 and routes.autopilot_engine.calendar_cfg.enabled is True


def test_knowledge_has_market_calendar_section_reflecting_config(client):
    client.put("/api/v1/operations/market-calendar", json={"enabled": True, "block_weekly_open": True})
    data = client.get("/api/v1/knowledge").json()
    sec = next(s for s in data["sections"] if s["id"] == "market_calendar")
    text = str(sec)
    terms = [i["term"] for i in sec["items"]]
    assert {"Tatil Kalkanı", "Kapalı Seans", "Rollover (New York saati)", "Haftalık Açılış"} <= set(terms)
    assert "AÇIK" in text and "16:50–17:15 NY" in text and "Şükran" in text
    assert all(i.get("tunable") for i in sec["items"])
