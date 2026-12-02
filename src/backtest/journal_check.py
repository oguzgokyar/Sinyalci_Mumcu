"""V5: canlı karar günlüğünü (data/journal/*.jsonl.gz) aynı çekirdekle yeniden puanlar.

Canlı ve backtest aynı `score_bars` fonksiyonunu kullandığı için her aday birebir aynı çıkmalıdır;
fark bir bağlantı (wiring) hatasıdır. `updated_at` ve giriş kapısı alanları (`drift_atr`, `feed_stale`) karşılaştırılmaz.
"""
import gzip
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame
from src.execution.screener_engine import score_bars

# updated_at: tarama zamanı. drift_atr / feed_stale: giriş kapısı (_entry_gate) bunları canlı fiyatla, puanlamadan
# SONRA aday nesnesine yazar; yeniden puanlama (score_bars) üretmez → karar çekirdeğinin çıktısı değildir.
SKIP_FIELDS = {"updated_at", "drift_atr", "feed_stale"}


def _bars(sym: str, rows: List[Dict[str, Any]]) -> List[OHLCVBar]:
    return [OHLCVBar(symbol=sym, timeframe=TimeFrame.H1, timestamp=datetime.fromisoformat(r["t"]), open=r["o"],
                     high=r["h"], low=r["l"], close=r["c"], volume=r["v"]) for r in rows]


def _diff(a: Dict[str, Any], b: Dict[str, Any]) -> List[str]:
    out = []
    for k in sorted(set(a) | set(b)):
        if k in SKIP_FIELDS:
            continue
        x, y = a.get(k), b.get(k)
        if isinstance(x, float) and isinstance(y, float):
            if abs(x - y) > 1e-9 * max(1.0, abs(x)):
                out.append(k)
        elif x != y:
            out.append(k)
    return out


def _record_cfg(rec: Dict[str, Any], default: Optional[ChainExperimentConfig]) -> Optional[ChainExperimentConfig]:
    """Kaydın kendi zincir ayarı (state.exp_cfg); yoksa/bozuksa çağıranın verdiği varsayılan."""
    raw = (rec.get("state") or {}).get("exp_cfg")
    if raw:
        try:
            return ChainExperimentConfig.model_validate(raw)
        except Exception:
            return default
    return default


def check_file(path: Path, exp_cfg: Optional[ChainExperimentConfig] = None) -> Dict[str, Any]:
    """exp_cfg: state.exp_cfg taşımayan (eski) kayıtlar için zincir ayarı. Sweep adayı ayarsız yeniden puanlanmaz."""
    closed: Dict[str, List[Dict[str, Any]]] = {}
    records = n_cand = 0
    mismatches: List[Dict[str, Any]] = []
    missing = no_cfg = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            records += 1
            now = datetime.fromisoformat(rec["ts"])
            cfg = _record_cfg(rec, exp_cfg)
            for sym, be in (rec.get("bars") or {}).items():
                if "closed" in be:
                    closed[sym] = be["closed"]
            for c in rec.get("candidates", []):
                sym = c["ticker"]
                be = (rec.get("bars") or {}).get(sym)
                if be is None or sym not in closed:
                    missing += 1
                    continue
                is_sweep = c.get("strategy_core") == "sweep_reversal"
                if is_sweep and (cfg is None or cfg.strategy_core != "sweep_reversal"):
                    no_cfg += 1
                    continue
                rows = closed[sym] + ([be["forming"]] if be.get("forming") else [])
                n_cand += 1
                # Sweep çekirdeği R bandını canlı REST fiyatıyla ölçer; aday o fiyatı `price` alanında taşır
                got = score_bars(sym, _bars(sym, rows), now=now, exp_cfg=cfg,
                                 live_price=c.get("price") if is_sweep else None).model_dump()
                fields = _diff(c, got)
                if fields:
                    mismatches.append({"ts": rec["ts"], "symbol": sym, "fields": fields,
                                       "live": {k: c.get(k) for k in fields}, "replay": {k: got.get(k) for k in fields}})
    return {"file": str(path), "records": records, "candidates": n_cand, "missing_bars": missing,
            "skipped_no_cfg": no_cfg, "mismatches": mismatches, "ok": not mismatches and n_cand > 0}
