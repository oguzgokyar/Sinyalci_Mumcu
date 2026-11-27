"""İşlem listesinden R tabanlı metrikler ve kırılımlar."""
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, Iterable, List

import numpy as np


def max_drawdown(rs: Iterable[float]) -> float:
    eq = np.cumsum(np.asarray(list(rs), dtype=float))
    if eq.size == 0:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.max(peak - eq)) if eq.size else 0.0


def _closed(trades: List[Dict[str, Any]], r_key: str) -> List[Dict[str, Any]]:
    out = [t for t in trades if t.get("status") == "CLOSED" and t.get(r_key) is not None]
    return sorted(out, key=lambda t: t.get("exit_time") or "")


def _basic(rs: np.ndarray) -> Dict[str, Any]:
    n = int(rs.size)
    if n == 0:
        return {"n": 0, "win_rate": None, "expectancy_r": None, "total_r": 0.0, "profit_factor": None}
    gains, losses = rs[rs > 0].sum(), -rs[rs < 0].sum()
    return {"n": n, "win_rate": round(100.0 * float((rs > 0).mean()), 2),
            "expectancy_r": round(float(rs.mean()), 4), "total_r": round(float(rs.sum()), 4),
            "profit_factor": round(float(gains / losses), 4) if losses > 0 else None}


def summarize(trades: List[Dict[str, Any]], r_key: str = "r_net") -> Dict[str, Any]:
    closed = _closed(trades, r_key)
    rs = np.array([t[r_key] for t in closed], dtype=float)
    out = _basic(rs)
    out["max_dd_r"] = round(max_drawdown(rs), 4)
    holds = [(datetime.fromisoformat(t["exit_time"]) - datetime.fromisoformat(t["entry_time"])).total_seconds() / 60
             for t in closed if t.get("exit_time")]
    out["avg_hold_min"] = round(float(np.mean(holds)), 1) if holds else None
    out["open_at_end"] = sum(1 for t in trades if t.get("status") == "OPEN")
    out["pnl_usd"] = round(float(sum(t.get("pnl") or 0 for t in closed)), 2)
    groups = {"by_symbol": lambda t: t["symbol"],
              "by_hour_utc": lambda t: f"{datetime.fromisoformat(t['entry_time']).hour:02d}",
              "by_year": lambda t: t["entry_time"][:4],
              "by_exit": lambda t: t.get("exit_reason") or "?",
              "by_direction": lambda t: t["direction"]}
    for name, keyf in groups.items():
        g: Dict[str, list] = defaultdict(list)
        for t in closed:
            g[keyf(t)].append(t[r_key])
        out[name] = {k: _basic(np.array(v, dtype=float)) for k, v in sorted(g.items())}
    return out


def day_index(trades: List[Dict[str, Any]]) -> np.ndarray:
    """Takvim günü (giriş, UTC) → bootstrap blokları."""
    return np.array([int(datetime.fromisoformat(t["entry_time"]).timestamp() // 86400) for t in trades])
