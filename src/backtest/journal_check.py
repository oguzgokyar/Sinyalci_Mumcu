"""V5: canlı karar günlüğünü (data/journal/*.jsonl.gz) aynı çekirdekle yeniden puanlar.

Canlı ve backtest aynı `score_symbol` fonksiyonunu (SMC v2, H1 + H4) kullandığı için her aday birebir aynı çıkmalıdır;
fark bir bağlantı (wiring) hatasıdır. `updated_at` ve giriş kapısı alanları (`drift_atr`, `feed_stale`) karşılaştırılmaz.
"""
import gzip
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from src.common.types import OHLCVBar, TimeFrame
from src.execution.screener_engine import score_symbol

# updated_at: tarama zamanı. drift_atr / feed_stale: giriş kapısı (_entry_gate) bunları canlı fiyatla, puanlamadan
# SONRA aday nesnesine yazar; yeniden puanlama (score_symbol) üretmez → karar çekirdeğinin çıktısı değildir.
SKIP_FIELDS = {"updated_at", "drift_atr", "feed_stale"}


def _bars(sym: str, rows: List[Dict[str, Any]], tf: TimeFrame = TimeFrame.H1) -> List[OHLCVBar]:
    return [OHLCVBar(symbol=sym, timeframe=tf, timestamp=datetime.fromisoformat(r["t"]), open=r["o"],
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


def check_file(path: Path) -> Dict[str, Any]:
    closed: Dict[str, List[Dict[str, Any]]] = {}
    records = n_cand = 0
    mismatches: List[Dict[str, Any]] = []
    missing = skipped_v1 = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            records += 1
            if rec.get("v", 1) < 2:          # v1 kayıtlarında H4 yok: SMC v2 ile yeniden puanlanamaz
                skipped_v1 += 1
                continue
            now = datetime.fromisoformat(rec["ts"])
            for sym, be in (rec.get("bars") or {}).items():
                if "closed" in be:
                    closed[sym] = be["closed"]
            for c in rec.get("candidates", []):
                sym = c["ticker"]
                be = (rec.get("bars") or {}).get(sym)
                if be is None or sym not in closed or f"{sym}|H4" not in closed:
                    missing += 1
                    continue
                rows = closed[sym] + ([be["forming"]] if be.get("forming") else [])
                n_cand += 1
                got = score_symbol(sym, _bars(sym, rows), _bars(sym, closed[f"{sym}|H4"], TimeFrame.H4), now).model_dump()
                fields = _diff(c, got)
                if fields:
                    mismatches.append({"ts": rec["ts"], "symbol": sym, "fields": fields,
                                       "live": {k: c.get(k) for k in fields}, "replay": {k: got.get(k) for k in fields}})
    return {"file": str(path), "records": records, "candidates": n_cand, "missing_bars": missing, "skipped_v1": skipped_v1,
            "mismatches": mismatches, "ok": not mismatches and n_cand > 0}
