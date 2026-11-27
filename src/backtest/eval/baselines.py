"""Rastgele yön tabanı (B-RND) ve ters yön (B-FLIP): aynı giriş anı ve aynı SL/TP geometrisi, M1 yolunda.

Rastgele yönün işlem başı beklentisi = (aynı yön sonucu + ters yön sonucu) / 2 → tohum gerekmez, kesin.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from src.backtest.market import HistoricalMarket, MIN_MS


def bracket_outcome(market: HistoricalMarket, symbol: str, entry_time: datetime, entry: float, direction: str,
                    sl_dist: float, tp_dist: float, max_hold_h: float = 24 * 14) -> Optional[float]:
    """R sonucu (SL = −1, TP = tp/sl). Aynı mumda ikisi → SL. Süre dolarsa son fiyattan. Veri yoksa None."""
    S = market.s.get(symbol.upper())
    if S is None or sl_dist <= 0:
        return None
    a = int(entry_time.timestamp() * 1000)
    i = int(np.searchsorted(S.ts, a, side="left"))
    j = int(np.searchsorted(S.ts, a + int(max_hold_h * 3_600_000), side="left"))
    if i >= j:
        return None
    buy = direction in ("BUY", "BULLISH")
    sl = entry - sl_dist if buy else entry + sl_dist
    tp = entry + tp_dist if buy else entry - tp_dist
    lo, hi = S.l[i:j], S.h[i:j]
    sl_hit = np.nonzero(lo <= sl)[0] if buy else np.nonzero(hi >= sl)[0]
    tp_hit = np.nonzero(hi >= tp)[0] if buy else np.nonzero(lo <= tp)[0]
    k_sl = sl_hit[0] if sl_hit.size else None
    k_tp = tp_hit[0] if tp_hit.size else None
    if k_sl is not None and (k_tp is None or k_sl <= k_tp):
        return -1.0
    if k_tp is not None:
        return tp_dist / sl_dist
    last = S.c[j - 1]
    return float(((last - entry) if buy else (entry - last)) / sl_dist)


def attach_baselines(market: HistoricalMarket, trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Her kapanmış işleme r_same_sim, r_flip_sim, r_random ekler; simülatör uyum oranını döner."""
    agree = total = 0
    for t in trades:
        if t.get("status") != "CLOSED":
            continue
        et = datetime.fromisoformat(t["entry_time"])
        sl_d = abs(t["entry_price"] - t["stop_loss"])
        tp_d = abs(t["take_profit"] - t["entry_price"])
        flip = "SELL" if t["direction"] in ("BUY", "BULLISH") else "BUY"
        same = bracket_outcome(market, t["symbol"], et, t["entry_price"], t["direction"], sl_d, tp_d)
        rev = bracket_outcome(market, t["symbol"], et, t["entry_price"], flip, sl_d, tp_d)
        t["r_same_sim"], t["r_flip_sim"] = same, rev
        t["r_random"] = None if same is None or rev is None else (same + rev) / 2
        if same is not None and t.get("r_gross") is not None:
            total += 1
            agree += (same > 0) == (t["r_gross"] > 0)
    return {"sim_agreement": round(agree / total, 4) if total else None, "n": total}
