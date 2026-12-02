from src.common.settings_manager import SettingsManager
from src.common.settings_schema import AppSettings, BrokerConfig, BrokerType, TestConnectionRequest


def test_test_connection_rejects_missing_telegram_or_llm_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr("src.common.settings_manager.SETTINGS_FILE", tmp_path / "missing.json")
    tg = SettingsManager.test_connection(TestConnectionRequest(target="telegram"))
    assert tg.status == "FAILED"
    llm = SettingsManager.test_connection(TestConnectionRequest(target="llm"))
    assert llm.status == "FAILED"


def test_test_connection_broker_paper_and_closed_port(tmp_path, monkeypatch):
    sf = tmp_path / "s.json"
    monkeypatch.setattr("src.common.settings_manager.SETTINGS_FILE", sf)
    SettingsManager.save_settings(AppSettings(broker=BrokerConfig(broker_type=BrokerType.PAPER)))
    paper_res = SettingsManager.test_connection(TestConnectionRequest(target="broker"))
    assert paper_res.status == "CONNECTED"
    SettingsManager.save_settings(
        AppSettings(broker=BrokerConfig(broker_type=BrokerType.MT5, server_host="127.0.0.1", server_port=59999))
    )
    res = SettingsManager.test_connection(TestConnectionRequest(target="broker"))
    assert res.status == "FAILED"
