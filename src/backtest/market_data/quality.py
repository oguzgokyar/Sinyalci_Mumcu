"""M1 veri kalitesi: hafta içi boşluk, yinelenen damga, uç sıçrama.

Normal kapanışlar boşluk sayılmaz. Kapanış saatleri TEK kaynaktan gelir: market_calendar.market_closed
(hafta sonu, CME günlük arası XAU/NAS, Noel/Yılbaşı, CME tatil duruşu — New York saati, yaz saati uyumlu).
"""
from datetime import datetime, timedelta, timezone

import polars as pl

from src.common.market_calendar import market_closed

GAP_MIN = 10


def _in_normal_closure(t: datetime, symbol: str) -> bool:
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return market_closed(symbol, t) is not None


def report(df: pl.DataFrame, symbol: str = "EURUSD") -> dict:
    if df.is_empty():
        return {"rows": 0, "weekday_gaps": 0, "max_gap_min": 0, "duplicates": 0, "spikes": 0, "gap_list": []}
    dups = df.height - df["ts"].n_unique()
    d = df.unique(subset="ts", keep="first").sort("ts")
    ts = d["ts"].to_list()
    gaps = []
    for a, b in zip(ts, ts[1:]):
        mins = (b - a).total_seconds() / 60
        if mins > GAP_MIN:
            mid = a + (b - a) / 2
            if not (_in_normal_closure(a + timedelta(minutes=1), symbol) and _in_normal_closure(b - timedelta(minutes=1), symbol)) \
                    and not _in_normal_closure(mid, symbol):
                gaps.append((a.isoformat(), b.isoformat(), int(mins)))
    rets = d["close"].diff().abs().drop_nulls()
    med = float(rets.median() or 0)
    spikes = int((rets > 50 * med).sum()) if med > 0 else 0
    return {"rows": d.height, "weekday_gaps": len(gaps), "max_gap_min": max((g[2] for g in gaps), default=0),
            "duplicates": int(dups), "spikes": spikes, "gap_list": gaps[:50]}
