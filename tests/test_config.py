import pytest
from src.common.config import load_app_config, AppConfig

def test_load_config():
    config = load_app_config()
    assert isinstance(config, AppConfig)
    assert config.risk.max_risk_per_trade == 0.01
    assert "XAUUSD" in config.instruments
    assert config.instruments["XAUUSD"].max_spread_pips == 3.5
    assert config.instruments["EURUSD"].max_spread_pips == 1.5
    assert config.guards.news_blackout_before_min == 45
    assert config.guards.news_blackout_after_min == 15
