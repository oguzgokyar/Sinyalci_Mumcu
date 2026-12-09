"""Koşu tanımı (ön kayıt) ve kilitli dönem kuralı."""
import hashlib
import json
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, Field, field_validator

HOLDOUT_START = "2026-08-01"  # K3: 2026-08 → 2026-11 kilitli (kullanıcı kararı)
DEFAULT_START = "2023-01-01"
WATCHLIST = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]


class HoldoutLocked(Exception):
    pass


class RunSpec(BaseModel):
    name: str                                  # deney grubu (ör. "BASE", "E02")
    arm: str = "A"                             # A = kontrol, B = aday
    description: str = ""
    symbols: List[str] = Field(default_factory=lambda: list(WATCHLIST))
    start: str = DEFAULT_START
    end: str = HOLDOUT_START
    cadence_min: int = 5                       # 0 → yalnızca H1 kapanışı (hızlı mod)
    include_forming: bool = True
    kv: Dict[str, str] = Field(default_factory=dict)  # canlı ayarların üzerine yazılacak değerler
    cost_mult: float = 1.0
    seed: int = 1
    unlock_holdout: bool = False
    frozen_kv: bool = False  # Complete preregistered snapshot; do not read current live KV.
    reference_id: str = ""
    source_digest: str = ""
    reference_version: int = 0
    candidate_id: str = ""
    reference_kv: Dict[str, str] = Field(default_factory=dict)
    candidate_patch: Dict[str, object] = Field(default_factory=dict)
    execution_profile: str = "m1_adverse_news_off"

    @field_validator("kv")
    @classmethod
    def validate_trade_parameters(cls, value):
        from src.common.settings_schema import TradeGeometryConfig, WalletConfigUpdate
        if "trade_geometry_config" in value:
            TradeGeometryConfig.model_validate_json(value["trade_geometry_config"])
        if "paper_risk_pct" in value:
            WalletConfigUpdate(risk_pct=float(value["paper_risk_pct"]))
        return value

    def start_dt(self) -> datetime:
        return datetime.fromisoformat(self.start).replace(tzinfo=timezone.utc)

    def end_dt(self) -> datetime:
        return datetime.fromisoformat(self.end).replace(tzinfo=timezone.utc)

    def check_holdout(self) -> None:
        if self.end > HOLDOUT_START and not self.unlock_holdout:
            raise HoldoutLocked(f"{HOLDOUT_START} sonrası kilitli (bitiş {self.end}); karar başına bir kez, onayla açılır")

    def spec_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True).encode()).hexdigest()

    @classmethod
    def from_yaml(cls, path: str) -> "RunSpec":
        return cls(**(yaml.safe_load(Path(path).read_text()) or {}))


def git_commit() -> str:
    try:
        root = Path(__file__).resolve().parents[2]
        h = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=root, capture_output=True, text=True).stdout.strip()
        return h + ("+dirty" if dirty else "")
    except Exception:
        return "unknown"


def live_kv_snapshot(sqlite_path: str = "data/sinyalci.db") -> Dict[str, str]:
    """Canlı ayarların salt okunur kopyası (backtest canlı config ile koşar)."""
    import sqlite3
    from src.backtest.runner import LIVE_KV_KEYS
    from src.common.config import assert_not_live_db_under_pytest
    assert_not_live_db_under_pytest(sqlite_path)
    p = Path(sqlite_path)
    if not p.exists():
        return {}
    conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        rows = conn.execute(f"SELECT key, value FROM system_kv WHERE key IN ({','.join('?' * len(LIVE_KV_KEYS))})",
                            LIVE_KV_KEYS).fetchall()
    finally:
        conn.close()
    return {k: v for k, v in rows}
