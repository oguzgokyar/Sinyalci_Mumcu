import pytest
from src.common.config import load_app_config, AppConfig

def test_load_config():
    config = load_app_config()
    assert isinstance(config, AppConfig)
    assert config.risk.max_risk_per_trade == 0.01
    assert "XAUUSD" in config.instruments
    assert config.instruments["XAUUSD"].max_spread_pips == 3.5
    assert config.instruments["EURUSD"].max_spread_pips == 1.5
    assert not hasattr(config, "guards")          # zaman/haber kuralları config.yaml'da değil (tek kaynak)


def test_shields_has_no_dead_time_fields_and_legacy_json_loads():
    from src.common.settings_schema import ShieldsConfig
    assert set(ShieldsConfig.model_fields) == {"news_blackout_before_min", "news_blackout_after_min"}
    legacy = {"news_blackout_before_min": 45, "news_blackout_after_min": 15, "rollover_start_utc": "20:45",
              "rollover_end_utc": "22:15", "friday_close_hour_utc": 20, "wednesday_gold_long_cutoff_hour_utc": 17}
    cfg = ShieldsConfig.model_validate(legacy)
    assert cfg.model_dump() == {"news_blackout_before_min": 45, "news_blackout_after_min": 15}
