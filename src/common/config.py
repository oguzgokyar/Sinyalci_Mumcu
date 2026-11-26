import os
import sys
from pathlib import Path
from typing import Dict
import yaml
from pydantic import BaseModel, Field


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000


class RiskConfig(BaseModel):
    max_risk_per_trade: float = 0.01
    min_rr_ratio: float = 2.0
    tp1_ratio: float = 2.0
    tp1_partial_pct: float = 0.50
    tp2_ratio: float = 4.0
    tp2_partial_pct: float = 0.25
    breakeven_offset_pips: float = 1.0
    max_open_correlated_risk: float = 0.025


class GuardsConfig(BaseModel):
    news_blackout_before_min: int = 45
    news_blackout_after_min: int = 15
    rollover_start_utc: str = "20:45"
    rollover_end_utc: str = "22:15"
    friday_close_hour_utc: int = 20
    wednesday_gold_long_cutoff_hour_utc: int = 17


class StorageConfig(BaseModel):
    redis_url: str = "redis://localhost:6379/0"
    sqlite_path: str = "data/sinyalci.db"
    duckdb_path: str = "data/analytics.duckdb"


class InstrumentSetting(BaseModel):
    pip_size: float
    contract_size: float
    max_spread_pips: float
    slippage_cap_pips: float
    correlation_partner: str
    primary_killzone: str


class AppConfig(BaseModel):
    app_name: str = "Sinyalci_Mumcu"
    env: str = "production"
    log_level: str = "INFO"
    server: ServerConfig = Field(default_factory=ServerConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    guards: GuardsConfig = Field(default_factory=GuardsConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    instruments: Dict[str, InstrumentSetting] = Field(default_factory=dict)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIVE_SQLITE_PATH = PROJECT_ROOT / "data" / "sinyalci.db"


def assert_not_live_db_under_pytest(sqlite_path: str) -> None:
    """pytest çalışırken canlı veritabanı açılırsa durdurur (testler canlı işlemleri kapatmasın)."""
    if "pytest" not in sys.modules:
        return
    if Path(sqlite_path).resolve() == LIVE_SQLITE_PATH.resolve():
        raise RuntimeError(
            "Testler canlı data/sinyalci.db'ye erişemez; tests/conftest.py SINYALCI_SQLITE_PATH ayarlamalı."
        )


def load_app_config(
    config_path: str = "config/config.yaml",
    instruments_path: str = "config/instruments.yaml"
) -> AppConfig:
    cfg_p = Path(config_path)
    inst_p = Path(instruments_path)

    base_data = {}
    if cfg_p.exists():
        with open(cfg_p, "r", encoding="utf-8") as f:
            base_data = yaml.safe_load(f) or {}

    instruments_data = {}
    if inst_p.exists():
        with open(inst_p, "r", encoding="utf-8") as f:
            raw_inst = yaml.safe_load(f) or {}
            instruments_data = raw_inst.get("instruments", {})

    app_name = base_data.get("app", {}).get("name", "Sinyalci_Mumcu")
    env = base_data.get("app", {}).get("env", "production")
    log_level = base_data.get("app", {}).get("log_level", "INFO")

    server_cfg = ServerConfig(**base_data.get("server", {}))
    risk_cfg = RiskConfig(**base_data.get("risk", {}))
    guards_cfg = GuardsConfig(**base_data.get("guards", {}))
    storage_cfg = StorageConfig(**base_data.get("storage", {}))
    # Test/izole ortam: env değişkenleri depolama yollarını ezer
    if os.environ.get("SINYALCI_SQLITE_PATH"):
        storage_cfg.sqlite_path = os.environ["SINYALCI_SQLITE_PATH"]
    if os.environ.get("SINYALCI_DUCKDB_PATH"):
        storage_cfg.duckdb_path = os.environ["SINYALCI_DUCKDB_PATH"]

    instruments_map = {
        sym: InstrumentSetting(**details)
        for sym, details in instruments_data.items()
    }

    return AppConfig(
        app_name=app_name,
        env=env,
        log_level=log_level,
        server=server_cfg,
        risk=risk_cfg,
        guards=guards_cfg,
        storage=storage_cfg,
        instruments=instruments_map,
    )
